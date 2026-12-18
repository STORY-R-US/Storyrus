from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import storage
from app.ai_clients.base import ProviderError
from app.services import book_design
from app.workers.deferral import JobDeferred
from app.workers.handlers import editorial_book as module
from app.workers.handlers.editorial_book import Pipeline, VisualReviewError


def pipeline(monkeypatch, *, photos=1):
    pipe = object.__new__(Pipeline)
    pipe.demo = False
    pipe.shared_guides = frozenset()
    pipe.designed = True
    pipe.design = None
    pipe.photos = [f"original-photo-{i}".encode() for i in range(photos)]
    pipe.language = "pt"
    pipe.reference_theme = "football"
    pipe.profile = {
        "editorial": {"version": 1},
        "locales": {"pt": {"title": "João, Goleiro do Palmeiras"}},
    }
    pipe.base = {
        "cast_contract": {"protagonist": "original"},
        "reference_manifest": [],
        "continuity": {"costume": "blue shirt"},
    }
    pipe.cover_continuity = b"approved-cover"
    pipe.project = SimpleNamespace(
        id="project", book_profile=pipe.profile, style="cartoon", book_size="M", theme="football"
    )
    pipe.job = SimpleNamespace(id="job", result={})
    pipe.policy = {"production": {"retryPolicy": {"proposedDefaultMaxRetriesAfterFirstAttempt": 2}}}
    assets, saved = [], {}
    pipe.db = SimpleNamespace(
        add=assets.append,
        commit=lambda: None,
        scalars=lambda _: SimpleNamespace(all=lambda: assets),
        get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="sqlite")),
        execute=lambda _: None,
    )
    pipe.cached = lambda key: next(
        (a for a in assets if getattr(a, "storage_key", None) == key), None
    )
    pipe.guard = lambda **_: None
    pipe.account = lambda *_: None
    pipe.record = lambda *_args, **_kwargs: None
    pipe.revision_for = lambda _: {}
    pipe.review = AsyncMock(return_value={"status": "valid"})
    provider = SimpleNamespace(
        generate_scene=AsyncMock(return_value=SimpleNamespace(image_bytes=b"complete-scene"))
    )
    pipe.master = SimpleNamespace(_pkg=lambda: SimpleNamespace(get_image_provider=lambda: provider))
    monkeypatch.setattr(module, "require_photo_authorization", lambda *_: None)
    monkeypatch.setattr(module.visual_reference, "load", lambda *_: b"catalog-presentation")
    monkeypatch.setattr(storage, "put_bytes", lambda key, data, _: saved.__setitem__(key, data))
    monkeypatch.setattr(storage, "get_bytes", saved.__getitem__)
    return pipe, provider, assets


@pytest.mark.asyncio
@pytest.mark.parametrize("photos", [1, 2, 3])
@pytest.mark.parametrize(
    "language,title",
    [("pt", "João, Goleiro do Palmeiras"), ("en", "João, My Hero!"), ("es", "¡João, Mi Héroe!")],
)
async def test_integrated_scene_uses_original_faces_finished_cover_and_literal_title(
    monkeypatch, photos, language, title
):
    pipe, provider, _ = pipeline(monkeypatch, photos=photos)
    pipe.language = language
    pipe.profile["locales"][language] = {"title": title}
    data, meta = await pipe.integrated_reading(b"finished-cover")
    args = provider.generate_scene.call_args.kwargs
    # generate_scene only prepends a secondary image when it differs from photo.
    assert args["character_ref"] == args["photo"] == pipe.photos[0]
    assert args["extra_refs"] == pipe.photos[1:] + [b"finished-cover", b"catalog-presentation"]
    assert f"Reference {photos + 1}" in args["prompt"]
    assert f"Reference {photos + 2}" in args["prompt"]
    assert title in args["prompt"]
    assert "#ff00ff" not in args["prompt"]
    assert "ONE FRONT BOARD" in args["prompt"]
    assert "separate rear board" in args["prompt"]
    assert "eye spacing" in args["prompt"]
    assert "wraps across two boards" in pipe.review.call_args.args[1]
    assert "are EXPECTED" in pipe.review.call_args.args[1]
    assert "actually continue beyond the spine" in pipe.review.call_args.args[1]
    assert args["style"] == "fotografia editorial natural"
    assert data == b"complete-scene"
    assert meta["presentation"] == "integrated_reading"
    assert pipe.review.call_args.kwargs["mandatory"] is True
    assert pipe.review.call_args.kwargs["cover"] == b"finished-cover"


