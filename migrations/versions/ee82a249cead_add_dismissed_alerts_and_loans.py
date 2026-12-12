"""add dismissed alerts and loans

Revision ID: ee82a249cead
Revises: 6c5bbbc64738
Create Date: 2026-12-12 09:04:54

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ee82a249cead"
down_revision: str | Sequence[str] | None = "6c5bbbc64738"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Dismissed odd-charge alerts, and the loans the owner has confirmed."""
    op.create_table(
        "dismissed_alerts",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column(
            "dismissed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_dismissed_alerts")),
    )
    op.create_table(
        "loans",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("payee_key", sa.Text(), nullable=False),
        sa.Column("lender", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("purpose", sa.String(length=64), nullable=True),
        sa.Column("rate_bps", sa.Integer(), nullable=False),
        sa.Column("outstanding_paise", sa.BigInteger(), nullable=False),
        sa.Column("remaining_months", sa.Integer(), nullable=False),
        sa.Column("emi_paise", sa.BigInteger(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('home', 'car', 'personal', 'education', 'gold', 'other')",
            name=op.f("ck_loans_kind"),
        ),
        sa.CheckConstraint("emi_paise > 0", name=op.f("ck_loans_emi_positive")),
        sa.CheckConstraint("outstanding_paise > 0", name=op.f("ck_loans_outstanding_positive")),
        sa.CheckConstraint("rate_bps BETWEEN 0 AND 5000", name=op.f("ck_loans_rate_range")),
        sa.CheckConstraint(
            "remaining_months BETWEEN 1 AND 600", name=op.f("ck_loans_months_range")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loans")),
        sa.UniqueConstraint("payee_key", name=op.f("uq_loans_payee_key")),
    )


def downgrade() -> None:
    op.drop_table("loans")
    op.drop_table("dismissed_alerts")
