"""Give every stored transaction a spending category.

Order of decisions for a transaction without a category:
1. An earlier decision for the same payee is reused (a 'user' correction wins over 'llm').
2. Otherwise the model is asked, once per payee, with the narration masked.
Rows with category_source 'user' are never changed.
"""

import argparse
import re
from collections import Counter
from collections.abc import Callable, Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import Connection, select, update

from paisa_pilot.db import get_engine
from paisa_pilot.mcp.masking import mask_text
from paisa_pilot.storage.payees import clean_name, load_names, save_name
from paisa_pilot.storage.schema import transactions


class Category(StrEnum):
    SALARY = "salary"
    INTEREST = "interest"
    REFUND = "refund"
    FOOD = "food"
    GROCERIES = "groceries"
    SHOPPING = "shopping"
    TRAVEL = "travel"
    FUEL = "fuel"
    BILLS = "bills"
    RENT = "rent"
    EMI = "emi"
    INVESTMENT = "investment"
    INSURANCE = "insurance"
    HEALTH = "health"
    EDUCATION = "education"
    ENTERTAINMENT = "entertainment"
    CASH = "cash"
    CHARGES = "charges"
    CARD_PAYMENT = "card_payment"
    SELF_TRANSFER = "self_transfer"
    PERSON_TRANSFER = "person_transfer"
    UNKNOWN = "unknown"


# Money coming in. A debit labelled with one of these is a model mistake.
CREDIT_ONLY = {Category.SALARY, Category.INTEREST, Category.REFUND}


@dataclass(frozen=True)
class Item:
    """What the model is shown for one payee: an id, the direction and the masked narration."""

    id: int
    direction: str
    text: str


@dataclass(frozen=True)
class Answer:
    """The model's decision for one payee: its category and, if it knows one, a short name."""

    category: Category
    name: str | None = None


# Takes items, returns a decision for each id it could decide. Missing ids stay empty.
# A bare Category is a decision without a name.
Classify = Callable[[list[Item]], dict[int, Category | Answer]]


def _split(answer: Category | Answer) -> tuple[Category, str | None]:
    if isinstance(answer, Answer):
        return answer.category, answer.name
    return answer, None


@dataclass
class CategoriseResult:
    from_earlier: int = 0  # reused an earlier decision for the same payee
    from_model: int = 0  # decided by the model in this run
    left_empty: int = 0  # the model gave no answer; tried again on the next run


def payee_key(narration: str, direction: str) -> str:
    """The same payee gives the same key, whatever the date or reference number.

    Digits are dropped (reference numbers, phone numbers, account numbers), then case and
    punctuation. 'UPI/DR/123456/SHOP/...' and 'UPI/DR/987654/SHOP/...' match.
    """
    text = re.sub(r"\d+", "", narration.upper())
    text = re.sub(r"[^A-Z]+", " ", text).strip()
    return f"{direction}:{text}"


def checked(category: Category, direction: str) -> Category:
    """A credit-only category on a debit is not trusted."""
    if direction == "debit" and category in CREDIT_ONLY:
        return Category.UNKNOWN
    return category


MAX_PARALLEL = 4


def _ask_all(
    classify: Classify, to_ask: list[tuple[str, Item]], batch_size: int
) -> list[tuple[list[tuple[str, Item]], dict[int, Category | Answer]]]:
    batches = [to_ask[start : start + batch_size] for start in range(0, len(to_ask), batch_size)]
    items = [[item for _, item in batch] for batch in batches]
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        answers = list(pool.map(classify, items))
    return list(zip(batches, answers, strict=True))


def categorise(
    conn: Connection, classify: Classify, account: str | None = None, batch_size: int = 25
) -> CategoriseResult:
    """Fill the empty categories, on the caller's connection."""
    query = select(
        transactions.c.id,
        transactions.c.narration,
        transactions.c.direction,
        transactions.c.category,
        transactions.c.category_source,
    ).order_by(transactions.c.id)
    if account is not None:
        query = query.where(transactions.c.account == account)
    rows = conn.execute(query).all()

    # Earlier decisions per payee. 'user' rows are applied last so they win.
    decided: dict[str, tuple[str, str]] = {}
    for source in ("llm", "user"):
        for row in rows:
            if row.category_source == source:
                decided[payee_key(row.narration, row.direction)] = (row.category, source)

    # Rows still empty, grouped by payee so each payee is decided once.
    waiting: dict[str, list[int]] = {}
    first_row = {}
    for row in rows:
        if row.category is None:
            key = payee_key(row.narration, row.direction)
            waiting.setdefault(key, []).append(row.id)
            first_row.setdefault(key, row)

    result = CategoriseResult()
    to_ask = []
    for key, ids in waiting.items():
        if key in decided:
            category, source = decided[key]
            _store(conn, ids, category, source)
            result.from_earlier += len(ids)
        else:
            row = first_row[key]
            to_ask.append((key, Item(row.id, row.direction, mask_text(row.narration))))

    for batch, answers in _ask_all(classify, to_ask, batch_size):
        for key, item in batch:
            ids = waiting[key]
            if item.id not in answers:
                result.left_empty += len(ids)
                continue
            category, name = _split(answers[item.id])
            category = checked(category, item.direction)
            _store(conn, ids, category, "llm")
            if category not in UNNAMED:
                _save_name(conn, key, name)
            result.from_model += len(ids)
    return result


