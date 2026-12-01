"""Pedido impresso: arquivos, pacote, endereço, frete e pagamento."""

from __future__ import annotations

import io
import json
import uuid
import zipfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.config import settings
from app.models import Asset, AssetKind, PrintOrder, Project, _now
from app.printkit.files import build_print_pdfs
from app.printkit.gateway import configured_gateway
from app.printkit.market import (
    CL,
    CL_REGIONS,
    currency_for,
    default_country,
    normalize_country,
)
from app.printkit.pricing import (
    DIGITAL,
    PRINT,
    book_price_cents,
    digital_price_cents,
    extras_price_cents,
    is_digital,
    purchase_choice,
)
from app.printkit.shipping import ShippingError
from app.printkit.spec import PrintPagesMissing, PrintSpecIncomplete, spec_from_settings

_FILE_STATUSES = frozenset({"files_ready", "sent_for_validation", "approved", "rejected"})
_FORWARD = {
    "files_ready": frozenset({"sent_for_validation"}),
    "sent_for_validation": frozenset({"approved", "rejected"}),
}


def order_code(order_id: uuid.UUID) -> str:
    return "SR-" + order_id.hex[:8].upper()


def get_print_order(db: Session, project_id: uuid.UUID) -> PrintOrder | None:
    return db.scalar(select(PrintOrder).where(PrintOrder.project_id == project_id))


def invalidate_print(db: Session, project: Project) -> None:
    """Livro refeito: o pacote antigo deixa de valer, salvo se o impresso já foi pago."""
    order = get_print_order(db, project.id)
    if order is None or order.payment_status != "paid":
        project.print_requested_at = None
        project.print_status = None
    if order is None or order.payment_status == "paid":
        return
    order.cover_key = None
    order.interior_key = None
    order.status = "awaiting_spec"
    order.block_reason = None
    order.freight_options = None
    order.freight_service_id = None
    order.freight_service_name = None
    order.freight_price_cents = None
    order.freight_days = None
    order.payment_status = "unpaid"
    order.payment_provider = None
    order.payment_reference = None
    order.amount_cents = None
    order.label_error = None


def _sync(project: Project, order: PrintOrder) -> None:
    project.print_status = order.status


def _page_images(db: Session, project: Project) -> list[bytes]:
    rows = db.scalars(
        select(Asset)
        .where(Asset.project_id == project.id, Asset.kind == AssetKind.PAGE_IMAGE.value)
        .order_by(Asset.created_at.asc())
    ).all()
    if (project.book_profile or {}).get("version") == 1:
        rows = [
            row
            for row in rows
            if (row.meta or {}).get("workflow") == 1
            and (row.meta or {}).get("role") == "com_texto"
            and (row.meta or {}).get("language") == project.language
        ]
        from app.services.book_profile import page_count

        if len(rows) != page_count(project):
            return []
    ordered = sorted(rows, key=lambda row: int((row.meta or {}).get("page") or 0))
    images: list[bytes] = []
    for row in ordered:
        try:
            images.append(storage.get_bytes(row.storage_key))
        except Exception:
            continue
    return images


def _store_pdf(project_id: uuid.UUID, kind: str, blob: bytes) -> str:
    key = storage.new_key(project_id, kind, "pdf")
    storage.put_bytes(key, blob, "application/pdf")
    return key


