"""Venda no Chile: país do pedido, preços em CLP, frete grátis e Stripe em pesos."""

import uuid

from sqlalchemy import select
from test_purchase_flow import approve, session

from app.config import settings
from app.models import Project, User, _now
from app.printkit.gateway import ChargeResult, PaymentNotice, register_gateway, unregister_gateway
from app.printkit.service import get_print_order
from app.services import purchase_flow

BR_ADDRESS = {
    "recipient_name": "Ana",
    "postal_code": "01310100",
    "street": "Av. Paulista",
    "number": "1000",
    "district": "Bela Vista",
    "city": "São Paulo",
    "state": "SP",
}

CL_ADDRESS = {
    "recipient_name": "Ana",
    "postal_code": "",
    "street": "Av. Providencia",
    "number": "1234",
    "complement": "Depto 51",
    "district": "Providencia",
    "city": "Santiago",
    "state": "RM",
}

CL_PRICES = {
    "book": {"hard": 95990, "soft": 88990},
    "extra": {"ebook": 5990, "video": 25990, "bundle": 27990},
    "digital": {"ebook": 41990, "video": 66990, "bundle": 68990},
}


class _ChileGateway:
    name = "fake-cl"
    calls: list[dict] = []

    def create_charge(self, *, order_code, amount_cents, installments, currency="BRL"):
        _ChileGateway.calls.append(
            {"amount": amount_cents, "installments": installments, "currency": currency}
        )
        return ChargeResult(
            provider=self.name, reference=f"cl-{order_code}", checkout_url="https://pay.test/cl"
        )

    def parse_webhook(self, body, signature):
        return PaymentNotice(reference="", paid=False)


def _country(client, pid, country):
    return client.put(f"/v1/projects/{pid}/print-order/country", json={"country": country})


def _spanish_preview(client):
    result = client.post(
        "/v1/projects",
        json={
            "title": "Lila y las estrellas",
            "theme_description": "Aventura en el espacio",
            "book_size": "M",
            "cover_type": "soft",
            "language": "es",
        },
    )
    assert result.status_code == 201, result.text
    pid = result.json()["id"]
    with session(client) as db:
        p = db.get(Project, uuid.UUID(pid))
        p.story_text = "Título: Lila y las estrellas\n\nPágina 1: Una estrella brilló."
        p.character_ref = {"storage_key": "avatar.png"}
        p.character_approved_at = _now()
        p.ebook_url = "preview.pdf"
        purchase_flow.update(p, preview_ready_at=purchase_flow.timestamp(), stage="preview_ready")
        db.commit()
    assert client.post(f"/v1/projects/{pid}/preview/approve").status_code == 200
    return pid


def test_brazil_order_stays_in_reais(auth_client):
    pid = approve(auth_client)
    order = auth_client.get(f"/v1/projects/{pid}/print-order").json()
    assert order["country"] == "BR"
    assert order["currency"] == "BRL"
    assert order["book_price_cents"] == 22900
    assert order["prices"]["book"] == {"hard": 25900, "soft": 22900}


def test_switching_to_chile_shows_peso_prices_and_clears_the_address(auth_client):
    pid = approve(auth_client)
    assert (
        auth_client.put(f"/v1/projects/{pid}/print-order/address", json=BR_ADDRESS).status_code
        == 200
    )
    switched = _country(auth_client, pid, "CL")
    assert switched.status_code == 200, switched.text
    body = switched.json()
    assert body["country"] == "CL"
    assert body["currency"] == "CLP"
    assert body["prices"] == CL_PRICES
    assert body["book_price_cents"] == 88990  # capa flexível no projeto de teste
    assert body["items_price_cents"] == 88990
    assert body["recipient_name"] == "Ana"
    assert body["street"] is None and body["postal_code"] is None and body["state"] is None
    back = _country(auth_client, pid, "BR").json()
    assert back["currency"] == "BRL" and back["book_price_cents"] == 22900
    assert _country(auth_client, pid, "AR").status_code == 422


def test_chile_address_needs_region_and_comuna_and_optional_postal_code(auth_client):
    pid = approve(auth_client)
    _country(auth_client, pid, "CL")
    url = f"/v1/projects/{pid}/print-order/address"
    assert auth_client.put(url, json={**CL_ADDRESS, "state": "SP"}).status_code == 400
    assert auth_client.put(url, json={**CL_ADDRESS, "district": " "}).status_code == 400
    assert auth_client.put(url, json={**CL_ADDRESS, "postal_code": "1234"}).status_code == 400
    ok = auth_client.put(url, json=CL_ADDRESS)
    assert ok.status_code == 200, ok.text
    assert ok.json()["district"] == "Providencia"
    with_postal = auth_client.put(url, json={**CL_ADDRESS, "postal_code": "7500000"})
    assert with_postal.status_code == 200
    assert with_postal.json()["postal_code"] == "7500000"