@pytest.mark.asyncio
async def test_rejected_text_reuses_paid_scene_on_another_job(monkeypatch):
    pipe, provider, assets = pipeline(monkeypatch)
    pipe.profile["automatic_image_repair_disabled"] = True
    pipe.review.side_effect = VisualReviewError("changed title", scope="full_image")
    with pytest.raises(VisualReviewError, match="changed title"):
        await pipe.integrated_reading(b"finished-cover")
    assert "advisory_deliveries" not in pipe.job.result
    saved = [a for a in assets if getattr(a, "storage_key", None)]
    assert len(saved) == 1  # persisted before review, never published as approved
    pipe.job = SimpleNamespace(id="new-job", result={})
    pipe.review.side_effect = None
    data, _ = await pipe.integrated_reading(b"finished-cover")
    assert data == b"complete-scene"
    assert provider.generate_scene.await_count == 1


@pytest.mark.asyncio
async def test_unknown_result_cannot_switch_to_legacy_or_repurchase(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    provider.generate_scene.side_effect = ProviderError(
        "timeout", outcome_unknown=True, retry_safe=False
    )
    for _ in range(2):
        with pytest.raises(ProviderError):
            await pipe.integrated_reading(b"finished-cover")
    assert provider.generate_scene.await_count == 1
    assert pipe.integrated_reading_available() is True


@pytest.mark.parametrize("legacy", ["asset", "job", "unknown"])
def test_saved_or_uncertain_legacy_work_is_not_migrated(monkeypatch, legacy):
    pipe, _, _ = pipeline(monkeypatch)
    entries = {
        "asset": SimpleNamespace(meta={"stage": "reading:template"}),
        "job": SimpleNamespace(
            meta={}, result={"editorial_tasks": {"reading:template": {"state": "running"}}}
        ),
        "unknown": SimpleNamespace(meta={}, result={}),
    }
    pipe.db.scalars = lambda _: SimpleNamespace(all=lambda: [entries[legacy]])
    if legacy == "unknown":
        pipe.profile["generation_outcomes_unknown"] = {"key": {"stage": "reading:template"}}
    assert pipe.integrated_reading_available() is False


@pytest.mark.asyncio
async def test_integrated_failure_never_silently_returns_book_only(monkeypatch):
    pipe, _, _ = pipeline(monkeypatch)
    pipe.integrated_reading_available = lambda: True
    pipe.integrated_reading = AsyncMock(side_effect=ProviderError("review failed"))
    pipe.book_only_fallback = AsyncMock()
    with pytest.raises(ProviderError):
        await pipe.mockup("reading", [b"cover"], cover=b"cover")
    pipe.book_only_fallback.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("model", ["family", "adventure", "cartoon"])
async def test_catalog_reading_has_no_contradictory_marker_instructions(monkeypatch, model):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.design = book_design.snapshot(model)
    monkeypatch.setattr(book_design, "reference", lambda *_: b"selected-model")
    await pipe.integrated_reading(b"approved-cover")
    args = provider.generate_scene.call_args.kwargs
    assert "COMPLETE CATALOG BOOK DESIGN" in args["prompt"]
    assert "carries the temporary marker" not in args["prompt"]
    assert "Render the entire approved cover on ONE FRONT BOARD only" in args["prompt"]
    assert args["extra_refs"][-1] == b"selected-model"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role", ["cover", "page", "reading_page", "illustration_page", "open_book"]
)
async def test_every_editorial_role_is_integrated_and_resumes_without_repurchase(monkeypatch, role):
    pipe, provider, _ = pipeline(monkeypatch)
    monkeypatch.setattr(module.render, "square", lambda _: None)
    literal = (
        {"left": "João vê o céu.", "right": "É hora de voar!"}
        if role == "open_book"
        else ""
        if role == "illustration_page"
        else "João vê o céu."
    )
    first, meta = await pipe.integrated_editorial_scene(
        "cover" if role == "cover" else "preview:page", "watch the sky", role=role, text=literal
    )
    assert meta["integrated_text"] is True
    assert meta["layout"]["text"] == literal
    assert ("art_bytes" in meta) is (role != "open_book")
    args = provider.generate_scene.call_args.kwargs
    assert "INTEGRATED ART AND LETTERING" in args["prompt"]
    assert args["landscape"] is (role == "open_book")
    assert pipe.review.call_args.kwargs["mandatory"] is True
    pipe.job = SimpleNamespace(id="resumed", result={})
    second, _ = await pipe.integrated_editorial_scene(
        "cover" if role == "cover" else "preview:page", "watch the sky", role=role, text=literal
    )
    assert first == second
    assert provider.generate_scene.await_count == 1
    assert pipe.review.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("style", ["realistic", "cartoon"])