def prepare_files(db: Session, project: Project, order: PrintOrder) -> None:
    """Gera capa e miolo só com a spec completa. Caso contrário não publica arquivo."""
    flow = project.purchase_flow or {}
    if flow.get("preview_ready_at") and not flow.get("full_book_ready_at"):
        order.status = "awaiting_payment" if order.payment_status != "paid" else "generating_book"
        order.cover_key = order.interior_key = None
        _sync(project, order)
        return
    if flow.get("full_book_ready_at") and not project.book_approved_at:
        order.status = "awaiting_customer_approval"
        order.cover_key = order.interior_key = None
        _sync(project, order)
        return
    if order.status in {"sent_for_validation", "approved"} or (
        order.payment_status == "paid" and order.cover_key and order.interior_key
    ):
        return
    if is_digital(project):
        # Só digital: nada vai para a gráfica, então não há PDF de produção.
        order.status = "digital_ready"
        order.block_reason = None
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    order.book_size = project.book_size
    order.cover_type = project.cover_type
    if order.quantity < 1:
        order.quantity = 1
    if order.book_size not in {"P", "M"} or order.cover_type not in {"soft", "hard"}:
        order.status = "awaiting_spec"
        order.block_reason = "Tamanho ou tipo de capa ausente no projeto."
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    if (
        order.book_size == "P"
        and order.cover_type == "hard"
        and not settings.print_allow_p_hardcover
    ):
        order.status = "held"
        order.block_reason = "15 × 15 cm em capa dura ainda não foi liberado pela produção."
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    spec = spec_from_settings()
    gaps = spec.missing(order.cover_type)
    if gaps:
        order.status = "awaiting_spec"
        order.block_reason = "Especificação de produção incompleta: " + ", ".join(gaps)
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    pages = _page_images(db, project)
    if not pages:
        order.status = "awaiting_pages"
        order.block_reason = "O livro ainda não tem páginas ilustradas para o miolo."
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    try:
        cover_pdf, interior_pdf = build_print_pdfs(
            order_code=order.code,
            book_size=order.book_size,
            cover_type=order.cover_type,
            spec=spec,
            interior_pages=pages,
            front_cover=_approved_cover(db, project),
        )
    except PrintPagesMissing:
        order.status = "awaiting_pages"
        order.block_reason = "O livro ainda não tem páginas ilustradas para o miolo."
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    except PrintSpecIncomplete as exc:
        order.status = "awaiting_spec"
        order.block_reason = str(exc)
        order.cover_key = None
        order.interior_key = None
        _sync(project, order)
        return
    order.cover_key = _store_pdf(project.id, "print_cover", cover_pdf)
    order.interior_key = _store_pdf(project.id, "print_interior", interior_pdf)
    order.status = "files_ready"
    order.block_reason = None
    _sync(project, order)


def _approved_cover(db: Session, project: Project) -> bytes | None:
    if not (project.book_profile or {}).get("version") == 1:
        return None
    rows = db.scalars(
        select(Asset).where(Asset.project_id == project.id, Asset.kind == AssetKind.COVER.value)
    ).all()
    for row in rows:
        if (
            (row.meta or {}).get("language") == project.language
            and row.meta.get("workflow") == 1
            and row.meta.get("role") == "01_CAPA"
        ):
            return storage.get_bytes(row.meta.get("flat_cover_key") or row.storage_key)
    return None


def _seed_delivery(order: PrintOrder, project: Project) -> None:
    """Copia o cadastro da conta para a OS quando o endereço ainda está vazio."""
    if (order.recipient_name or "").strip():
        return
    user = project.user
    if user is None:
        return
    name = (user.full_name or "").strip() or (user.email or "").strip()
    if name:
        order.recipient_name = name[:120]
    if normalize_country(order.country) == CL:
        # O cadastro da conta segue o formato do Brasil (CEP, UF): no Chile só o nome vem.
        return
    postal = "".join(ch for ch in (user.postal_code or "") if ch.isdigit())
    if len(postal) == 8:
        order.postal_code = postal
    if (user.street or "").strip():
        order.street = user.street.strip()[:160]
    if (user.number or "").strip():
        order.number = user.number.strip()[:20]
    if (user.complement or "").strip():
        order.complement = user.complement.strip()[:80]
    if (user.district or "").strip():
        order.district = user.district.strip()[:80]
    if (user.city or "").strip():
        order.city = user.city.strip()[:80]
    state = (user.state or "").strip().upper()
    if len(state) == 2:
        order.state = state


def open_print_order(
    db: Session,
    project: Project,
    *,
    requested: bool = True,
    prepare: bool = True,
) -> PrintOrder:
    """Abre a OS do livro. `requested` marca o impresso pedido pela família.

    `prepare` gera os PDFs. A listagem do painel passa False: senão cada
    página vira uma leitura no storage e o Pedidos fica em "Abrindo…".
    """
    order = get_print_order(db, project.id)
    if order is None:
        order_id = uuid.uuid4()
        order = PrintOrder(
            id=order_id,
            project_id=project.id,
            code=order_code(order_id),
            country=default_country(project),
            quantity=1,
            status="awaiting_spec",
            payment_status="unpaid",
        )
        db.add(order)
        db.flush()
    if requested and project.print_requested_at is None:
        project.print_requested_at = _now()
    _seed_delivery(order, project)
    if prepare:
        prepare_files(db, project, order)
    _sync(project, order)
    return order


