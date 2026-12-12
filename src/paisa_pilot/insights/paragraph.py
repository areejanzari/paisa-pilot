"""A short written summary of a month, where every number is checked against the data.

The model sees only computed figures and category names: never narrations, payee names
or single transactions. Any number in its reply that is not in those figures gets one
rewrite with a correction; if it still fails, the paragraph is dropped.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage

from paisa_pilot.categoriser import Category
from paisa_pilot.config import get_settings
from paisa_pilot.insights.summary import MonthlySummary
from paisa_pilot.llm_classifier import MissingSettings

# (facts, correction note or None) -> paragraph
Writer = Callable[[str, str | None], str]

NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
# Amounts written in words or shorthand ('twelve thousand', 'one lakh', '3k') can't be
# checked against the figures, so a paragraph using them fails the check.
AMOUNT_WORDS = re.compile(
    r"\b(hundreds?|thousands?|lakhs?|lacs?|crores?|millions?|billions?)\b"
    r"|(?<![\w.])\d[\d,.]*\s?(k|l|cr|lac|lakh|mn|bn)\b",
    re.IGNORECASE,
)
MODEL_TIMEOUT_SECONDS = 30

INSTRUCTIONS = """You write a short summary of one month of a person's spending.

Write 3 or 4 plain sentences from the figures you are given. Use only those figures and
copy each one exactly as written; do not round, convert, add up or invent any number.
Do not give any advice: no suggestions about spending, saving, investing, loans or
purchases. Only describe what happened."""


@dataclass(frozen=True)
class Paragraph:
    text: str | None
    status: Literal["checked", "dropped"]
    attempts: int


def whole_rupees(paise: int) -> str:
    """Rounded half up to whole rupees, with Western commas: 123450 -> '1,235'."""
    rounded = (abs(paise) + 50) // 100
    return f"{'-' if paise < 0 else ''}{rounded:,}"


def facts_text(s: MonthlySummary) -> str:
    month = s.month.strftime("%B %Y")
    lines = [f"Month: {month}"]
    if s.complete:
        lines.append("The month is complete.")
    else:
        lines.append(f"Data so far, up to {s.data_to.day} {month}.")
    lines += [
        f"Spending: ₹{whole_rupees(s.spending_paise)}",
        f"Income: ₹{whole_rupees(s.income_paise)}",
    ]
    if s.savings_rate_pct is not None:
        lines.append(f"Savings rate: {s.savings_rate_pct}%")
    lines += [
        f"Card bills paid: ₹{whole_rupees(s.card_bills_paid_paise)}",
        f"Needs: ₹{whole_rupees(s.needs_paise)}",
        f"Wants: ₹{whole_rupees(s.wants_paise)}",
        f"Recurring payments: ₹{whole_rupees(s.recurring_paise)}",
        f"One-off spending: ₹{whole_rupees(s.one_off_paise)}",
    ]
    for line in s.lines:
        if not line.counted or line.category == Category.CARD_PAYMENT:
            continue
        extra = []
        if line.usual_paise is not None:
            extra.append(f"usual ₹{whole_rupees(line.usual_paise)}")
        if line.budget_paise is not None:
            extra.append(f"budget ₹{whole_rupees(line.budget_paise)}")
        suffix = f" ({', '.join(extra)})" if extra else ""
        lines.append(
            f"Category {line.category}: ₹{whole_rupees(line.total_paise)}, "
            f"{line.transactions} payments{suffix}"
        )
    leaks = s.small_leaks
    lines.append(
        f"Small purchases under ₹{whole_rupees(leaks.limit_paise)}: "
        f"{leaks.transactions} payments, ₹{whole_rupees(leaks.total_paise)}"
    )
    return "\n".join(lines)


def numbers_in(text: str) -> set[Decimal]:
    """Every number in the text: '₹1,20,000' -> 120000, '38.5%' -> 38.5."""
    return {Decimal(match.replace(",", "")) for match in NUMBER.findall(text)}


def unchecked_numbers(paragraph: str, facts: str) -> set[Decimal]:
    return numbers_in(paragraph) - numbers_in(facts)


def _problem(text: str, facts: str) -> str | None:
    if not text.strip():
        return "The reply was empty. Write the summary."
    words = sorted({m.group(0).strip() for m in AMOUNT_WORDS.finditer(text)})
    if words:
        return (
            f"Amounts in words or shorthand are not allowed: {', '.join(words)}. "
            "Write amounts as the figures listed, copied exactly."
        )
    bad = unchecked_numbers(text, facts)
    if bad:
        listed = ", ".join(str(n) for n in sorted(bad))
        return (
            f"These numbers are not in the figures: {listed}. "
            "Use only the figures listed, copied exactly."
        )
    return None


def write_paragraph(s: MonthlySummary, writer: Writer) -> Paragraph:
    facts = facts_text(s)
    text = writer(facts, None)
    problem = _problem(text, facts)
    if problem is None:
        return Paragraph(text.strip(), "checked", 1)
    text = writer(facts, problem)
    if _problem(text, facts) is None:
        return Paragraph(text.strip(), "checked", 2)
    return Paragraph(None, "dropped", 2)


def openai_writer() -> Writer:
    """The real writer, configured from OPENAI_API_KEY and OPENAI_MODEL in .env."""
    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_model:
        raise MissingSettings("set OPENAI_API_KEY and OPENAI_MODEL in .env")

    from langchain_openai import ChatOpenAI

    chat = ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        timeout=MODEL_TIMEOUT_SECONDS,
    )

    def write(facts: str, note: str | None) -> str:
        prompt = facts if note is None else f"{facts}\n\nCorrection: {note}"
        reply = chat.invoke([SystemMessage(INSTRUCTIONS), HumanMessage(prompt)])
        return reply.text  # joins text parts when the reply is a list of content blocks

    return write