@pytest.mark.parametrize("role", ["cover", "open_book", "holding"])
async def test_approved_direction_reaches_actual_generation_and_reuses_saved_result(
    monkeypatch, style, role
):
    from app.services import illustrative_style

    pipe, provider, _ = pipeline(monkeypatch)
    pipe.profile["illustrative_style"] = illustrative_style.VERSION
    pipe.project.style = style
    monkeypatch.setattr(module.render, "square", lambda _: None)
    if role == "holding":
        await pipe.integrated_reading(b"finished-cover")
    else:
        text = (
            {"left": "Vamos brincar.", "right": "Vamos cuidar."}
            if role == "open_book"
            else "JOÃO\nContar"
        )
        await pipe.integrated_editorial_scene("new:" + role, "learn together", role=role, text=text)
    args = provider.generate_scene.call_args.kwargs
    assert "APPROVED ILLUSTRATIVE DIRECTION" in args["prompt"]
    assert "NO LOGO" in args["prompt"]
    assert "same scene" in args["prompt"]
    if role == "holding":
        assert args["style"] == "fotografia editorial natural"
        assert "not to the real room" in args["prompt"]
    else:
        assert "3–6 meaningful theme objects" in args["prompt"]
        assert "interacting with a meaningful element" in args["prompt"]
        review = pipe.review.call_args.args[1]
        assert "VISUAL STORY CHECK" in review
        assert "learn together" in review
        assert ("volumetric 3D Cartoon" if style == "cartoon" else "photographic faces") in review
        assert "NO LOGO" in args["style"]
        assert ("CARTOON:" if style == "cartoon" else "REALISTA:") in args["style"]


@pytest.mark.parametrize("existing", ["none", "asset", "interrupted", "unknown"])
def test_workflow_freezes_before_first_purchase_and_preserves_old_projects(monkeypatch, existing):
    pipe, _, _ = pipeline(monkeypatch)
    pipe.db.scalar = lambda _: "saved" if existing == "asset" else None
    pipe.db.scalars = lambda _: SimpleNamespace(
        all=lambda: (
            [SimpleNamespace(result={"editorial_tasks": {"cover:art": {"state": "running"}}})]
            if existing == "interrupted"
            else []
        )
    )
    if existing == "unknown":
        pipe.profile["generation_outcomes_unknown"] = {"key": {"stage": "cover:art"}}
    assert pipe.integrated_editorial_available() is (existing == "none")
    if existing == "none":
        assert pipe.project.book_profile["scene_workflow"] == "integrated-v1"
        pipe.db.scalar = lambda _: "now-saved"
        assert pipe.integrated_editorial_available() is True


