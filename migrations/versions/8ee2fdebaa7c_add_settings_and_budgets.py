"""add settings and budgets

Revision ID: 8ee2fdebaa7c
Revises: 5c2e8a1f4d7b
Create Date: 2026-12-11 08:36:52

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "8ee2fdebaa7c"
down_revision: str | Sequence[str] | None = "5c2e8a1f4d7b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """One settings row, and one monthly budget per category."""
    op.create_table(
        "budgets",
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("monthly_limit_paise", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("monthly_limit_paise > 0", name=op.f("ck_budgets_limit_positive")),
        sa.PrimaryKeyConstraint("category", name=op.f("pk_budgets")),
    )
    op.create_table(
        "settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_settings_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_settings")),
    )


def downgrade() -> None:
    """Remove both tables."""
    op.drop_table("settings")
    op.drop_table("budgets")
