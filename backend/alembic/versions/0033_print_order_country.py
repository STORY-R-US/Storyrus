"""País do pedido impresso (BR ou CL). Pedidos existentes ficam no Brasil."""

import sqlalchemy as sa

from alembic import op

revision = "0033_print_order_country"
down_revision = "0032_clerk_account_map"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "print_orders",
        sa.Column("country", sa.String(2), nullable=False, server_default="BR"),
    )


def downgrade() -> None:
    op.drop_column("print_orders", "country")
