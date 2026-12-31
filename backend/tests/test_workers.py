"""Testes do worker: avanco de estado, retry com backoff e estorno em falha.

Usa fake providers (sem rede) e storage em memoria (monkeypatch). Banco SQLite.
"""

import uuid
from datetime import UTC

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai_clients.base import ImageResult, ProviderError, TextResult, VideoJob
from app.database import Base
from app.models import Asset, AssetKind, Job, JobStatus, Project, ProjectStatus, User
from app.workers import handlers, runner


# ---- infra de teste ----
@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    s = Session()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def mem_storage(monkeypatch):
    store: dict[str, bytes] = {}
    monkeypatch.setattr("app.storage.put_bytes", lambda k, d, ct="x": store.setdefault(k, d) or k)
    monkeypatch.setattr("app.storage.get_bytes", lambda k: store.get(k, b"bytes"))
    # handlers e storage referenciam o mesmo modulo; cobre ambos os imports
    monkeypatch.setattr(
        handlers.storage, "put_bytes", lambda k, d, ct="x": store.setdefault(k, d) or k
    )
    monkeypatch.setattr(handlers.storage, "get_bytes", lambda k: store.get(k, b"bytes"))
    return store


def _seed(db, status=ProjectStatus.CREATED, credits=10):
    u = User(email=f"{uuid.uuid4().hex}@t.com", password_hash="x", credits=credits)
    db.add(u)
    db.flush()
    p = Project(user_id=u.id, status=status.value, style="cartoon")
    db.add(p)
    db.flush()
    return u, p


def _job(db, project, jtype, cost=1, payload=None):
    j = Job(
        project_id=project.id,
        type=jtype,
        status=JobStatus.PENDING.value,
        cost_credits=cost,
        result={"payload": payload} if payload else None,
    )
    db.add(j)
    db.commit()
    db.refresh(j)
    return j


# ---- fakes ----
class FakeImage:
    name = "fake-img"

    async def generate_character(self, **kw):
        return ImageResult(image_bytes=b"CHAR", mime_type="image/png", cost_usd=0.04)

    async def generate_realistic(self, **kw):
        return ImageResult(image_bytes=b"REAL", mime_type="image/png", cost_usd=0.04)

    async def generate_scene(self, **kw):
        return ImageResult(image_bytes=b"SCENE", mime_type="image/png", cost_usd=0.04)

    async def refine_identity(self, **kw):
        return ImageResult(image_bytes=b"REFINED", mime_type="image/png", cost_usd=0.03)

    async def refine_character(self, **kw):
        return ImageResult(image_bytes=b"REFINED", mime_type="image/png", cost_usd=0.04)

    async def refine_scene(self, **kw):
        return ImageResult(image_bytes=b"SCENE_R", mime_type="image/png", cost_usd=0.03)


@pytest.fixture(autouse=True)
def _default_face_score_ok(monkeypatch):
    """Sem InsightFace real: juiz devolve nota alta salvo se o teste sobrescrever."""

    async def high_score(_photo, _scene, **_k):
        return 0.91

    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers, "get_text_provider", lambda: FakeText())


class FakeText:
    name = "fake-text"

    async def moderate_book_input(self, **kw):
        return TextResult(text='{"flagged":false}', cost_usd=0, meta={"flagged": False})

    async def generate_story(self, **kw):
        return TextResult(text="Pagina 1: ola.\nPagina 2: fim.")


class FlakyText(FakeText):
    name = "flaky"

    def __init__(self):
        self.calls = 0

    async def generate_story(self, **kw):
        self.calls += 1
        if self.calls < 3:
            raise ProviderError("rate limit", transient=True)
        return TextResult(text="Pagina 1: ok.")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "job_type", ["STORY", "EBOOK", "STORYBOARD", "AVATAR", "REALISTIC", "EXTRA_CHARACTER"]
)
async def test_safety_block_prevents_every_paid_handler(db, monkeypatch, job_type):
    class BlockedText(FakeText):
        async def moderate_book_input(self, **kw):
            return TextResult(text='{"flagged":true}', cost_usd=0, meta={"flagged": True})

    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "skip_openai", False)
    monkeypatch.setattr(handlers, "get_text_provider", lambda: BlockedText())
    _, project = _seed(db)
    job = _job(db, project, job_type)
    called = False

    async def paid_handler(*_):
        nonlocal called
        called = True

    await runner._process_job_inner(db, job, paid_handler)
    assert job.status == "FAILED"
    assert job.error == "INPUT_SAFETY_BLOCKED"
    assert called is False


@pytest.mark.asyncio
@pytest.mark.parametrize("translated", [True, False])
async def test_outer_timeout_keeps_uncertain_request_blocked(db, translated):
    import asyncio

    from app.ai_clients.request_journal import client_request_id, journaled

    class SlowProvider:
        @journaled("test:slow")
        async def generate(self):
            client_request_id()
            await asyncio.Event().wait()

    async def handler(*_):
        try:
            await asyncio.wait_for(SlowProvider().generate(), timeout=0.001)
        except TimeoutError:
            if translated:
                raise ProviderError("imagens não concluídas", transient=False)
            raise

    _, project = _seed(db)
    job = _job(db, project, "EBOOK")
    await runner._process_job_inner(db, job, handler)
    assert job.status == "FAILED"
    assert job.error == "GENERATION_OUTCOME_UNKNOWN"
    assert job.attempts == 1
    assert job.result["last_provider_error"]["outcome_unknown"] is True
    assert job.result["last_provider_error"]["client_request_id"]


# ---- testes ----
def test_backoff_is_exponential_and_capped():
    a, b, c = runner.backoff_delay(1), runner.backoff_delay(2), runner.backoff_delay(3)
    assert a < b < c
    assert runner.backoff_delay(50) <= 60.0  # teto


def test_jobs_queue_composite_index_defined():
    """STO-30: modelo declara indice (status, created_at) no lugar do so-status."""
    names = {ix.name for ix in Job.__table__.indexes}
    assert "ix_jobs_status_created_at" in names
    assert "ix_jobs_status" not in names
    cols = next(ix for ix in Job.__table__.indexes if ix.name == "ix_jobs_status_created_at")
    assert [c.name for c in cols.columns] == ["status", "created_at"]


def test_claim_next_fifo_by_created_at(db):
    """STO-30: claim pega o PENDING mais antigo primeiro."""
    from datetime import datetime, timedelta

    _, p = _seed(db)
    older = _job(db, p, "STORY")
    newer = _job(db, p, "STORY")
    skipped = _job(db, p, "STORY")
    older.created_at = datetime.now(UTC) - timedelta(minutes=10)
    newer.created_at = datetime.now(UTC) - timedelta(minutes=1)
    skipped.status = JobStatus.DONE.value
    skipped.created_at = datetime.now(UTC) - timedelta(minutes=20)
    db.commit()

    first = runner.claim_next(db)
    assert first is not None and first.id == older.id
    assert first.status == JobStatus.RUNNING.value

    second = runner.claim_next(db)
    assert second is not None and second.id == newer.id

    assert runner.claim_next(db) is None


def test_reclaim_stale_running_jobs(db, monkeypatch):
    """STO-9: RUNNING sem heartbeat recente volta a PENDING."""
    from datetime import datetime, timedelta

    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 60.0)
    monkeypatch.setattr(runner.settings, "job_heartbeat_interval_s", 0.0)
    _, p = _seed(db)
    j = _job(db, p, "STORY")
    j.status = JobStatus.RUNNING.value
    j.updated_at = datetime.now(UTC) - timedelta(seconds=120)
    db.commit()

    n = runner.reclaim_stale_jobs(db)
    db.refresh(j)
    assert n == 1
    assert j.status == JobStatus.PENDING.value
    assert j.result and "reclaimed_at" in j.result


