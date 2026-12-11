"""Database tables, Alembic reads this to generate migrations."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
    }
)

statements = Table(
    "statements",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("account", String(64), nullable=False),  # the user's own label, e.g. "jio-savings"
    Column("file_sha256", String(64), nullable=False, unique=True),  # same file never twice
    Column("period_start", Date),
    Column("period_end", Date),
    Column("status", String(16), nullable=False),
    Column("opening_balance_paise", BigInteger),
    Column("closing_balance_paise", BigInteger),
    Column("imported_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("status IN ('verified', 'partial')", name="status"),
)

transactions = Table(
    "transactions",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("statement_id", ForeignKey("statements.id", ondelete="CASCADE"), nullable=False),
    Column("account", String(64), nullable=False),
    Column("txn_date", Date, nullable=False, index=True),
    Column("value_date", Date),
    Column("narration", Text, nullable=False),
    Column("direction", String(6), nullable=False),
    Column("amount_paise", BigInteger, nullable=False),
    Column("balance_paise", BigInteger),
    Column("occurrence", Integer, nullable=False),
    Column("category", String(32)),
    Column("category_source", String(8)),
    CheckConstraint("amount_paise > 0", name="amount_positive"),
    CheckConstraint("direction IN ('debit', 'credit')", name="direction"),
    CheckConstraint("category_source IN ('llm', 'user')", name="category_source"),
    CheckConstraint("(category IS NULL) = (category_source IS NULL)", name="category_has_source"),
    UniqueConstraint(
        "account",
        "txn_date",
        "direction",
        "amount_paise",
        "narration",
        "occurrence",
        name="uq_transactions_identity",
    ),
)

settings = Table(
    "settings",
    metadata,
    Column("id", Integer, primary_key=True),  # always 1: one person per install
    Column("data", JSONB, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("id = 1", name="single_row"),
)

budgets = Table(
    "budgets",
    metadata,
    Column("category", String(32), primary_key=True),
    Column("monthly_limit_paise", BigInteger, nullable=False),
    CheckConstraint("monthly_limit_paise > 0", name="limit_positive"),
)
