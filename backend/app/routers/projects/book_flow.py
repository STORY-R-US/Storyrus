"""Explicit approval gates and sequential page generation for the Studio."""

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_adult_user
from app.models import Job, JobStatus, JobType, User
from app.printkit.service import invalidate_print
from app.schemas import JobAcceptedOut, ProjectOut
from app.services import book_profile, jobs, purchase_flow

from .common import accept_job, get_owned_project

router = APIRouter()


def _project(db, user, project_id):
    project = get_owned_project(db, user, project_id)
    if not book_profile.enabled(project):
        raise HTTPException(409, "Projeto anterior ao novo fluxo do Studio")
    if db.scalar(
        select(Job.id).where(
            Job.project_id == project.id,
            Job.status.in_([JobStatus.PENDING.value, JobStatus.RUNNING.value]),
        )
    ):
        raise HTTPException(409, "Aguarde a geracao atual terminar")
    return project


@router.post("/{project_id}/story/approve", response_model=ProjectOut)
def approve_story(
    project_id: uuid.UUID,
    user: User = Depends(require_adult_user),
    db: Session = Depends(get_db),
):
    project = _project(db, user, project_id)
    book_profile.require_real_preview(project)
    book_profile.require_stage(project, "story_ready", "story_approved")
    book_profile.update(project, stage="story_approved")
    db.commit()
    return project


class PageIn(BaseModel):
    page: int | None = Field(default=None, ge=1, le=20)
    adjustment: str | None = Field(default=None, max_length=500)