def test_reclaim_preview_job_antes_do_timeout_geral(db, monkeypatch):
    """Prévia RUNNING sem pulso volta em 3 min; um job comum espera a janela longa."""
    from datetime import datetime, timedelta

    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 900.0)
    monkeypatch.setattr(runner.settings, "preview_stale_timeout_s", 180.0)
    _, project = _seed(db)
    preview = _job(db, project, "AVATAR")
    preview.status = JobStatus.RUNNING.value
    preview.updated_at = datetime.now(UTC) - timedelta(seconds=200)
    preview.result = {"payload": {"preview_chain": True}}
    other = _job(db, project, "STORY")
    other.status = JobStatus.RUNNING.value
    other.updated_at = datetime.now(UTC) - timedelta(seconds=200)
    db.commit()

    assert runner.reclaim_stale_jobs(db) == 1
    db.refresh(preview)
    db.refresh(other)
    assert preview.status == JobStatus.PENDING.value
    assert other.status == JobStatus.RUNNING.value


def test_reclaim_pagina_do_livro_pago_em_3_min(db, monkeypatch):
    """Se a instância reinicia na montagem, a página paga volta em 3 min, não em 15."""
    from datetime import datetime, timedelta

    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 900.0)
    monkeypatch.setattr(runner.settings, "preview_stale_timeout_s", 180.0)
    _, project = _seed(db)
    page = _job(db, project, "EBOOK")
    page.status = JobStatus.RUNNING.value
    page.updated_at = datetime.now(UTC) - timedelta(seconds=200)
    page.result = {"payload": {"master_page": True, "page": 20, "purchase_full_book": True}}
    fresh = _job(db, project, "EBOOK")
    fresh.status = JobStatus.RUNNING.value
    fresh.updated_at = datetime.now(UTC) - timedelta(seconds=60)
    fresh.result = {"payload": {"master_page": True, "page": 19, "purchase_full_book": True}}
    db.commit()

    assert runner.reclaim_stale_jobs(db) == 1
    db.refresh(page)
    db.refresh(fresh)
    assert page.status == JobStatus.PENDING.value
    assert fresh.status == JobStatus.RUNNING.value


def test_reclaim_skips_fresh_running_jobs(db, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 60.0)
    _, p = _seed(db)
    j = _job(db, p, "STORY")
    j.status = JobStatus.RUNNING.value
    j.updated_at = datetime.now(UTC)
    db.commit()

    assert runner.reclaim_stale_jobs(db) == 0
    db.refresh(j)
    assert j.status == JobStatus.RUNNING.value


def test_reclaim_exhausted_job_fails_and_refunds_once(db, monkeypatch):
    from datetime import datetime, timedelta

    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 60.0)
    user, project = _seed(db, credits=0)
    job = _job(db, project, "STORY", cost=2)
    job.status = JobStatus.RUNNING.value
    job.attempts = runner.settings.job_max_attempts
    job.updated_at = datetime.now(UTC) - timedelta(seconds=120)
    db.commit()
    assert runner.reclaim_stale_jobs(db) == 0
    db.refresh(job)
    db.refresh(user)
    assert job.status == JobStatus.FAILED.value
    assert user.credits == 2
    assert runner.reclaim_stale_jobs(db) == 0
    db.refresh(user)
    assert user.credits == 2


@pytest.mark.asyncio
async def test_sql_failure_is_saved_instead_of_leaving_running(db, monkeypatch):
    user, project = _seed(db, credits=0)
    job = _job(db, project, "STORY", cost=2)
    job.status = JobStatus.RUNNING.value
    db.commit()

    async def broken_handler(db, job):
        db.add(User(email=user.email, password_hash="duplicate", credits=0))
        db.flush()

    monkeypatch.setitem(handlers.HANDLERS, "STORY", broken_handler)
    await runner.process_job(db, job)
    db.refresh(job)
    db.refresh(user)
    assert job.status == JobStatus.FAILED.value
    assert "IntegrityError" in job.error
    assert user.credits == 2


async def test_run_once_reclaims_then_processes(db, mem_storage, monkeypatch):
    from datetime import datetime, timedelta

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(runner.settings, "job_stale_timeout_s", 30.0)
    monkeypatch.setattr(runner.settings, "job_heartbeat_interval_s", 0.0)
    monkeypatch.setattr(runner.settings, "worker_batch_size", 5)
    _, p = _seed(db)
    j = _job(db, p, "STORY")
    j.status = JobStatus.RUNNING.value
    j.updated_at = datetime.now(UTC) - timedelta(seconds=120)
    db.commit()

    n = await runner.run_once(db)
    db.refresh(j)
    assert n >= 1
    assert j.status == JobStatus.DONE.value


async def test_avatar_advances_state(db, mem_storage, monkeypatch):
    async def high_score(_photo, _scene, **_k):
        return 0.91

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR")

    await runner.process_job(db, j)

    db.refresh(p)
    db.refresh(j)
    assert j.status == JobStatus.DONE.value
    assert p.status == ProjectStatus.AVATAR_READY.value
    assert p.character_ref and "storage_key" in p.character_ref
    # generate_character + refine_identity (OpenAI)
    assert mem_storage[p.character_ref["storage_key"]] == b"REFINED"
    # generate 0.04 + refine 0.03
    assert float(j.cost_usd) == 0.07


async def test_avatar_high_face_still_runs_fal_once(db, mem_storage, monkeypatch):
    """Nota alta nao pula o refine: o retrato e a ancora das paginas."""
    heads: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

    async def high_score(_photo, _scene, **_k):
        return 0.91

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "AVATAR"))
    assert heads == [1]


async def test_avatar_skips_local_face_judge_when_disabled(db, mem_storage, monkeypatch):
    """Instancias pequenas usam o refine da OpenAI sem carregar o buffalo_l."""
    score_calls: list[int] = []

    async def score_must_not_run(_photo, _scene, **_k):
        score_calls.append(1)
        return 0.91

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers, "score_face_match", score_must_not_run)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "avatar_face_match", False)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "AVATAR"))

    db.refresh(p)
    assert score_calls == []
    assert p.character_ref
    assert mem_storage[p.character_ref["storage_key"]] == b"REFINED"


async def test_avatar_falls_back_to_generate_realistic(db, mem_storage, monkeypatch):
    realistic_calls: list[int] = []

    class BoomThenRealistic(FakeImage):
        async def generate_character(self, **kw):
            raise ProviderError("OpenAI fora", transient=False)

        async def generate_realistic(self, **kw):
            realistic_calls.append(1)
            return await super().generate_realistic(**kw)

    async def high_score(_photo, _scene, **_k):
        return 0.91

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: BoomThenRealistic())
    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR")

    await runner.process_job(db, j)

    db.refresh(p)
    db.refresh(j)
    assert realistic_calls == [1]
    assert j.status == JobStatus.DONE.value
    assert p.status == ProjectStatus.AVATAR_READY.value
    assert mem_storage[p.character_ref["storage_key"]] == b"REFINED"


