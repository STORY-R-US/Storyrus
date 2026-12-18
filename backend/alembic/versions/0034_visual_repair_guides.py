"""Global, anonymous remedies from successfully reviewed visual repairs."""

import sqlalchemy as sa

from alembic import op

revision = "0034_visual_repair_guides"
down_revision = "0033_print_order_country"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visual_repair_guides",
        sa.Column("code", sa.String(24), primary_key=True),
        sa.CheckConstraint(
            "code IN ('identity','lettering','anatomy','layout','scene','wardrobe','binding','cast')",
            name="ck_visual_repair_guide_code",
        ),
    )
    # The previous release saved only these five codes after a successful repair.
    # Extract them inside the DB. Never copy a profile, issue text or identifier.
    if op.get_context().dialect.name == "postgresql":
        source = """
            SELECT DISTINCT lesson.code
            FROM projects AS p
            CROSS JOIN LATERAL json_array_elements_text(
                CASE WHEN json_typeof(CAST(p.book_profile AS JSON)->'visual_repair_guides') = 'array'
                     THEN CAST(p.book_profile AS JSON)->'visual_repair_guides' ELSE CAST('[]' AS JSON) END
            ) AS lesson(code)
            WHERE COALESCE(p.book_profile->>'test_mode', 'false') = 'false'
        """
    else:
        source = """
            SELECT DISTINCT lesson.value AS code
            FROM projects AS p, json_each(p.book_profile, '$.visual_repair_guides') AS lesson
            WHERE json_type(p.book_profile, '$.visual_repair_guides') = 'array'
              AND COALESCE(json_extract(p.book_profile, '$.test_mode'), 0) = 0
        """
    op.execute(
        f"INSERT INTO visual_repair_guides (code) SELECT code FROM ({source}) AS previous "
        "WHERE code IN ('identity','lettering','anatomy','layout','scene')"
    )


def downgrade() -> None:
    op.drop_table("visual_repair_guides")
