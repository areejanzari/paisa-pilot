"""Asking an LLM , through LangChain, for the category of each item."""

from typing import Any, Protocol

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from paisa_pilot.categoriser import Answer, Category, Classify, Item
from paisa_pilot.config import get_settings


class Label(BaseModel):
    id: int
    category: Category
    name: str = Field("", description="short business name, or empty")


class Labels(BaseModel):
    labels: list[Label]


MODEL_TIMEOUT_SECONDS = 60


class MissingSettings(Exception):
    """The API key or model name is not set in .env."""


class StructuredModel(Protocol):
    def invoke(self, messages: list[Any]) -> Any: ...


INSTRUCTIONS = """You categorise Indian bank statement transactions.

Each line is: id | debit or credit | narration. Narrations are bank text such as
'UPI/DR/<ref>/<payee name>/<bank>/<upi id>/<remark>', 'NEFT ...', 'ACH ...', 'ATM WDL ...'.
Payee names are often cut short. Personal identifiers are masked with X or ***.

Give every id exactly one category from this list:
salary: pay from an employer (credit)
interest: interest paid by the bank (credit)
refund: money returned by a merchant, or a reversed payment (credit)
food: restaurants, cafes, food delivery
groceries: supermarkets, grocery delivery, provision stores
shopping: online and retail shopping, clothes, electronics
travel: cabs, trains, flights, buses, hotels
fuel: petrol and diesel
bills: electricity, water, gas, mobile, broadband, DTH, bill-payment services
rent: house rent
emi: loan repayments and EMIs
investment: mutual funds, SIPs, stocks, deposits
insurance: insurance premiums
health: pharmacies, hospitals, clinics, labs
education: fees, courses, books
entertainment: movies, events, streaming and other subscriptions
cash: ATM or cash withdrawals and deposits
charges: bank fees, penalties and their GST
card_payment: paying a credit card bill ('CC PAYMENT', 'CREDIT CARD', BillDesk to a card issuer)
self_transfer: money between the user's own accounts (same name both sides, 'SELF', 'OWN A/C')
person_transfer: money to or from an individual person, not a business
unknown: anything you cannot decide with confidence

Rules:
- Decide from the payee and the channel, not from guesses about the person.
- A payment to an individual is person_transfer, even if it might be rent or a purchase.
- Paying a card bill is card_payment, never bills.
- If you are not confident, answer unknown. A wrong category is worse than unknown.

Also give the payee's short business name as people know it (for example Swiggy, Airtel,
Bajaj Finance). Leave name empty for an individual person, or if you are not sure."""


def make_classifier(model: StructuredModel) -> Classify:
    """Wrap a model that returns Labels as a Classify function."""

    def classify(items: list[Item]) -> dict[int, Category | Answer]:
        lines = "\n".join(f"{item.id} | {item.direction} | {item.text}" for item in items)
        reply: Labels = model.invoke([SystemMessage(INSTRUCTIONS), HumanMessage(lines)])
        asked = {item.id for item in items}
        # Ids the model made up are ignored; ids it skipped stay empty.
        return {
            label.id: Answer(label.category, label.name) if label.name.strip() else label.category
            for label in reply.labels
            if label.id in asked
        }

    return classify


def openai_classifier() -> Classify:
    """The real classifier, configured from OPENAI_API_KEY and OPENAI_MODEL in .env."""
    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_model:
        raise MissingSettings("set OPENAI_API_KEY and OPENAI_MODEL in .env")

    from langchain_openai import ChatOpenAI

    chat = ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        timeout=MODEL_TIMEOUT_SECONDS,
    )
    # Structured output: the reply must match Labels, so every category is from the list.
    return make_classifier(chat.with_structured_output(Labels))