async def test_avatar_low_face_retries_fal_swap(db, mem_storage, monkeypatch):
    heads: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return ImageResult(
                image_bytes=f"SWAP{len(heads)}".encode(),
                mime_type="image/png",
                cost_usd=0.03,
            )

        async def refine_character(self, **kw):
            raise AssertionError("avatar usa so refine_identity")

    async def low_score(_photo, _scene, **_k):
        return 0.4

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "score_face_match", low_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "avatar_face_match_min", 0.80)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR")

    await runner.process_job(db, j)

    db.refresh(p)
    assert heads == [1, 1]
    assert mem_storage[p.character_ref["storage_key"]] == b"SWAP2"


async def test_avatar_face_judge_none_retries_then_fails(db, mem_storage, monkeypatch):
    """STO-37: juiz sem nota nao soft-skip — retenta refine e falha visivel."""
    heads: list[int] = []
    score_calls: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

    async def no_score(_photo, _scene, **_k):
        score_calls.append(1)
        return None

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "score_face_match", no_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "face_match_retries", 2)
    monkeypatch.setattr(handlers.settings, "job_max_attempts", 1)
    monkeypatch.setattr("app.workers.handlers.avatar.asyncio.sleep", no_sleep)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR")

    await runner.process_job(db, j)

    db.refresh(j)
    assert j.status == JobStatus.FAILED.value
    assert "juiz de rosto" in (j.error or "")
    assert heads == [1, 1]
    # 2 passes x 2 retries de scoring
    assert len(score_calls) == 4


async def test_preview_avatar_continues_when_face_judge_has_no_score(db, mem_storage, monkeypatch):
    """Prévia segue se o InsightFace não der nota. Cartoon e modelo ausente não travam o livro."""

    async def no_score(_photo, _scene, **_k):
        return None

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers, "score_face_match", no_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "face_match_retries", 1)
    monkeypatch.setattr("app.workers.handlers.avatar.asyncio.sleep", no_sleep)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR", payload={"preview_chain": True})

    await runner.process_job(db, j)

    db.refresh(j)
    db.refresh(p)
    assert j.status == JobStatus.DONE.value
    assert p.character_ref
    stories = db.scalars(select(Job).where(Job.project_id == p.id, Job.type == "STORY")).all()
    assert len(stories) == 1
    assert stories[0].status == JobStatus.PENDING.value


async def test_avatar_face_judge_exception_retries_then_succeeds(db, mem_storage, monkeypatch):
    """STO-37: falha transitória do juiz retenta e segue se a nota voltar."""
    score_calls: list[int] = []

    async def flaky_then_high(_photo, _scene, **_k):
        score_calls.append(1)
        if len(score_calls) < 2:
            raise RuntimeError("juiz offline")
        return 0.91

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers, "score_face_match", flaky_then_high)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "face_match_retries", 3)
    monkeypatch.setattr("app.workers.handlers.avatar.asyncio.sleep", no_sleep)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()
    j = _job(db, p, "AVATAR")

    await runner.process_job(db, j)

    db.refresh(j)
    db.refresh(p)
    assert j.status == JobStatus.DONE.value
    assert p.status == ProjectStatus.AVATAR_READY.value
    assert len(score_calls) == 2


async def test_avatar_face_judge_recovers_on_second_fal(db, mem_storage, monkeypatch):
    """STO-37: sem nota no 1o passe -> segundo refine; nota boa no 2o -> aceita."""
    heads: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return ImageResult(
                image_bytes=f"PASS{len(heads)}".encode(),
                mime_type="image/png",
                cost_usd=0.03,
            )

    async def score(_photo, scene, **_k):
        if scene == b"PASS2":
            return 0.91
        return None

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "score_face_match", score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "face_match_retries", 1)
    monkeypatch.setattr("app.workers.handlers.avatar.asyncio.sleep", no_sleep)
    _, p = _seed(db)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "AVATAR"))
    db.refresh(p)
    assert heads == [1, 1]
    assert mem_storage[p.character_ref["storage_key"]] == b"PASS2"


async def test_story_then_ebook_flow(db, mem_storage, monkeypatch):
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    db.commit()

    await runner.process_job(db, _job(db, p, "STORY"))
    db.refresh(p)
    assert p.status == ProjectStatus.STORY_READY.value and "Pagina" in p.story_text

    await runner.process_job(db, _job(db, p, "EBOOK"))
    db.refresh(p)
    assert p.status == ProjectStatus.EBOOK_READY.value and p.ebook_url


async def test_retry_then_success(db, mem_storage, monkeypatch):
    # backoff zero para nao atrasar o teste
    monkeypatch.setattr(runner.settings, "retry_backoff_base_s", 0.0)
    monkeypatch.setattr(runner.settings, "retry_backoff_max_s", 0.0)
    flaky = FlakyText()
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: flaky)
    _, p = _seed(db)
    j = _job(db, p, "STORY")

    await runner.process_job(db, j)

    db.refresh(j)
    assert j.status == JobStatus.DONE.value
    assert j.attempts == 3  # 2 falhas transitorias + sucesso


@pytest.mark.asyncio
async def test_unknown_provider_outcome_is_not_retried_and_keeps_diagnostics(
    db, mem_storage, monkeypatch
):
    calls = 0

    async def unknown_result(_db, _job):
        nonlocal calls
        calls += 1
        raise ProviderError(
            "image response timed out",
            transient=True,
            retry_safe=False,
            outcome_unknown=True,
            request_id="req-server",
            client_request_id="req-client",
        )

    monkeypatch.setitem(handlers.HANDLERS, "STORY", unknown_result)
    _, project = _seed(db)
    job = _job(db, project, "STORY")

    await runner.process_job(db, job)

    db.refresh(job)
    assert calls == 1
    assert job.attempts == 1
    assert job.status == JobStatus.FAILED.value
    diagnostics = job.result["last_provider_error"]
    assert diagnostics["request_id"] == "req-server"
    assert diagnostics["client_request_id"] == "req-client"
    assert diagnostics["retry_safe"] is False
    assert diagnostics["outcome_unknown"] is True
    assert diagnostics["recorded_at"]


def test_is_transient_exception_classifies_network_blips():
    import httpx

    assert runner.is_transient_exception(ConnectionError("reset"))
    assert runner.is_transient_exception(TimeoutError("timed out"))
    assert runner.is_transient_exception(ConnectionResetError("peer reset"))
    assert runner.is_transient_exception(httpx.ConnectError("dns"))
    assert runner.is_transient_exception(ProviderError("rate limit", transient=True))
    assert not runner.is_transient_exception(
        ProviderError("unknown outcome", transient=True, retry_safe=False, outcome_unknown=True)
    )
    assert not runner.is_transient_exception(ProviderError("bad config", transient=False))
    assert not runner.is_transient_exception(ValueError("bug"))
    assert not runner.is_transient_exception(KeyError("missing"))

    wrapped = RuntimeError("wrap")
    wrapped.__cause__ = ConnectionError("reset")
    assert runner.is_transient_exception(wrapped)


async def test_unexpected_transient_retries_then_success(db, mem_storage, monkeypatch):
    """STO-36: ConnectionError / TimeoutError nao falham na 1a tentativa."""
    monkeypatch.setattr(runner.settings, "retry_backoff_base_s", 0.0)
    monkeypatch.setattr(runner.settings, "retry_backoff_max_s", 0.0)
    calls = {"n": 0}

    class FlakyNet:
        async def generate_story(self, **kw):
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionError("temporary network blip")
            return TextResult(text="Pagina 1: ok.")

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FlakyNet())
    _, p = _seed(db)
    j = _job(db, p, "STORY")

    await runner.process_job(db, j)

    db.refresh(j)
    assert j.status == JobStatus.DONE.value
    assert j.attempts == 3
    assert calls["n"] == 3