def test_reading_raw_and_final_share_the_requested_revision():
    pipe = object.__new__(Pipeline)
    pipe.project = SimpleNamespace(
        book_profile={
            "editorial_revisions": {"03_LEITURA": {"id": "edit", "adjustment": "natural pose"}}
        }
    )
    assert pipe.revision_for("reading:integrated") == pipe.revision_for("reading")
    assert pipe.revision_for("reading:template") == {}  # preserve legacy cache keys


def test_lettering_contract_preserves_catalog_override(monkeypatch):
    pipe, _, _ = pipeline(monkeypatch)
    assert "heavy rounded sans-serif" in pipe.integrated_lettering_contract()
    pipe.design = {"typography": {"titleFont": "catalog-specific-font"}}
    contract = pipe.integrated_lettering_contract()
    assert "catalog-specific-font" in contract
    assert "takes precedence" in contract


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["cover", "preview", "page:1", "reading"])
async def test_one_corrective_edit_preserves_references_and_reuses_saved_result(monkeypatch, role):
    pipe, provider, _ = pipeline(monkeypatch, photos=2)
    source = {"storage_key": "original-art"}
    failure = VisualReviewError("text overlaps hair", scope="full_image")
    for job in ["first", "resumed"]:
        pipe.job = SimpleNamespace(id=job, result={})
        pipe.review.side_effect = [failure, {"status": "valid"}]
        data, meta, qa = await pipe.review_integrated_with_repair(
            b"saved-art", source, role, "literal title", cover=b"approved-cover", mandatory=True
        )
        assert data == b"complete-scene"
        assert qa["status"] == "valid"
    assert provider.generate_scene.await_count == 1
    args = provider.generate_scene.call_args.kwargs
    assert args["extra_refs"] == pipe.photos[1:] + [b"saved-art", b"approved-cover"]
    assert "literal title" in args["prompt"]
    assert "text overlaps hair" in args["prompt"]


