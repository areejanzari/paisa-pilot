"""add category columns to transactions

Revision ID: 5c2e8a1f4d7b
Revises: 863642c47e22
Create Date: 2026-12-10 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c2e8a1f4d7b"
down_revision: str | Sequence[str] | None = "863642c47e22"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add a nullable category and its source to every transaction."""
    op.add_column("transactions", sa.Column("category", sa.String(length=32), nullable=True))
    op.add_column("transactions", sa.Column("category_source", sa.String(length=8), nullable=True))
    # Autogenerate does not detect new check constraints, so they are written by hand.
    op.create_check_constraint(
        op.f("ck_transactions_category_source"),
        "transactions",
        "category_source IN ('llm', 'user')",
    )
    op.create_check_constraint(
        op.f("ck_transactions_category_has_source"),
        "transactions",
        "(category IS NULL) = (category_source IS NULL)",
    )


def downgrade() -> None:
    """Remove the category columns and their checks."""
    op.drop_constraint(op.f("ck_transactions_category_has_source"), "transactions", type_="check")
    op.drop_constraint(op.f("ck_transactions_category_source"), "transactions", type_="check")
    op.drop_column("transactions", "category_source")
    op.drop_column("transactions", "category")