async def test_unexpected_non_transient_fails_immediately(db, mem_storage, monkeypatch):
    """Bug de codigo (ValueError) continua falhando na hora e estorna credito."""

    class Boom:
        async def generate_story(self, **kw):
            raise ValueError("bug no handler")

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: Boom())
    u, p = _seed(db, credits=10)
    j = _job(db, p, "STORY", cost=1)
    u.credits -= 1
    db.commit()

    await runner.process_job(db, j)

    db.refresh(j)
    db.refresh(u)
    assert j.status == JobStatus.FAILED.value
    assert j.attempts == 1
    assert "ValueError" in (j.error or "")
    assert u.credits == 10


async def test_unexpected_transient_exhausts_attempts(db, mem_storage, monkeypatch):
    monkeypatch.setattr(runner.settings, "retry_backoff_base_s", 0.0)
    monkeypatch.setattr(runner.settings, "retry_backoff_max_s", 0.0)
    monkeypatch.setattr(runner.settings, "job_max_attempts", 3)

    class AlwaysDown:
        async def generate_story(self, **kw):
            raise TimeoutError("upstream hung")

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: AlwaysDown())
    u, p = _seed(db, credits=10)
    j = _job(db, p, "STORY", cost=1)
    u.credits -= 1
    db.commit()

    await runner.process_job(db, j)

    db.refresh(j)
    db.refresh(u)
    assert j.status == JobStatus.FAILED.value
    assert j.attempts == 3
    assert "TimeoutError" in (j.error or "")
    assert u.credits == 10


async def test_permanent_failure_refunds_credits(db, mem_storage, monkeypatch):
    class Boom:
        async def generate_story(self, **kw):
            raise ProviderError("config invalida", transient=False)

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: Boom())
    u, p = _seed(db, credits=10)
    j = _job(db, p, "STORY", cost=1)
    # simula debito previo (como o endpoint faria)
    u.credits -= 1
    db.commit()

    await runner.process_job(db, j)

    db.refresh(j)
    db.refresh(u)
    assert j.status == JobStatus.FAILED.value
    assert u.credits == 10  # estorno do credito debitado


async def test_video_create_and_poll(db, mem_storage, monkeypatch):
    class FakeVideo:
        def __init__(self):
            self.polls = 0

        async def create_video(self, **kw):
            return VideoJob(provider_task_id="t1", status="RUNNING")

        async def poll_video(self, **kw):
            self.polls += 1
            return VideoJob(provider_task_id="t1", status="DONE", video_url="https://cdn/v.mp4")

    monkeypatch.setattr(handlers, "get_video_provider", lambda *a, **k: FakeVideo())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(runner.settings, "video_poll_interval_s", 0.0)
    # evita baixar o video de verdade -> guarda a URL do provedor
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    db.commit()
    j = _job(db, p, "VIDEO", cost=5, payload={"duration_s": 10})

    await runner.process_job(db, j)

    db.refresh(p)
    db.refresh(j)
    assert j.status == JobStatus.DONE.value
    assert p.status == ProjectStatus.VIDEO_READY.value
    assert p.video_url


async def test_video_prefers_keyframe_reference(db, mem_storage, monkeypatch):
    """Keyframe da cena 1 tem prioridade sobre character_ref / realistic."""
    created = {}

    class FakeVideo:
        async def create_video(self, **kw):
            created["image"] = kw["image"]
            created["duration_s"] = kw["duration_s"]
            return VideoJob(provider_task_id="t1", status="DONE", video_url="https://cdn/v.mp4")

        async def poll_video(self, **kw):
            return VideoJob(provider_task_id="t1", status="DONE", video_url="https://cdn/v.mp4")

    monkeypatch.setattr(handlers, "get_video_provider", lambda *a, **k: FakeVideo())
    monkeypatch.setattr(handlers, "_use_video_offline", lambda: False)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(runner.settings, "video_poll_interval_s", 0.0)

    store = mem_storage
    store["char1"] = b"CHAR"
    store["kf1"] = b"KEYFRAME1"
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PAGE_IMAGE.value,
            storage_key="kf1",
            meta={"keyframe": 1},
        )
    )
    db.commit()
    j = _job(db, p, "VIDEO", cost=5, payload={"duration_s": 5})

    await runner.process_job(db, j)

    assert created["image"] == b"KEYFRAME1"
    assert created["duration_s"] == 5
    db.refresh(p)
    assert p.status == ProjectStatus.VIDEO_READY.value


async def test_video_uses_character_ref_not_realistic(db, mem_storage, monkeypatch):
    """Sem keyframe, o vídeo usa o avatar 3D — não a imagem realística extra."""
    created = {}

    class FakeVideo:
        async def create_video(self, **kw):
            created["image"] = kw["image"]
            return VideoJob(provider_task_id="t1", status="DONE", video_url="https://cdn/v.mp4")

        async def poll_video(self, **kw):
            return VideoJob(provider_task_id="t1", status="DONE", video_url="https://cdn/v.mp4")

    monkeypatch.setattr(handlers, "get_video_provider", lambda *a, **k: FakeVideo())
    monkeypatch.setattr(handlers, "_use_video_offline", lambda: False)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(runner.settings, "video_poll_interval_s", 0.0)

    store = mem_storage
    store["char1"] = b"CHAR3D"
    store["real1"] = b"REALISTIC"
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.REALISTIC.value,
            storage_key="real1",
        )
    )
    db.commit()
    j = _job(db, p, "VIDEO", cost=5, payload={"duration_s": 5})

    await runner.process_job(db, j)

    assert created["image"] == b"CHAR3D"


async def test_avatar_clears_approvals(db, mem_storage, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    p.character_approved_at = datetime.now(UTC)
    p.book_approved_at = datetime.now(UTC)
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "AVATAR"))

    db.refresh(p)
    assert p.character_approved_at is None
    assert p.book_approved_at is None


async def test_narrated_video_gif_fallback(db, mem_storage, monkeypatch):
    """Sem ffmpeg: monta GIF a partir do storyboard + TTS mock."""
    from app.media import assemble as assemble_mod

    class FakeTts:
        name = "fake"

        async def synthesize(self, text, **kw):
            return b"ID3fakeaudio"

    monkeypatch.setattr("app.media.tts.get_tts_provider", lambda **kw: FakeTts())
    monkeypatch.setattr(assemble_mod, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(handlers.settings, "offline_fallback", True)

    store = mem_storage
    store["char1"] = b"CHARIMG"
    # PIL precisa de PNG real para o GIF fallback — gera um PNG minimo
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (64, 64), (200, 180, 160)).save(buf, format="PNG")
    store["char1"] = buf.getvalue()

    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: Ola.\nPagina 2: Fim."
    sb = {
        "scenes": [
            {"n": 1, "narration": "Ola mundo.", "video_prompt": "wave"},
            {"n": 2, "narration": "Fim da historia.", "video_prompt": "bow"},
        ]
    }
    import json

    store["sb1"] = json.dumps(sb).encode()
    db.add(Asset(project_id=p.id, kind=AssetKind.STORYBOARD.value, storage_key="sb1"))
    db.commit()
    j = _job(db, p, "NARRATED_VIDEO", cost=8)

    await runner.process_job(db, j)

    db.refresh(p)
    db.refresh(j)
    assert j.status == JobStatus.DONE.value
    assert p.narrated_video_url
    assert store[p.narrated_video_url].startswith(b"GIF") or len(store[p.narrated_video_url]) > 10


