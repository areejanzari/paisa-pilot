"""Database tables, Alembic reads this to generate migrations."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from paisa_pilot.cardbills.errors import REASONS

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

payee_names = Table(
    "payee_names",
    metadata,
    Column("payee_key", Text, primary_key=True),  # categoriser.payee_key
    Column("name", String(40), nullable=False),
    Column("source", String(8), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("source IN ('llm', 'user')", name="source"),
)

dismissed_alerts = Table(
    "dismissed_alerts",
    metadata,
    Column("key", String(80), primary_key=True),  # OddCharge.key, e.g. 'duplicate:123'
    Column("dismissed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

LOAN_KINDS = ("home", "car", "personal", "education", "gold", "other")

loans = Table(
    "loans",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("payee_key", Text, nullable=False, unique=True),  # the EMI's payee
    Column("lender", String(64), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("purpose", String(64)),
    Column("rate_bps", Integer, nullable=False),  # 10.5% a year = 1050
    Column("outstanding_paise", BigInteger, nullable=False),
    Column("remaining_months", Integer, nullable=False),
    Column("emi_paise", BigInteger, nullable=False),
    Column("as_of", Date, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(f"kind IN {LOAN_KINDS}", name="kind"),
    CheckConstraint("rate_bps BETWEEN 0 AND 5000", name="rate_range"),
    CheckConstraint("outstanding_paise > 0", name="outstanding_positive"),
    CheckConstraint("remaining_months BETWEEN 1 AND 600", name="months_range"),
    CheckConstraint("emi_paise > 0", name="emi_positive"),
)

IOU_KINDS = ("lent", "split")

ious = Table(
    "ious",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column(
        "txn_id",
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    Column("kind", String(8), nullable=False),
    Column("owed_paise", BigInteger, nullable=False),
    Column("person", String(40), nullable=False),  # typed by the owner, never sent to a model
    Column("note", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(f"kind IN {IOU_KINDS}", name="kind"),
    CheckConstraint("owed_paise > 0", name="owed_positive"),
)

iou_repayments = Table(
    "iou_repayments",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("iou_id", ForeignKey("ious.id", ondelete="CASCADE"), nullable=False),
    Column("txn_id", ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
    Column("amount_paise", BigInteger, nullable=False),
    CheckConstraint("amount_paise > 0", name="amount_positive"),
    UniqueConstraint("iou_id", "txn_id", name="uq_iou_repayments_iou_txn"),
)

cards = Table(
    "cards",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("label", String(40), nullable=False, unique=True),
    # A key of cardbills.reader.ISSUERS; no check here, so a new bank needs no migration.
    Column("issuer", String(16), nullable=False),
    Column("last4", String(4), nullable=False),  # only ever the last four digits
    Column("senders", ARRAY(Text), nullable=False),  # approved addresses, lower-case
    Column("payee_match", String(30), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("last4 ~ '^[0-9]{4}$'", name="last4_digits"),
    UniqueConstraint("issuer", "last4", name="uq_cards_issuer_last4"),
)

card_bills = Table(
    "card_bills",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("card_id", ForeignKey("cards.id", ondelete="CASCADE"), nullable=False),
    Column("statement_date", Date, nullable=False),
    Column("due_date", Date, nullable=False),
    Column("total_due_paise", BigInteger, nullable=False),
    Column("minimum_due_paise", BigInteger),
    Column("received_on", Date, nullable=False),
    Column("source_hash", String(64), nullable=False),  # SHA-256 of the email's message id
    Column("parsed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("total_due_paise >= 0", name="total_not_negative"),
    CheckConstraint(
        "minimum_due_paise IS NULL OR minimum_due_paise BETWEEN 0 AND total_due_paise",
        name="minimum_range",
    ),
    UniqueConstraint("card_id", "due_date", name="uq_card_bills_card_due"),
)

unread_emails = Table(
    "unread_emails",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("sender", String(254), nullable=False),
    Column("received_on", Date, nullable=False),
    Column("reason", String(32), nullable=False),  # from a fixed list, never the email's words
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(f"reason IN {REASONS}", name="reason"),
)

seen_emails = Table(
    "seen_emails",
    metadata,
    Column("source_hash", String(64), primary_key=True),  # SHA-256 of the message id
    Column("seen_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

oauth_tokens = Table(
    "oauth_tokens",
    metadata,
    Column("provider", String(16), primary_key=True),
    Column("token_blob", LargeBinary, nullable=False),  # encrypted with PAISA_TOKEN_KEY
    Column("connected_at", DateTime(timezone=True), nullable=False),
    Column("last_synced_at", DateTime(timezone=True)),
    Column("needs_reconnect", Boolean, nullable=False, server_default=false()),
)

budgets = Table(
    "budgets",
    metadata,
    Column("category", String(32), primary_key=True),
    Column("monthly_limit_paise", BigInteger, nullable=False),
    CheckConstraint("monthly_limit_paise > 0", name="limit_positive"),
)

chat_usage = Table(
    "chat_usage",
    metadata,
    Column("day", Date, primary_key=True),
    Column("questions", Integer, nullable=False, server_default="0"),
    Column("input_tokens", BigInteger, nullable=False, server_default="0"),
    Column("output_tokens", BigInteger, nullable=False, server_default="0"),
    Column("held_tokens", BigInteger, nullable=False, server_default="0"),  # questions running
)

# One row: an anonymous id for this install, used as the user id in traces.
install = Table(
    "install",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("singleton", Boolean, nullable=False, server_default="true"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("singleton", name="one_row"),
    UniqueConstraint("singleton"),
)

# Memory (Module 10). Every row carries a user id (the install id for now), so accounts can
# come later without redoing memory.
conversations = Table(
    "conversations",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), nullable=False),
    Column("last_at", DateTime(timezone=True), nullable=False),
)

conversation_turns = Table(
    "conversation_turns",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column(
        "conversation_id",
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("question", Text, nullable=False),
    Column("answer", Text, nullable=False),
    Column("status", String(20), nullable=False),
    Column("quoted_dates", Text, nullable=False, server_default=""),  # ISO dates, space-separated
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

memory_facts = Table(
    "memory_facts",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("user_id", String(36), nullable=False, index=True),
    Column("subject", String(40), nullable=False),
    Column("text", String(200), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_used_at", DateTime(timezone=True), nullable=False),
    Column("uses", Integer, nullable=False, server_default="0"),
)