@pytest.mark.asyncio
async def test_rejected_correction_never_buys_a_second_edit(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.profile["automatic_image_repair_limit"] = 1
    pipe.review.side_effect = VisualReviewError("real defect", scope="full_image")
    for job in ["first", "resume"]:
        pipe.job = SimpleNamespace(id=job, result={})
        with pytest.raises(VisualReviewError):
            await pipe.review_integrated_with_repair(
                b"saved-art", {"storage_key": "original"}, "cover", "title", mandatory=True
            )
        assert "advisory_deliveries" not in pipe.job.result
    assert provider.generate_scene.await_count == 1


@pytest.mark.asyncio
async def test_unknown_corrective_edit_is_not_reissued(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.review.side_effect = VisualReviewError("real defect", scope="full_image")
    provider.generate_scene.side_effect = ProviderError(
        "timeout", outcome_unknown=True, retry_safe=False
    )
    for _ in range(2):
        with pytest.raises(ProviderError):
            await pipe.review_integrated_with_repair(
                b"saved-art", {"storage_key": "original"}, "cover", "title", mandatory=True
            )
        assert "advisory_deliveries" not in pipe.job.result
    assert provider.generate_scene.await_count == 1


@pytest.mark.asyncio
async def test_third_correction_continues_from_saved_images_and_stops_at_authorized_limit(
    monkeypatch,
):
    pipe, provider, _ = pipeline(monkeypatch)
    failure = VisualReviewError("visible defect", scope="full_image")
    provider.generate_scene.side_effect = [
        SimpleNamespace(image_bytes=data) for data in [b"repair1", b"repair2", b"repair3"]
    ]
    for job in ["first", "restart"]:
        pipe.job = SimpleNamespace(id=job, result={})
        pipe.review.side_effect = [failure, failure, failure, {"status": "valid"}]
        data, _, _ = await pipe.review_integrated_with_repair(
            b"original", {"storage_key": "saved"}, "cover", "title", mandatory=True
        )
        assert data == b"repair3"
    assert provider.generate_scene.await_count == 3
    assert [call.kwargs["extra_refs"][-1] for call in provider.generate_scene.call_args_list] == [
        b"original",
        b"repair1",
        b"repair2",
    ]
    pipe.profile["automatic_image_repair_limit"] = 3
    pipe.job = SimpleNamespace(id="still-rejected", result={})
    pipe.review.side_effect = failure
    with pytest.raises(VisualReviewError):
        await pipe.review_integrated_with_repair(
            b"original", {"storage_key": "saved"}, "cover", "title", mandatory=True
        )
    assert "advisory_deliveries" not in pipe.job.result
    assert provider.generate_scene.await_count == 3


@pytest.mark.asyncio
async def test_transient_review_failure_keeps_normal_retry(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.review.side_effect = ProviderError("OpenAI 503: busy", transient=True)
    with pytest.raises(ProviderError):
        await pipe.review_integrated_with_repair(
            b"saved-art", {"storage_key": "original"}, "cover", "title", mandatory=True
        )
    provider.generate_scene.assert_not_called()


@pytest.mark.asyncio
async def test_saved_only_recovery_never_buys_missing_original(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.job.result = {"saved_preview_recovery": {"only_saved_base_images": True}}
    with pytest.raises(ProviderError, match="BOOK_ART_UNAVAILABLE"):
        await pipe.integrated_reading(b"cover")
    provider.generate_scene.assert_not_called()


@pytest.mark.asyncio
async def test_saved_repairs_continue_without_replaying_previous_images_and_keep_safe_guidance(
    monkeypatch,
):
    pipe, provider, _ = pipeline(monkeypatch)
    failure = VisualReviewError("title lettering private name", scope="full_image")
    provider.generate_scene.side_effect = [
        SimpleNamespace(image_bytes=str(i).encode()) for i in range(1, 6)
    ]
    pipe.review.side_effect = [failure] * 5 + [{"status": "valid"}]
    for number, delay in [(3, 60), (4, 120)]:
        with pytest.raises(JobDeferred) as pending:
            await pipe.review_integrated_with_repair(
                b"original", {"storage_key": "saved"}, "cover", "title", mandatory=True
            )
        assert pending.value.seconds == delay
        assert provider.generate_scene.await_count == number
        assert pipe.job.result["editorial_repair_cursor"]["number"] == number
        assert not pipe.project.book_profile.get("visual_repair_guides")
    data, source, qa = await pipe.review_integrated_with_repair(
        b"original", {"storage_key": "saved"}, "cover", "title", mandatory=True
    )
    assert data == b"5" and source["repair_number"] == 5 and qa["status"] == "valid"
    assert [call.kwargs["extra_refs"][-1] for call in provider.generate_scene.call_args_list] == [
        b"original",
        b"1",
        b"2",
        b"3",
        b"4",
    ]
    assert "editorial_repair_cursor" not in pipe.job.result
    assert pipe.project.book_profile["visual_repair_guides"] == ["lettering"]
    pipe.review.side_effect = None
    provider.generate_scene.side_effect = None
    await pipe.integrated_reading(b"approved")
    following = provider.generate_scene.call_args.kwargs["prompt"]
    assert "Check every accent" in following and "private name" not in following


@pytest.mark.asyncio
async def test_repair_resume_respects_spending_guard_and_rejects_tampered_image(monkeypatch):
    pipe, provider, _ = pipeline(monkeypatch)
    pipe.review.side_effect = VisualReviewError("missing words", scope="full_image")

    async def run():
        return await pipe.review_integrated_with_repair(
            b"original", {"storage_key": "saved"}, "cover", "title", mandatory=True
        )

    with pytest.raises(JobDeferred):
        await run()
    assert provider.generate_scene.await_count == 3

    def blocked(**kwargs):
        raise module.spend_guard.SpendCeilingError("limit")

    pipe.guard = blocked
    with pytest.raises(module.spend_guard.SpendCeilingError):
        await run()
    monkeypatch.setattr(storage, "get_bytes", lambda key: b"modified")
    with pytest.raises(ProviderError, match="BOOK_ART_INVALID"):
        await run()
    assert provider.generate_scene.await_count == 3
