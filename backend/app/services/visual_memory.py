"""Share only predefined visual remedies across books, never customer material."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import VisualRepairGuide
from app.services.illustrative_style import REPAIR_GUIDES


def snapshot(db, job):
    """Lock preventive guidance per job so a paid request stays identical on retry."""
    result = job.result or {}
    if "visual_guide_snapshot" in result:
        return frozenset(REPAIR_GUIDES).intersection(result["visual_guide_snapshot"])
    # Preserve in-flight requests created before shared prevention was introduced.
    codes = (
        [] if result.get("editorial_tasks") else db.scalars(select(VisualRepairGuide.code)).all()
    )
    active = frozenset(REPAIR_GUIDES).intersection(codes)
    job.result = {**result, "visual_guide_snapshot": sorted(active)}
    return active


def remember(db, codes):
    """Commit with the approved local repair. Concurrent successes are idempotent."""
    known = sorted(set(REPAIR_GUIDES).intersection(codes))
    if not known:
        return
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    db.execute(
        insert(VisualRepairGuide)
        .values([{"code": key} for key in known])
        .on_conflict_do_nothing(index_elements=[VisualRepairGuide.code])
    )