def test_clamp_kling_duration():
    assert handlers._clamp_kling_duration(5) == 5
    assert handlers._clamp_kling_duration(7) == 5
    assert handlers._clamp_kling_duration(8) == 10
    assert handlers._clamp_kling_duration(10) == 10


async def test_refine_scene_can_be_disabled(monkeypatch):
    """EBOOK_REFINE_SCENE=false corta o segundo passe (metade das chamadas do livro)."""
    calls: list[dict] = []

    class Counting(FakeImage):
        async def refine_scene(self, **kw):
            calls.append(kw)
            return await super().refine_scene(**kw)

    provider = Counting()
    scene = ImageResult(image_bytes=b"SCENE", mime_type="image/png")

    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", False)
    kept = await handlers._refine_scene(provider, b"char", scene, "style")
    assert kept is scene
    assert calls == []

    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", True)
    refined = await handlers._refine_scene(provider, b"char", scene, "style")
    assert refined.image_bytes == b"SCENE_R"
    assert len(calls) == 1


async def test_ebook_catalog_uses_illustration_notes(db, mem_storage, monkeypatch):
    """Livro de catálogo ilustra a nota (ex. arara), não inventa a cena pelo texto."""
    from app.models import JobType
    from app.story_templates import render_template

    prompts: list[str] = []

    class RecordingImage(FakeImage):
        async def generate_scene(self, **kw):
            prompts.append(kw.get("prompt") or "")
            return await super().generate_scene(**kw)

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: RecordingImage())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)

    _, p = _seed(db)
    p.child_name = "Matteo"
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = render_template("alfabeto_amazonia", "Matteo", gender="boy")
    p.status = ProjectStatus.STORY_READY.value
    db.add(
        Job(
            project_id=p.id,
            type=JobType.STORY.value,
            status=JobStatus.DONE.value,
            cost_credits=0,
            result={"source": "template", "template_id": "alfabeto_amazonia"},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    db.refresh(p)
    assert p.status == ProjectStatus.EBOOK_READY.value
    # P1 dedicatória não gera cena; P3 (arara) usa a nota do catálogo
    assert len(prompts) == 28
    name_page = prompts[0]
    assert "lado esquerdo" in name_page
    assert "'wide'" in name_page
    assert "PROIBIDO desenhar letras" in name_page
    assert "destaque UM animal" not in name_page
    arara = prompts[1]
    assert "'medium'" in arara
    assert "letra grande abstrata A" in arara
    assert "arara" in arara.lower()
    assert "Pagina de alfabeto" in arara
    assert "NUNCA texto legivel" in arara
    macaco = prompts[13]
    assert "pulando de galho em galho" in macaco
    assert "letra grande abstrata M" in macaco


async def test_ebook_catalog_extras_by_template(db, mem_storage, monkeypatch):
    """Cada livro da série educativa injeta o extra de cena correspondente."""
    from app.models import JobType
    from app.story_templates import render_template

    recorded: dict[str, list[str]] = {}

    class RecordingImage(FakeImage):
        def __init__(self):
            self._tid = ""

        async def generate_scene(self, **kw):
            recorded.setdefault(self._tid, []).append(kw.get("prompt") or "")
            return await super().generate_scene(**kw)

    img = RecordingImage()
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: img)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)

    cases = (
        ("alfabeto_frutas", 28, "abacaxi", "Pagina de alfabeto"),
        ("numeros_1_15", 17, "UMA maca", "Pagina de numeros"),
        ("cores_basicas", 14, "cor dominante PRETO", "Pagina de cores"),
        ("grande_pequeno", 14, "elefante", "Pagina de opostos"),
    )
    for tid, n_scenes, marker, extra in cases:
        img._tid = tid
        _, p = _seed(db)
        p.child_name = "Matteo"
        p.character_ref = {"storage_key": "char1", "mime": "image/png"}
        p.story_text = render_template(tid, "Matteo", gender="boy")
        p.status = ProjectStatus.STORY_READY.value
        db.add(
            Job(
                project_id=p.id,
                type=JobType.STORY.value,
                status=JobStatus.DONE.value,
                cost_credits=0,
                result={"source": "template", "template_id": tid},
            )
        )
        db.commit()
        await runner.process_job(db, _job(db, p, "EBOOK"))
        db.refresh(p)
        assert p.status == ProjectStatus.EBOOK_READY.value, tid
        prompts = recorded[tid]
        assert len(prompts) == n_scenes, tid
        # Dedicatoria nao ilustra; a 1a cena pode ser pagina de nome (sem extra de alfabeto).
        assert any(extra in p for p in prompts), tid
        assert any(marker.lower() in p.lower() for p in prompts), tid


async def test_storyboard_does_not_generate_keyframes(db, mem_storage, monkeypatch):
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.commit()

    await runner.process_job(db, _job(db, p, "STORYBOARD"))

    pages = db.scalars(
        select(Asset).where(Asset.project_id == p.id, Asset.kind == AssetKind.PAGE_IMAGE.value)
    ).all()
    assert pages == []
    boards = db.scalars(
        select(Asset).where(Asset.project_id == p.id, Asset.kind == AssetKind.STORYBOARD.value)
    ).all()
    assert len(boards) == 1


async def test_ebook_invent_uses_storyboard_scene_not_caption(db, mem_storage, monkeypatch):
    import json

    class BriefText(FakeText):
        async def generate_storyboard(self, **kw):
            return TextResult(
                text=json.dumps(
                    {
                        "title": "T",
                        "scenes": [
                            {
                                "n": 1,
                                "narration": "ola",
                                "scene": "CENA_JSON_PORQUINHO",
                                "expression": "carinho",
                                "shot": "close",
                                "costume": "pijama azul",
                                "text_band": "top",
                            },
                            {
                                "n": 2,
                                "narration": "fim",
                                "scene": "CENA_JSON_FINAL",
                                "expression": "orgulho",
                                "shot": "wide",
                                "costume": "pijama azul",
                                "text_band": "bottom",
                            },
                        ],
                    }
                )
            )

    prompts: list[str] = []

    class RecordingImage(FakeImage):
        async def generate_scene(self, **kw):
            prompts.append(kw.get("prompt") or "")
            return await super().generate_scene(**kw)

    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: BriefText())
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: RecordingImage())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    p.child_name = "Matteo"
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert any("CENA_JSON_PORQUINHO" in p for p in prompts)
    assert any("carinho" in p for p in prompts)
    assert any("ENQUADRAMENTO OBRIGATORIO" in p and "'close'" in p for p in prompts)


async def test_ebook_generate_scene_receives_costume_extra_refs(db, mem_storage, monkeypatch):
    extra_seen: list[list] = []

    class TaggedImage(FakeImage):
        async def generate_character(self, **kw):
            prompt = kw.get("prompt") or ""
            if "FIGURINO LOCK" in prompt:
                return ImageResult(image_bytes=b"COSTUME", mime_type="image/png")
            if "GRADE DE EXPRESSOES" in prompt:
                return ImageResult(image_bytes=b"EXPR", mime_type="image/png")
            return ImageResult(image_bytes=b"SHEET", mime_type="image/png")

        async def generate_scene(self, **kw):
            extra_seen.append(list(kw.get("extra_refs") or []))
            return await super().generate_scene(**kw)

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: TaggedImage())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_character_bible", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola feliz.\nPagina 2: fim."
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert extra_seen
    assert extra_seen[0][0] == b"COSTUME"
    assert b"SHEET" in extra_seen[0]