# Money sent to people: a name here would be a person's name, which is never stored.
UNNAMED = frozenset({Category.PERSON_TRANSFER, Category.SELF_TRANSFER})


def _save_name(conn: Connection, key: str, name: str | None) -> bool:
    cleaned = clean_name(name)
    return cleaned is not None and save_name(conn, key, cleaned, "llm")


def backfill_names(
    conn: Connection, classify: Classify, account: str | None = None, batch_size: int = 25
) -> int:
    """Ask the model for the name of every labelled payee that has none. Categories stay."""
    query = (
        select(transactions.c.id, transactions.c.narration, transactions.c.direction)
        .where(
            transactions.c.category.is_not(None),
            transactions.c.category.not_in([c.value for c in UNNAMED]),
        )
        .order_by(transactions.c.id)
    )
    if account is not None:
        query = query.where(transactions.c.account == account)
    rows = conn.execute(query).all()
    named = load_names(conn)
    first_row = {}
    for row in rows:
        key = payee_key(row.narration, row.direction)
        if key not in named:
            first_row.setdefault(key, row)

    to_ask = [
        (key, Item(row.id, row.direction, mask_text(row.narration)))
        for key, row in first_row.items()
    ]
    saved = 0
    for batch, answers in _ask_all(classify, to_ask, batch_size):
        for key, item in batch:
            if item.id in answers:
                category, name = _split(answers[item.id])
                if category not in UNNAMED:
                    saved += _save_name(conn, key, name)
    return saved


def _store(conn: Connection, ids: list[int], category: str, source: str) -> None:
    # 'category IS NULL' again here, so a row set in the meantime is never overwritten.
    conn.execute(
        update(transactions)
        .where(transactions.c.id.in_(ids), transactions.c.category.is_(None))
        .values(category=category, category_source=source)
    )


def recheck(conn: Connection, categories: Collection[Category], account: str | None = None) -> int:
    """Clear the model's labels in these categories so the next run decides them again.

    Corrections made by the user are never cleared.
    """
    statement = (
        update(transactions)
        .where(
            transactions.c.category_source == "llm",
            transactions.c.category.in_([c.value for c in categories]),
        )
        .values(category=None, category_source=None)
    )
    if account is not None:
        statement = statement.where(transactions.c.account == account)
    return conn.execute(statement).rowcount


def recheck_list(text: str) -> list[Category]:
    """'bills,unknown' from the command line, as categories."""
    try:
        return [Category(part.strip()) for part in text.split(",") if part.strip()]
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def category_counts(conn: Connection, account: str | None = None) -> Counter[str]:
    """How many transactions each category has. Counts only, safe to share."""
    query = select(transactions.c.category)
    if account is not None:
        query = query.where(transactions.c.account == account)
    return Counter(row.category or "(empty)" for row in conn.execute(query))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Categorise stored transactions.")
    parser.add_argument("--account", help="only this account label, e.g. jio-savings")
    parser.add_argument(
        "--recheck",
        type=recheck_list,
        default=[],
        help="decide these categories again, e.g. bills,unknown (your corrections are kept)",
    )
    parser.add_argument(
        "--names",
        action="store_true",
        help="also ask the model for the shop names of payees labelled before names existed",
    )
    args = parser.parse_args(argv)

    # Imported here, not at the top: llm_classifier imports Category and Item from this
    # module, so importing it at the top of this file would be a circular import.
    from paisa_pilot.llm_classifier import MissingSettings, openai_classifier

    try:
        classify = openai_classifier()
    except MissingSettings as error:
        print(f"cannot start: {error}")
        return 2

    # One database transaction: if the model call fails halfway, nothing is half-saved.
    with get_engine().begin() as conn:
        if args.recheck:
            print(f"cleared for a new decision: {recheck(conn, args.recheck, args.account)}")
        result = categorise(conn, classify, args.account)
        names = backfill_names(conn, classify, args.account) if args.names else None
        counts = category_counts(conn, args.account)

    print(
        f"reused: {result.from_earlier}  model: {result.from_model}  "
        f"left empty: {result.left_empty}"
    )
    if names is not None:
        print(f"names added: {names}")
    for category, count in counts.most_common():
        print(f"  {category}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
