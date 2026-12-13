from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from paisa_pilot.cardbills.email import IST
from paisa_pilot.demo.priya import DemoCard, DemoCardBill, DemoData

REWARDS_ID = "demo-hdfc-rewards"


def message_id(bill: DemoCardBill) -> str:
    return f"demo-{bill.card_label}-{bill.statement_date.isoformat()}"


def rupees(paise: int) -> str:
    return f"{paise / 100:,.2f}"


def _email(card: DemoCard, day: date, subject: str, body: str, html: bool = False) -> bytes:
    domain = card.sender.split("@", 1)[1]
    msg = EmailMessage()
    msg["Authentication-Results"] = (
        f"mx.google.com; dkim=pass header.i=@{domain}; spf=pass smtp.mailfrom={card.sender}; "
        f"dmarc=pass (p=REJECT) header.from={domain}"
    )
    msg["From"] = f"Card Statements <{card.sender}>"
    msg["To"] = "priya@mail.example"
    msg["Subject"] = subject
    msg["Date"] = format_datetime(
        datetime.combine(day, datetime.min.time(), IST) + timedelta(hours=9)
    )
    msg["Message-ID"] = f"<{day.isoformat()}.{card.label}@{domain}>"
    msg.set_content(body, subtype="html" if html else "plain")
    return bytes(msg)


def _plain(card: DemoCard, bill: DemoCardBill) -> bytes:
    body = (
        "Dear Priya,\n\n"
        f"Your credit card statement for card ending {card.last4} is ready.\n\n"
        f"Statement Date: {bill.statement_date:%d/%m/%Y}\n"
        f"Total Amount Due: Rs. {rupees(bill.total_due_paise)}\n"
        f"Minimum Amount Due: Rs. {rupees(bill.minimum_due_paise)}\n"
        f"Payment Due Date: {bill.due_date:%d/%m/%Y}\n\n"
        "Please pay on time to avoid late payment charges.\n"
    )
    return _email(card, bill.statement_date, "Your credit card statement", body)


def _html(card: DemoCard, bill: DemoCardBill) -> bytes:
    rows = [
        (
            "Statement Date",
            f"{bill.statement_date:%B} {bill.statement_date.day}, {bill.statement_date.year}",
        ),
        ("Total Amount Due", f"INR {rupees(bill.total_due_paise)}"),
        ("Minimum Amount Due", f"INR {rupees(bill.minimum_due_paise)}"),
        ("Due Date", f"{bill.due_date:%B} {bill.due_date.day}, {bill.due_date.year}"),
    ]
    cells = "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in rows)
    body = (
        "<html><body><p>Dear Priya,</p>"
        f"<p>Card Number 4XXXXXXXXXXX{card.last4}</p>"
        f"<table>{cells}</table><p>Thank you for banking with us.</p></body></html>"
    )
    return _email(card, bill.statement_date, "Credit Card Statement", body, html=True)


def _rewards(card: DemoCard, day: date) -> bytes:
    body = (
        "Dear Priya,\n\nYou have earned 1,250 reward points this month. "
        "Redeem them for vouchers worth up to Rs. 312 before they expire.\n"
    )
    return _email(card, day, "Your reward points", body)


def bill_emails(data: DemoData) -> dict[str, bytes]:
    """Message id → raw email, one per bill plus the reward-points email."""
    cards = {c.label: c for c in data.cards}
    emails = {}
    for bill in data.card_bills:
        card = cards[bill.card_label]
        make = _html if card.issuer == "icici" else _plain
        emails[message_id(bill)] = make(card, bill)
    end = data.statements[-1].period_end
    emails[REWARDS_ID] = _rewards(cards["hdfc-millennia"], end - timedelta(days=2))
    return emails