async def test_ebook_face_match_low_retries_fal_head(db, mem_storage, monkeypatch):
    heads: list[int] = []
    scenes: list[int] = []
    scene_refines: list[int] = []

    class Counting(FakeImage):
        async def generate_scene(self, **kw):
            scenes.append(1)
            return await super().generate_scene(**kw)

        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

        async def refine_scene(self, **kw):
            scene_refines.append(1)
            return await super().refine_scene(**kw)

    async def low_score(_photo, _scene, **_k):
        return 0.4

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", low_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    j = _job(db, p, "EBOOK")
    await runner.process_job(db, j)
    db.refresh(j)
    assert j.status == JobStatus.FAILED.value
    assert "identidade" in (j.error or "")
    # Cada pagina tenta 2 vezes (cena + refine_scene) antes de recusar o job
    assert len(scenes) >= 2
    assert len(scene_refines) >= 2
    assert heads == []


async def test_ebook_skips_refine_when_face_high(db, mem_storage, monkeypatch):
    heads: list[int] = []
    scene_refines: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

        async def refine_scene(self, **kw):
            scene_refines.append(1)
            return await super().refine_scene(**kw)

    async def high_score(_photo, _scene, **_k):
        return 0.91

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert scene_refines == []
    assert heads == []


async def test_ebook_generate_scene_does_not_receive_photo(db, mem_storage, monkeypatch):
    photos: list[bytes | None] = []

    class Recording(FakeImage):
        async def generate_scene(self, **kw):
            photos.append(kw.get("photo"))
            return await super().generate_scene(**kw)

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Recording())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert photos
    assert all(photo is None for photo in photos)


async def test_ebook_bible_uses_avatar_not_photo(db, mem_storage, monkeypatch):
    refs_seen: list[list[bytes]] = []

    class Recording(FakeImage):
        async def generate_character(self, **kw):
            refs_seen.append(list(kw.get("reference_images") or []))
            return await super().generate_character(**kw)

    async def high_score(_photo, _scene, **_k):
        return 0.91

    mem_storage["char1"] = b"AVATAR-BYTES"
    mem_storage["photo1"] = b"PHOTO-BYTES"
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Recording())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", high_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    monkeypatch.setattr(handlers.settings, "ebook_character_bible", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert refs_seen
    assert all(refs and refs[0] == b"AVATAR-BYTES" for refs in refs_seen)
    assert all(b"PHOTO-BYTES" not in refs for refs in refs_seen)


async def test_ebook_face_match_refine_scene_skips_fal(db, mem_storage, monkeypatch):
    heads: list[int] = []
    scene_refines: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

        async def refine_scene(self, **kw):
            scene_refines.append(1)
            return await super().refine_scene(**kw)

    async def score(_photo, scene, **_k):
        if scene == b"SCENE_R":
            return 0.91
        return 0.4

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert scene_refines == [1, 1]
    assert heads == []


async def test_ebook_face_match_none_runs_refine_scene(db, mem_storage, monkeypatch):
    heads: list[int] = []
    scene_refines: list[int] = []

    class Counting(FakeImage):
        async def refine_identity(self, **kw):
            heads.append(1)
            return await super().refine_identity(**kw)

        async def refine_scene(self, **kw):
            scene_refines.append(1)
            return await super().refine_scene(**kw)

    async def no_score(_photo, _scene, **_k):
        return None

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Counting())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", no_score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    j = _job(db, p, "EBOOK")
    await runner.process_job(db, j)
    db.refresh(j)
    assert j.status == JobStatus.FAILED.value
    assert "identidade" in (j.error or "")
    assert heads == []
    assert len(scene_refines) >= 2


async def test_ebook_fails_when_refine_scene_score_stays_low(db, mem_storage, monkeypatch):
    class Tagged(FakeImage):
        async def generate_scene(self, **kw):
            return ImageResult(image_bytes=b"SCENE", mime_type="image/png", cost_usd=0.04)

        async def refine_scene(self, **kw):
            return ImageResult(image_bytes=b"SCENE_R", mime_type="image/png", cost_usd=0.03)

        async def refine_identity(self, **kw):
            raise AssertionError("pagina nao usa refine_identity (ex-Fal)")

    async def score(_photo, scene, **_k):
        return {"SCENE": 0.40, "SCENE_R": 0.55}.get(scene.decode(), 0.0)

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: Tagged())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers, "score_face_match", score)
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_face_match", True)
    monkeypatch.setattr(handlers.settings, "ebook_refine_scene", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PHOTO.value,
            storage_key="photo1",
            meta={"adult_authorization": {"notice_version": "2026-10-29"}},
        )
    )
    db.commit()

    j = _job(db, p, "EBOOK")
    await runner.process_job(db, j)
    db.refresh(j)
    assert j.status == JobStatus.FAILED.value
    assert "identidade" in (j.error or "")


async def test_ebook_pages_persist_in_order_after_gather(db, mem_storage, monkeypatch):
    from sqlalchemy import select as sel

    class OrderedImage(FakeImage):
        async def generate_scene(self, **kw):
            prompt = kw.get("prompt") or ""
            tag = b"P1" if "Pagina 1" in prompt else b"P2"
            return ImageResult(image_bytes=tag, mime_type="image/png")

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: OrderedImage())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_page_concurrency", 2)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    pages = db.scalars(
        sel(Asset).where(Asset.project_id == p.id, Asset.kind == AssetKind.PAGE_IMAGE.value)
    ).all()
    pages = sorted(pages, key=lambda a: (a.meta or {}).get("page") or 0)
    assert [a.meta.get("page") for a in pages] == [1, 2]
    assert mem_storage[pages[0].storage_key] == b"P1"
    assert mem_storage[pages[1].storage_key] == b"P2"


async def test_ebook_bible_expression_and_costume_overlap(db, mem_storage, monkeypatch):
    import asyncio

    active = 0
    max_active = 0
    gate = asyncio.Lock()

    class SlowBible(FakeImage):
        async def generate_character(self, **kw):
            nonlocal active, max_active
            async with gate:
                active += 1
                max_active = max(max_active, active)
            await asyncio.sleep(0.05)
            async with gate:
                active -= 1
            return await super().generate_character(**kw)

    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: SlowBible())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    monkeypatch.setattr(handlers.settings, "ebook_character_bible", True)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.commit()

    await runner.process_job(db, _job(db, p, "EBOOK"))
    assert max_active >= 2


async def test_ebook_clears_old_pages_and_records_progress(db, mem_storage, monkeypatch):
    monkeypatch.setattr(handlers, "get_image_provider", lambda *a, **k: FakeImage())
    monkeypatch.setattr(handlers, "get_text_provider", lambda *a, **k: FakeText())
    monkeypatch.setattr(handlers.settings, "offline_fallback", False)
    _, p = _seed(db)
    p.character_ref = {"storage_key": "char1", "mime": "image/png"}
    p.story_text = "Pagina 1: ola.\nPagina 2: fim."
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PAGE_IMAGE.value,
            storage_key="old-page",
            meta={"page": 99},
        )
    )
    db.commit()
    job = _job(db, p, "EBOOK")

    await runner.process_job(db, job)
    db.refresh(job)
    pages = db.scalars(
        select(Asset).where(Asset.project_id == p.id, Asset.kind == AssetKind.PAGE_IMAGE.value)
    ).all()
    assert {(a.meta or {}).get("page") for a in pages} == {1, 2}
    assert job.result and job.result.get("progress") == {
        "stage": "pages",
        "done": 2,
        "total": 2,
    }