_FLOW_STAGES = {"awaiting_payment", "generating_book", "awaiting_customer_approval"}


def refresh_stage(project: Project, order: PrintOrder) -> bool:
    """Acompanha o andamento do livro sem montar arquivo nenhum.

    Antes o painel de Pedidos mostrava "Pedido em cotação" para um pedido já
    pago e com o livro pronto, porque o status só mudava quando a OS era
    preparada de novo.
    """
    if order.status not in _FLOW_STAGES:
        return False
    flow = project.purchase_flow or {}
    if flow.get("full_book_ready_at") and not project.book_approved_at:
        stage = "awaiting_customer_approval"
    elif flow.get("preview_ready_at") and not flow.get("full_book_ready_at"):
        stage = "awaiting_payment" if order.payment_status != "paid" else "generating_book"
    else:
        return False
    if stage == order.status:
        return False
    order.status = stage
    _sync(project, order)
    return True


def attach_service_orders(
    db: Session,
    projects: list[Project],
    *,
    prepare: bool = True,
) -> None:
    """Garante uma OS por pedido. `prepare` monta o PDF quando as páginas chegam."""
    changed = False
    for project in projects:
        order = get_print_order(db, project.id)
        if order is None:
            open_print_order(db, project, requested=False, prepare=prepare)
            changed = True
            continue
        if refresh_stage(project, order):
            changed = True
        if prepare and order.status == "awaiting_pages":
            prepare_files(db, project, order)
            changed = True
    if changed:
        db.commit()