@router.post("/{project_id}/pages/next", response_model=JobAcceptedOut, status_code=202)
def next_page(
    project_id: uuid.UUID,
    body: PageIn | None = None,
    user: User = Depends(require_adult_user),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    # An uncertain HTTP response can be retried without duplicating image charges.
    project = get_owned_project(db, user, project_id)
    if idempotency_key:
        existing = db.scalar(
            select(Job).where(Job.project_id == project.id, Job.idempotency_key == idempotency_key)
        )
        if existing:
            return accept_job(existing)
    project = _project(db, user, project_id)
    purchase_flow.require_paid(db, project)
    if project.book_approved_at:
        raise HTTPException(409, "O livro ja foi aprovado para impressao")
    purchase_flow.update(project, full_book_ready_at=None)
    book_profile.require_stage(project, "avatar_approved", "page_ready", "book_ready")
    current = project.book_profile.get("current_page", 0)
    number = body.page if body and body.page else current + 1
    if number > min(current + 1, book_profile.page_count(project)):
        raise HTTPException(409, "Gere as paginas em ordem, uma por vez")
    project.book_approved_at = None
    invalidate_print(db, project)
    return accept_job(
        jobs.enqueue_job(
            db,
            user=user,
            project=project,
            job_type=JobType.EBOOK,
            idempotency_key=idempotency_key,
            payload={
                "master_page": True,
                "page": number,
                "adjustment": body.adjustment if body else None,
            },
        )
    )


class PageTextIn(BaseModel):
    page: int = Field(ge=1, le=20)
    text: str = Field(min_length=1, max_length=500)
    language: str | None = Field(default=None, max_length=10)
    adjustment: str | None = Field(default=None, max_length=500)


SAME_SCENE_NEW_TEXT = "Keep the same scene, place and people; only the page text changed."


@router.post("/{project_id}/pages/text", response_model=JobAcceptedOut, status_code=202)
def replace_page_text(
    project_id: uuid.UUID,
    body: PageTextIn,
    user: User = Depends(require_adult_user),
    db: Session = Depends(get_db),
):
    """Troca o verso de uma página já gerada do livro pago e refaz só essa página.

    05/12/2026: o texto só podia mudar antes das imagens. A cena gravada da página fica;
    o verso anterior fica guardado em page_text_edits.
    """
    from app.workers.handlers.common import _parse_pages

    project = _project(db, user, project_id)
    purchase_flow.require_paid(db, project)
    if project.book_approved_at:
        raise HTTPException(409, "O livro ja foi aprovado para impressao")
    book_profile.require_stage(project, "page_ready", "book_ready")
    profile = project.book_profile
    language = body.language or project.language
    stories = dict(profile.get("stories") or {})
    if language not in stories:
        raise HTTPException(422, "Este livro não tem esse idioma")
    number = body.page
    if number > min(profile.get("current_page", 0), book_profile.page_count(project)):
        raise HTTPException(409, "Esta página ainda não foi gerada")
    dedication = profile.get("dedication_page") == 1 and number == 1
    lines = [line.strip() for line in body.text.splitlines() if line.strip()]
    if dedication:
        # 06/12/2026: a dedicatória também muda com o livro pronto. A página 1 é
        # só a moldura com o texto (sem IA), refeita na mesma hora pelo worker.
        if not 1 <= len(lines) <= 12:
            raise HTTPException(422, "Escreva a dedicatória em até 12 linhas")
    elif not 1 <= len(lines) <= 4:
        raise HTTPException(422, "Escreva de 1 a 4 versos")
    pages = _parse_pages(stories[language])
    if len(pages) < number:
        raise HTTPException(409, "Esta página não está na história.")
    previous = pages[number - 1]
    stories[language] = book_profile.replace_story_page(stories[language], number, "\n".join(lines))
    edits = list(profile.get("page_text_edits") or [])[-49:]
    edits.append(
        {
            "page": number,
            "language": language,
            "previous": previous,
            "at": purchase_flow.timestamp(),
        }
    )
    book_profile.update(project, stories=stories, page_text_edits=edits)
    if language == project.language:
        project.story_text = stories[language]
        if dedication:
            project.dedication = "\n".join(lines)
    purchase_flow.update(project, full_book_ready_at=None)
    project.book_approved_at = None
    invalidate_print(db, project)
    return accept_job(
        jobs.enqueue_job(
            db,
            user=user,
            project=project,
            job_type=JobType.EBOOK,
            idempotency_key=None,
            payload={
                "master_page": True,
                "page": number,
                "adjustment": (body.adjustment or "").strip() or SAME_SCENE_NEW_TEXT,
            },
        )
    )


class CoverRedoIn(BaseModel):
    adjustment: str = Field(min_length=3, max_length=800)
    # Imagem a copiar (composição, poses, roupas e cenário), em base64. Opcional.
    composition: str | None = Field(default=None, max_length=8_000_000)


@router.post("/{project_id}/cover/redo", response_model=JobAcceptedOut, status_code=202)
def redo_cover(
    project_id: uuid.UUID,
    body: CoverRedoIn,
    user: User = Depends(require_adult_user),
    db: Session = Depends(get_db),
):
    """Refaz só a capa do livro pago, antes da aprovação para impressão.

    07/12/2026 (André): a capa pode copiar uma imagem enviada (mesma composição,
    poses, roupas e cenário), trocando só os rostos pelos do livro. O livro é
    remontado com a capa nova (e a sangria da capa dura refeita), sem mexer nas
    páginas.
    """
    import base64
    import binascii
    import io

    from PIL import Image, UnidentifiedImageError

    from app import storage

    project = _project(db, user, project_id)
    purchase_flow.require_paid(db, project)
    if project.book_approved_at:
        raise HTTPException(409, "O livro ja foi aprovado para impressao")
    book_profile.require_stage(project, "book_ready")
    request = {"adjustment": body.adjustment.strip()}
    if body.composition:
        raw = body.composition.split(",", 1)[-1]
        try:
            data = base64.b64decode(raw, validate=True)
            image = Image.open(io.BytesIO(data))
            image.load()
        except (binascii.Error, ValueError, UnidentifiedImageError, OSError) as exc:
            raise HTTPException(422, "Envie a imagem da capa em PNG ou JPG") from exc
        if min(image.size) < 256:
            raise HTTPException(422, "A imagem da capa é pequena demais")
        out = io.BytesIO()
        image.convert("RGB").save(out, "PNG")
        key = f"projects/{project.id}/cover-reference/{uuid.uuid4()}.png"
        storage.put_bytes(key, out.getvalue(), "image/png")
        request["composition_key"] = key
    edits = list((project.book_profile or {}).get("cover_redo_requests") or [])[-19:]
    edits.append({**request, "at": purchase_flow.timestamp()})
    book_profile.update(project, cover_redo_requests=edits)
    purchase_flow.update(project, full_book_ready_at=None)
    invalidate_print(db, project)
    return accept_job(
        jobs.enqueue_job(
            db,
            user=user,
            project=project,
            job_type=JobType.EBOOK,
            idempotency_key=None,
            payload={
                "master_page": True,
                "page": 1,
                "cover_redo": request,
                "skip_page": True,
            },
        )
    )


@router.get("/{project_id}/preview/package")
def preview_package(
    project_id: uuid.UUID, user: User = Depends(require_adult_user), db: Session = Depends(get_db)
):
    import hashlib
    import io
    import tempfile
    import zipfile

    from fastapi.responses import StreamingResponse
    from PIL import Image
    from starlette.background import BackgroundTask

    from app import storage
    from app.models import Asset
    from app.services import editorial_profile
    from app.services.privacy import require_photo_authorization

    project = get_owned_project(db, user, project_id)
    require_photo_authorization(db, project.id)
    if not (project.purchase_flow or {}).get("preview_ready_at"):
        raise HTTPException(409, "Aguarde a prévia atual terminar")
    assets = db.scalars(select(Asset).where(Asset.project_id == project.id)).all()
    output = tempfile.TemporaryFile()
    digests = set()
    try:
        # PNGs are already compressed; keep the archive on disk, not in API RAM.
        with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
            for lang in [project.language or "pt-BR"]:
                for role in editorial_profile.ROLES:
                    matches = [
                        a
                        for a in assets
                        if (a.meta or {}).get("workflow") == 1
                        and a.meta.get("language") == lang
                        and a.meta.get("role") == role
                        and (
                            a.meta.get("validation", {}).get("status") == "valid"
                            or (
                                a.meta.get("validation", {}).get("status") == "awaiting_user_review"
                                and a.meta.get("validation", {}).get("reviewer") == "user"
                                and a.meta.get("validation", {}).get("method")
                                in {"technical_integrity_only", "automatic_review_advisory"}
                            )
                        )
                        and (
                            not project.book_profile.get("editorial")
                            or a.meta.get("editorial") == project.book_profile["editorial"]
                        )
                    ]
                    if len(matches) != 1:
                        raise HTTPException(
                            409, "Aguarde três imagens validadas antes de baixar o pacote"
                        )
                    asset = matches[0]
                    if asset.meta.get("texts") != project.book_profile["locales"][lang]:
                        raise HTTPException(409, "Atualize as imagens para os textos atuais")
                    data = storage.get_bytes(asset.storage_key)
                    if role == "03_LEITURA":
                        covers = [
                            a
                            for a in assets
                            if (a.meta or {}).get("language") == lang
                            and a.meta.get("role") == "01_CAPA"
                            and a.meta.get("workflow") == 1
                        ]
                        if (
                            len(covers) != 1
                            or asset.meta.get("cover_sha256")
                            != hashlib.sha256(storage.get_bytes(covers[0].storage_key)).hexdigest()
                        ):
                            raise HTTPException(409, "Atualize a leitura para a capa atual")
                    with Image.open(io.BytesIO(data)) as image:
                        if image.format != "PNG":
                            raise HTTPException(409, "Arquivo de prévia inválido")
                        image.verify()
                    digest = hashlib.sha256(data).hexdigest()
                    if digest in digests:
                        raise HTTPException(409, "O pacote contém imagens duplicadas")
                    digests.add(digest)
                    title = project.book_profile["locales"][lang]["title"]
                    archive.writestr(book_profile.filename(lang, role, title), data)
    except BaseException:
        output.close()
        raise
    output.seek(0)

    def chunks():
        try:
            while chunk := output.read(64 * 1024):
                yield chunk
        finally:
            output.close()

    return StreamingResponse(
        chunks(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="Storyrus-previa.zip"'},
        background=BackgroundTask(output.close),
    )