def test_brazil_address_still_needs_the_full_cep(auth_client):
    pid = approve(auth_client)
    url = f"/v1/projects/{pid}/print-order/address"
    assert auth_client.put(url, json={**BR_ADDRESS, "postal_code": ""}).status_code == 400
    assert auth_client.put(url, json={**BR_ADDRESS, "state": "RM"}).status_code == 200


def test_chile_checkout_charges_pesos_free_shipping_single_payment(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "print_gateway", "fake-cl")
    register_gateway(_ChileGateway())
    _ChileGateway.calls = []
    try:
        pid = approve(auth_client)
        _country(auth_client, pid, "CL")
        auth_client.put(
            f"/v1/projects/{pid}/print-order/purchase",
            json={"fulfillment": "print", "ebook": True, "video": False},
        )
        assert (
            auth_client.put(f"/v1/projects/{pid}/print-order/address", json=CL_ADDRESS).status_code
            == 200
        )
        with session(auth_client) as db:
            order = get_print_order(db, uuid.UUID(pid))
            order.freight_price_cents = 6000  # frete nunca entra no Chile
            db.commit()
        paid = auth_client.post(
            f"/v1/projects/{pid}/print-order/checkout", json={"installments": 6}
        )
        assert paid.status_code == 200, paid.text
        assert paid.json()["amount_cents"] == 88990 + 5990
        assert _ChileGateway.calls == [
            {"amount": 88990 + 5990, "installments": 1, "currency": "CLP"}
        ]
        locked = _country(auth_client, pid, "BR")
        assert locked.status_code == 409
    finally:
        unregister_gateway("fake-cl")


def test_spanish_book_and_chilean_account_open_in_chile(auth_client):
    pid = _spanish_preview(auth_client)
    order = auth_client.get(f"/v1/projects/{pid}/print-order").json()
    assert order["country"] == "CL" and order["currency"] == "CLP"
    with session(auth_client) as db:
        account = db.scalar(select(User).where(User.email == "auth@example.com"))
        account.country = "CL"
        db.commit()
    other = approve(auth_client)
    second = auth_client.get(f"/v1/projects/{other}/print-order").json()
    assert second["country"] == "CL"
    # O cadastro da conta é do Brasil: no Chile só o nome vem preenchido.
    assert second["street"] is None and second["postal_code"] is None


def test_stripe_gateway_uses_clp_and_spanish_checkout(monkeypatch):
    import stripe

    from app.printkit.stripe_gateway import StripeGateway

    captured: list[dict] = []

    def fake_create(**kwargs):
        captured.append(kwargs)
        return {"id": "cs_test_1", "url": "https://checkout.stripe.test/cs_test_1"}

    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(stripe.checkout.Session, "create", staticmethod(fake_create))
    gateway = StripeGateway()
    gateway.create_charge(order_code="SR-CL", amount_cents=94980, installments=1, currency="CLP")
    gateway.create_charge(order_code="SR-BR", amount_cents=22900, installments=3)
    chile, brazil = captured
    assert chile["line_items"][0]["price_data"]["currency"] == "clp"
    assert chile["line_items"][0]["price_data"]["unit_amount"] == 94980
    assert chile["locale"] == "es-419"
    assert brazil["line_items"][0]["price_data"]["currency"] == "brl"
    assert brazil["line_items"][0]["price_data"]["unit_amount"] == 22900
    assert "locale" not in brazil


def test_print_shop_email_marks_chile(monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    monkeypatch.setattr(settings, "new_order_notify_emails", "sales@storyrus.ai")
    calls: list[dict] = []

    class _Resp:
        status_code = 200
        text = "ok"

    monkeypatch.setattr(
        "app.services.transactional_email.httpx.post",
        lambda url, headers=None, json=None, timeout=None: calls.append(json) or _Resp(),
    )
    monkeypatch.setattr(
        "app.services.transactional_email._shop_attachments", lambda db, project, order: []
    )

    class Bag:
        pass

    account = Bag()
    account.full_name = "Ana"
    account.email = "cliente@example.com"
    account.phone = ""
    project = Bag()
    project.book_profile = {"title": "Lila y las estrellas"}
    project.story_text = ""
    project.child_name = "Lila"
    project.child_age = 5
    project.language = "es"
    project.dedication = ""
    project.book_size = "M"
    project.cover_type = "hard"
    project.user = account
    order = Bag()
    order.code = "SR-CHILE01"
    order.country = "CL"
    order.book_size = "M"
    order.cover_type = "hard"
    order.quantity = 1
    for key, value in CL_ADDRESS.items():
        setattr(order, key, value)

    from app.services.transactional_email import notify_print_shop

    notify_print_shop(None, project, order)
    body = calls[0]
    assert body["subject"] == "Gráfica CHILE — SR-CHILE01 — Lila"
    assert "País: Chile" in body["text"]
    assert "Providencia" in body["text"] and "Santiago / RM" in body["text"]