def package_zip(order: PrintOrder) -> bytes:
    if not order.cover_key or not order.interior_key:
        raise FileNotFoundError(order.code)
    spec = spec_from_settings()
    cover_name = spec.file_name(order.code, "capa")
    interior_name = spec.file_name(order.code, "miolo")
    manifest = {
        "code": order.code,
        "book_size": order.book_size,
        "cover_type": order.cover_type,
        "quantity": order.quantity,
        "files": {"capa": cover_name, "miolo": interior_name},
        "pdf_x": spec.pdf_x,
        "color_profile": spec.color_profile,
        "production_ready": order.status in _FILE_STATUSES,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(cover_name, storage.get_bytes(order.cover_key))
        archive.writestr(interior_name, storage.get_bytes(order.interior_key))
        archive.writestr(
            "pedido.json",
            json.dumps(manifest, ensure_ascii=False).encode("utf-8"),
        )
    return buf.getvalue()


def advance_validation(order: PrintOrder, target: str) -> None:
    if (order.project.purchase_flow or {}).get("preview_approved_at") and (
        not order.project.book_approved_at or order.payment_status != "paid"
    ):
        raise ValueError("A família precisa aprovar o livro completo e confirmar o pagamento")
    allowed = _FORWARD.get(order.status, frozenset())
    if target not in allowed:
        raise ValueError(order.status)
    order.status = target
    if order.project is not None:
        _sync(order.project, order)


def address_complete(order: PrintOrder) -> bool:
    postal = "".join(ch for ch in (order.postal_code or "") if ch.isdigit())
    if normalize_country(order.country) == CL:
        # Chile: comuna no `district`, região ISO no `state` e código postal opcional (7 dígitos).
        return bool(
            (order.recipient_name or "").strip()
            and len(postal) in {0, 7}
            and (order.street or "").strip()
            and (order.number or "").strip()
            and (order.district or "").strip()
            and (order.city or "").strip()
            and (order.state or "").strip().upper() in CL_REGIONS
        )
    return bool(
        (order.recipient_name or "").strip()
        and len(postal) == 8
        and (order.street or "").strip()
        and (order.number or "").strip()
        and (order.district or "").strip()
        and (order.city or "").strip()
        and len((order.state or "").strip()) == 2
    )


def set_quantity(order: PrintOrder, quantity: int) -> None:
    if order.payment_status in {"paid", "pending"}:
        raise ValueError("A quantidade não pode mudar depois do pagamento.")
    order.quantity = quantity
    _clear_freight(order)


def _clear_freight(order: PrintOrder) -> None:
    order.freight_options = None
    order.freight_service_id = None
    order.freight_service_name = None
    order.freight_price_cents = None
    order.freight_days = None


def apply_address(order: PrintOrder, data: dict) -> None:
    if order.status in {"sent_for_validation", "approved"} or order.tracking_code:
        raise ValueError("A entrega não pode mudar depois que o livro foi para a gráfica.")
    if order.payment_status not in {"paid", "pending"}:
        _clear_freight(order)
    order.recipient_name = data["recipient_name"].strip()
    order.postal_code = "".join(ch for ch in (data.get("postal_code") or "") if ch.isdigit())
    order.street = data["street"].strip()
    order.number = data["number"].strip()
    order.complement = (data.get("complement") or "").strip() or None
    order.district = data["district"].strip()
    order.city = data["city"].strip()
    order.state = data["state"].strip().upper()


def set_country(order: PrintOrder, country: str) -> None:
    """Troca o país de entrega (BR ou CL) antes do pagamento.

    Os preços e a moeda mudam junto, então o endereço e o frete do outro país são limpos.
    """
    target = normalize_country(country)
    if order.payment_status in {"paid", "pending"}:
        raise ValueError("O país não pode mudar depois de iniciar o pagamento.")
    if order.status in {"sent_for_validation", "approved"} or order.tracking_code:
        raise ValueError("A entrega não pode mudar depois que o livro foi para a gráfica.")
    if normalize_country(order.country) == target:
        order.country = target
        return
    order.country = target
    order.postal_code = None
    order.street = None
    order.number = None
    order.complement = None
    order.district = None
    order.city = None
    order.state = None
    _clear_freight(order)


def set_purchase(order: PrintOrder, *, fulfillment: str, ebook: bool, video: bool) -> None:
    """Impresso com extras (e-book, história animada) ou compra só digital."""
    from app.services import purchase_flow

    if order.payment_status in {"paid", "pending"}:
        raise ValueError("As opções do pedido não podem mudar depois de iniciar o pagamento.")
    if fulfillment not in {PRINT, DIGITAL}:
        raise ValueError("Tipo de pedido inválido.")
    if fulfillment == DIGITAL and not (ebook or video):
        raise ValueError("Escolha o e-book, a história animada ou os dois.")
    purchase_flow.update(
        order.project,
        purchase={"fulfillment": fulfillment, "ebook": bool(ebook), "video": bool(video)},
    )
    if fulfillment == DIGITAL:
        _clear_freight(order)
        if order.status in {"awaiting_spec", "held", "awaiting_pages", "files_ready"}:
            order.status = "awaiting_payment"
            order.block_reason = None
            order.cover_key = None
            order.interior_key = None
            _sync(order.project, order)


def _record_purchase(order: PrintOrder) -> None:
    """Grava a escolha no pagamento: sem ela, o pedido conta como só impresso."""
    from app.services import purchase_flow

    purchase_flow.update(order.project, purchase=purchase_choice(order.project))


def items_price_cents(order: PrintOrder) -> int:
    """Livros e extras, sem o frete."""
    theme = order.project.theme
    country = normalize_country(order.country)
    choice = purchase_choice(order.project)
    if choice["fulfillment"] == DIGITAL:
        return digital_price_cents(choice["ebook"], choice["video"], theme, country)
    copies = max(1, int(order.quantity or 1))
    books = book_price_cents(order.book_size, theme, order.cover_type, country) * copies
    return books + extras_price_cents(choice["ebook"], choice["video"], theme, country)


def quote_order(order: PrintOrder):
    from app.printkit.shipping import quote_freight

    if normalize_country(order.country) == CL:
        raise ShippingError("Envío gratis en Chile: no hay envío que calcular.")
    if not address_complete(order):
        raise ShippingError("Endereço de entrega incompleto.")
    options = quote_freight(order.postal_code or "", quantity=max(1, order.quantity or 1))
    order.freight_options = [item.as_dict() for item in options]
    order.freight_service_id = None
    order.freight_service_name = None
    order.freight_price_cents = None
    order.freight_days = None
    return options


def select_freight(order: PrintOrder, service_id: int) -> None:
    match = next(
        (item for item in (order.freight_options or []) if item.get("service_id") == service_id),
        None,
    )
    if match is None:
        raise ShippingError("Opção de frete não encontrada. Calcule de novo.")
    order.freight_service_id = int(match["service_id"])
    order.freight_service_name = match.get("service_name")
    order.freight_price_cents = int(match["price_cents"])
    days = match.get("delivery_days")
    order.freight_days = int(days) if days is not None else None


def start_checkout(order: PrintOrder, installments: int):
    profile = order.project.book_profile or {}
    if profile.get("version") == 1 and (
        profile.get("credits_fallback")
        or not (order.project.purchase_flow or {}).get("preview_approved_at")
    ):
        raise ValueError("Revise e aprove a prévia gerada com IA antes do pagamento.")
    digital = is_digital(order.project)
    if not digital and order.book_size not in {"P", "M"}:
        raise ValueError("Tamanho do livro ausente.")
    if not digital and order.status == "held":
        raise ValueError(order.block_reason or "Formato ainda não liberado.")
    purchase = bool((order.project.purchase_flow or {}).get("preview_approved_at"))
    stage = (order.project.purchase_flow or {}).get("stage")
    if purchase and (
        stage not in {"awaiting_payment", "awaiting_payment_confirmation"}
        or any(job.status in {"PENDING", "RUNNING"} for job in order.project.jobs)
    ):
        raise ValueError("Revise a prévia atualizada antes de iniciar o pagamento.")
    if order.status not in _FILE_STATUSES and not (purchase and order.status == "awaiting_payment"):
        raise ValueError("Os arquivos de produção ainda não estão prontos.")
    if not digital and not address_complete(order):
        raise ValueError("Endereço de entrega incompleto.")
    gateway = configured_gateway()
    if order.payment_status == "paid":
        raise ValueError("Este pedido já está pago.")
    if order.payment_status == "pending":
        resume = getattr(gateway, "resume_charge", None)
        if not callable(resume):
            raise ValueError("Este pedido já está pago ou tem um pagamento em andamento.")
        existing = resume(order.payment_reference or "")
        if existing is not None:
            return existing
        order.payment_status = "unpaid"
        order.payment_provider = None
        order.payment_reference = None
    books = items_price_cents(order)
    chile = normalize_country(order.country) == CL
    # Chile: frete grátis e pagamento à vista (sem parcelas).
    freight = 0 if digital or chile else int(order.freight_price_cents or 0)
    _record_purchase(order)
    # O Brasil segue com a mesma chamada de antes; só o Chile informa a moeda (CLP).
    currency = {"currency": currency_for(order.country)} if chile else {}
    charge = gateway.create_charge(
        order_code=order.code,
        amount_cents=books + freight,
        installments=1 if chile else installments,
        **currency,
    )
    order.payment_status = "pending"
    if purchase:
        from app.services import purchase_flow

        purchase_flow.update(order.project, stage="awaiting_payment_confirmation")
    order.payment_provider = charge.provider
    order.payment_reference = charge.reference
    order.amount_cents = books
    return charge


def confirm_manual_payment(db: Session, order: PrintOrder) -> None:
    if (order.project.book_profile or {}).get("credits_fallback"):
        raise ValueError("Refaça a prévia com IA antes de continuar o pedido.")
    """Confirma o pagamento sem cobrança enquanto não há meio de pagamento."""
    from app.printkit.gateway import checkout_available
    from app.services.purchase_flow import active_job

    if checkout_available():
        raise ValueError("O pagamento segue pelo meio de cobrança configurado.")
    if not (order.project.purchase_flow or {}).get("preview_approved_at"):
        raise ValueError("Aprove a prévia antes de confirmar o pagamento.")
    if order.payment_status in {"paid", "pending"}:
        raise ValueError("Este pedido já está pago ou tem um pagamento em andamento.")
    if not is_digital(order.project) and not address_complete(order):
        raise ValueError("Endereço de entrega incompleto.")
    if active_job(db, order.project):
        raise ValueError("Aguarde a prévia atual terminar antes de confirmar o pagamento.")
    order.amount_cents = items_price_cents(order)
    _record_purchase(order)
    order.payment_provider = "manual"
    order.payment_reference = f"manual-{order.code}"
    fulfill_payment(db, order)


def fulfill_payment(db: Session, order: PrintOrder) -> None:
    if order.payment_status != "paid":
        order.payment_status = "paid"
    if (order.project.purchase_flow or {}).get("preview_approved_at"):
        from app.services.purchase_flow import enqueue_paid_book

        enqueue_paid_book(db, order)
        return
    prepare_shipping_label(db, order)


def prepare_shipping_label(db: Session, order: PrintOrder) -> None:
    """O envio é da gráfica. O pedido guarda o endereço e não compra etiqueta."""
    return


def price_for(order: PrintOrder) -> int | None:
    try:
        return book_price_cents(
            order.book_size, order.project.theme, order.cover_type, order.country
        )
    except ValueError:
        return None
