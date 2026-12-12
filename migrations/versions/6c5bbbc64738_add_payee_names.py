"""add payee names

Revision ID: 6c5bbbc64738
Revises: 8ee2fdebaa7c
Create Date: 2026-12-12 08:51:16

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c5bbbc64738"
down_revision: str | Sequence[str] | None = "8ee2fdebaa7c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """One short shop name per payee, from the model or the user."""
    op.create_table(
        "payee_names",
        sa.Column("payee_key", sa.Text(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("source IN ('llm', 'user')", name=op.f("ck_payee_names_source")),
        sa.PrimaryKeyConstraint("payee_key", name=op.f("pk_payee_names")),
    )


def downgrade() -> None:
    op.drop_table("payee_names")