def test_job_out_includes_progress():
    from datetime import datetime

    from app.schemas import JobOut

    class _Row:
        id = uuid.uuid4()
        project_id = uuid.uuid4()
        type = "EBOOK"
        status = "RUNNING"
        provider = None
        cost_credits = 1
        cost_usd = None
        attempts = 1
        error = None
        created_at = datetime.now(UTC)
        result = {"progress": {"stage": "pages", "done": 4, "total": 11}}

    out = JobOut.model_validate(_Row())
    assert out.result == {"progress": {"stage": "pages", "done": 4, "total": 11}}


@pytest.mark.parametrize(
    "status,code,expected",
    [
        (503, "ServiceUnavailable", True),
        (429, "SlowDown", True),
        (404, "NoSuchKey", False),
        (403, "AccessDenied", False),
    ],
)
def test_storage_service_retry_does_not_retry_missing_or_forbidden_objects(status, code, expected):
    from botocore.exceptions import ClientError

    exc = ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "GetObject"
    )
    assert runner.is_transient_exception(exc) is expected


@pytest.mark.asyncio
async def test_preview_recovers_after_temporary_outage_without_new_job_or_credit_charge(
    db, monkeypatch
):
    from datetime import datetime, timedelta

    monkeypatch.setattr(runner.settings, "job_max_attempts", 1)
    monkeypatch.setattr(runner.settings, "job_heartbeat_interval_s", 0)
    monkeypatch.setattr(runner.settings, "offline_fallback", True)
    monkeypatch.setattr("app.services.privacy.photos_authorized", lambda *_: True)
    monkeypatch.setattr("app.services.spend_guard.assert_vendor_allowed", lambda *a, **kw: None)
    user, project = _seed(db, credits=7)
    job = _job(db, project, "EBOOK", cost=3, payload={"preview_chain": True})
    receipt = {"state": "done", "storage_key": "paid-art"}
    job.result = {**job.result, "paid_requests": {"image": receipt}}
    db.commit()

    async def outage(*_):
        raise ProviderError("temporary storage outage", transient=True, retry_safe=True)

    await runner._process_job_inner(db, job, outage)
    assert job.status == "PENDING" and job.error is None
    assert job.result["internal_resolution"]["state"] == "scheduled_retry"
    assert runner.claim_next(db) is None
    # A delayed job must not block another customer's work.
    _, other_project = _seed(db)
    other = _job(db, other_project, "STORY")
    assert runner.claim_next(db).id == other.id
    assert user.credits == 7
    job.result = {
        **job.result,
        "internal_resolution": {
            **job.result["internal_resolution"],
            "retry_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
        },
    }
    db.commit()
    resumed = runner.claim_next(db)
    assert resumed.id == job.id

    async def deliver(_db, current):
        assert current.result["paid_requests"]["image"] == receipt
        current.result = {**current.result, "preview_complete": True}

    await runner._process_job_inner(db, resumed, deliver)
    assert resumed.status == "DONE" and resumed.result["preview_complete"]
    assert resumed.result["internal_resolution"]["state"] == "completed"
    assert user.credits == 7


@pytest.mark.asyncio
async def test_uncertain_preview_result_is_never_automatically_requeued(db, monkeypatch):
    monkeypatch.setattr(runner.settings, "job_max_attempts", 1)
    monkeypatch.setattr(runner.settings, "job_heartbeat_interval_s", 0)
    monkeypatch.setattr(runner.settings, "offline_fallback", True)
    monkeypatch.setattr("app.services.privacy.photos_authorized", lambda *_: True)
    monkeypatch.setattr("app.services.spend_guard.assert_vendor_allowed", lambda *a, **kw: None)
    _, project = _seed(db)
    job = _job(db, project, "EBOOK", cost=0, payload={"preview_chain": True})

    async def uncertain(*_):
        raise ProviderError("unknown", transient=True, retry_safe=False, outcome_unknown=True)

    await runner._process_job_inner(db, job, uncertain)
    assert job.status == "FAILED"
    assert job.result["internal_resolution"].get("retry_at") is None
    assert runner.claim_next(db) is None


@pytest.mark.parametrize(
    "condition",
    ["eligible", "disabled", "missing", "charged", "unknown", "legacy", "complete", "active"],
)
def test_saved_preview_recovery_is_automatic_scoped_and_once(db, monkeypatch, condition):
    monkeypatch.setattr("app.services.privacy.photos_authorized", lambda *_: True)
    user, project = _seed(db, credits=7)
    project.book_profile = {
        "scene_workflow": "integrated-v1",
        "stage": "ficha",
        "automatic_image_repair_disabled": condition == "disabled",
    }
    if condition == "legacy":
        project.book_profile = {"stage": "ficha"}
    if condition == "complete":
        project.book_profile = {**project.book_profile, "stage": "preview_ready"}
    job = _job(
        db,
        project,
        "EBOOK",
        cost=3 if condition == "charged" else 0,
        payload={"preview_chain": True},
    )
    job.status = "FAILED"
    job.error = "BOOK_ART_REJECTED: visual review"
    job.result = {
        **job.result,
        "editorial_tasks": {
            "preview:integrated:checked": {"state": "failed", "attempts": 1},
            "preview:integrated": {"state": "passed"},
        },
    }
    if condition == "unknown":
        job.result = {**job.result, "paid_requests": {"image": {"state": "unknown"}}}
    for stage in ["cover:integrated", "preview:integrated", "reading:integrated"]:
        if stage == "reading:integrated" and condition == "missing":
            continue
        db.add(
            Asset(
                project_id=project.id,
                kind="editorial_source",
                storage_key=stage,
                meta={"stage": stage},
            )
        )
    if condition == "active":
        _job(db, project, "EBOOK", cost=0)
    db.commit()
    assert runner.recover_saved_previews(db) == (1 if condition == "eligible" else 0)
    assert user.credits == 7
    if condition == "eligible":
        assert job.status == "PENDING"
        assert "preview:integrated:checked" not in job.result["editorial_tasks"]
        assert job.result["editorial_tasks"]["preview:integrated"]["state"] == "passed"
        job.status = "FAILED"
        job.error = "BOOK_ART_REJECTED: budget exhausted"
        db.commit()
        assert runner.recover_saved_previews(db) == 0
    else:
        assert job.status == "FAILED"


@pytest.mark.asyncio
async def test_deploy_saves_in_flight_paid_result_and_defers_before_next_purchase(
    db, mem_storage, monkeypatch
):
    import asyncio

    from app.ai_clients.request_journal import journaled
    from app.services import process_lifecycle

    monkeypatch.setattr(runner.settings, "job_heartbeat_interval_s", 0)
    monkeypatch.setattr(runner.settings, "offline_fallback", True)
    monkeypatch.setattr("app.services.privacy.photos_authorized", lambda *_: True)
    monkeypatch.setattr("app.services.spend_guard.assert_vendor_allowed", lambda *a, **kw: None)
    user, project = _seed(db, credits=7)
    job = _job(db, project, "EBOOK", cost=3, payload={"preview_chain": True})
    started, finish = asyncio.Event(), asyncio.Event()
    calls = []

    class Provider:
        @journaled("offline:image")
        async def generate(self, name):
            calls.append(name)
            started.set()
            await finish.wait()
            return ImageResult(image_bytes=b"saved-response", cost_usd=0.01)

    provider = Provider()

    async def handler(_db, _job):
        await provider.generate("cover")
        await provider.generate("reading")

    process_lifecycle.reset()
    try:
        running = asyncio.create_task(runner._process_job_inner(db, job, handler))
        await started.wait()
        process_lifecycle.begin_shutdown()
        assert not running.done()
        finish.set()
        await running
        assert calls == ["cover"]
        assert job.status == "PENDING"
        entries = list(job.result["paid_requests"].values())
        assert len(entries) == 1 and entries[0]["state"] == "done"
        assert entries[0]["storage_key"] in mem_storage
        assert user.credits == 7
        process_lifecycle.reset()
        await runner._process_job_inner(db, job, handler)
        assert calls == ["cover", "reading"]
        assert job.status == "DONE" and user.credits == 7
    finally:
        process_lifecycle.reset()


def _story_book(db, store, p, *, back=True):
    p.language = "pt-BR"
    roles = [("01_CAPA", None, "capa")] + [("com_texto", n, f"p{n:02d}") for n in range(1, 17)]
    if back:
        roles.append(("04_CONTRACAPA", None, "contra"))
    for role, page, key in roles:
        meta = {"workflow": 1, "role": role, "language": "pt-BR"}
        if page is not None:
            meta["page"] = page
        if role == "01_CAPA":
            meta["flat_cover_key"] = "capa-plana"
            store["capa-plana"] = b"IMG-capa"
        kind = AssetKind.COVER.value if role == "01_CAPA" else AssetKind.PAGE_IMAGE.value
        db.add(Asset(project_id=p.id, kind=kind, storage_key=key, meta=meta))
        store[key] = f"IMG-{key}".encode()
    # Página de outro idioma não entra no vídeo.
    db.add(
        Asset(
            project_id=p.id,
            kind=AssetKind.PAGE_IMAGE.value,
            storage_key="p01-es",
            meta={"workflow": 1, "role": "com_texto", "language": "es", "page": 1},
        )
    )
    db.commit()


class FakeStoryKling:
    """Kling falsa: cada tarefa termina na consulta seguinte; uma imagem pode falhar."""

    def __init__(self, fail_once=None):
        self.created: list[bytes] = []
        self.by_task: dict[str, bytes] = {}
        self.fail_once = set(fail_once or [])

    async def create_video(self, *, image, prompt, duration_s):
        assert duration_s == 5 and "texto" in prompt
        self.created.append(image)
        task_id = f"t{len(self.created)}"
        self.by_task[task_id] = image
        return VideoJob(provider_task_id=task_id, status="PENDING")

    async def poll_video(self, *, provider_task_id):
        image = self.by_task[provider_task_id]
        if image in self.fail_once:
            self.fail_once.discard(image)
            return VideoJob(provider_task_id=provider_task_id, status="FAILED")
        return VideoJob(
            provider_task_id=provider_task_id,
            status="DONE",
            video_url=f"https://kling/{image.decode()}",
            cost_usd=0.5,
        )


async def test_story_video_animates_every_page_in_order_without_holding_the_queue(
    db, mem_storage, monkeypatch
):
    from app.workers.deferral import JobDeferred
    from app.workers.handlers import video as video_mod

    kling = FakeStoryKling(fail_once=[b"IMG-p05"])
    monkeypatch.setattr(handlers, "_use_video_offline", lambda: False)
    monkeypatch.setattr(handlers, "get_video_provider", lambda *a, **k: kling)

    async def fake_download(url):
        return b"CLIP-" + url.rsplit("/", 1)[1].encode()

    joined: list[list[bytes]] = []
    monkeypatch.setattr(video_mod, "_download", fake_download)
    monkeypatch.setattr(
        video_mod, "concat_clips", lambda clips, **_: joined.append(clips) or b"MOVIE"
    )
    monkeypatch.setattr(handlers.settings, "story_video_concurrency", 3)
    _, p = _seed(db)
    _story_book(db, mem_storage, p)
    j = _job(db, p, "VIDEO", payload={"source": "story", "duration_s": 5})

    rounds = 0
    while True:
        rounds += 1
        assert rounds < 40
        try:
            await video_mod.handle_video(db, j)
            break
        except JobDeferred:
            # Nunca mais de 3 clipes esperando a Kling ao mesmo tempo.
            assert len(j.result["story"]["tasks"]) <= 3

    order = [b"IMG-capa"] + [f"IMG-p{n:02d}".encode() for n in range(1, 17)] + [b"IMG-contra"]
    assert joined == [[b"CLIP-" + img for img in order]]
    # A página que falhou foi pedida de novo; as outras só uma vez.
    assert len(kling.created) == 19 and kling.created.count(b"IMG-p05") == 2
    assert j.cost_usd == 9.0
    db.refresh(p)
    assert mem_storage[p.video_url] == b"MOVIE"
    assert p.status == ProjectStatus.VIDEO_READY.value

    # Nova tentativa reaproveita os clipes: nenhuma tarefa nova na Kling.
    j2 = _job(db, p, "VIDEO", payload={"source": "story"})
    await video_mod.handle_video(db, j2)
    assert len(kling.created) == 19


async def test_runner_puts_a_deferred_job_back_in_the_queue(db, mem_storage, monkeypatch):
    from app.workers.deferral import JobDeferred

    async def waiting(_db, _job):
        raise JobDeferred(45)

    monkeypatch.setitem(handlers.HANDLERS, "VIDEO", waiting)
    _, p = _seed(db)
    j = _job(db, p, "VIDEO", payload={"source": "story"})
    await runner.process_job(db, j)
    db.refresh(j)
    assert j.status == JobStatus.PENDING.value
    assert j.attempts == 0
    assert j.result["internal_resolution"]["state"] == "waiting_provider"
    assert runner.claim_next(db) is None


async def test_story_video_needs_every_page(db, mem_storage, monkeypatch):
    from app.workers.handlers import video as video_mod

    monkeypatch.setattr(handlers, "_use_video_offline", lambda: False)
    _, p = _seed(db)
    _story_book(db, mem_storage, p, back=False)
    assert len(video_mod._story_frames(db, p)) == 17
    page = db.scalar(select(Asset).where(Asset.storage_key == "p09"))
    db.delete(page)
    db.commit()
    with pytest.raises(ProviderError, match="Página 9"):
        video_mod._story_frames(db, p)


async def test_story_video_fails_without_kling(db, mem_storage, monkeypatch):
    from app.workers.handlers import video as video_mod

    monkeypatch.setattr(handlers, "_use_video_offline", lambda: True)
    _, p = _seed(db)
    _story_book(db, mem_storage, p)
    j = _job(db, p, "VIDEO", payload={"source": "story"})
    with pytest.raises(ProviderError, match="Kling"):
        await video_mod.handle_video(db, j)


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="sem ffmpeg")
def test_concat_clips_joins_in_sequence(tmp_path):
    import subprocess

    from app.workers.handlers.video import concat_clips

    clips = []
    for i, color in enumerate(("red", "blue")):
        out = tmp_path / f"{i}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=320x240:d=1:r=24",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ],
            check=True,
        )
        clips.append(out.read_bytes())
    movie = tmp_path / "m.mp4"
    movie.write_bytes(concat_clips(clips, size=200))
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "default=nw=1",
            str(movie),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "width=200" in probe and "height=200" in probe
    duration = float(probe.split("duration=")[1].split()[0])
    assert 1.8 < duration < 2.3
