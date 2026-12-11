"""Draw one of Priya's statements as a real PDF, laid out like a bank statement."""

import io

from reportlab.pdfgen import canvas

from paisa_pilot.demo.priya import DemoStatement
from paisa_pilot.parsers.bank.models import Direction

PAGE_WIDTH, PAGE_HEIGHT = 595, 842  # A4 in points; reportlab measures y from the bottom
TOP, BOTTOM, LINE = PAGE_HEIGHT - 50, 60, 14
DATE_X, VALUE_X, NARRATION_X = 40, 100, 160
WITHDRAWAL_RIGHT, DEPOSIT_RIGHT, BALANCE_RIGHT = 400, 470, 550


def rupees(paise: int) -> str:
    return f"{paise / 100:,.2f}"


def render_statement(statement: DemoStatement) -> bytes:
    """The statement as PDF bytes. The same statement always gives the same bytes."""
    buffer = io.BytesIO()
    # invariant=1 leaves out the creation time and random file id, so the bytes repeat and
    # uploading the same statement twice is caught as a duplicate.
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT), invariant=1)
    period = (
        f"Statement period {statement.period_start:%d-%b-%Y} to {statement.period_end:%d-%b-%Y}"
    )
    y = 0.0

    def new_page(first: bool) -> None:
        nonlocal y
        if not first:
            pdf.showPage()
        pdf.setFont("Helvetica", 8)
        y = TOP
        pdf.drawString(DATE_X, y, "Paisa Demo Bank - Savings Account (sample data)")
        y -= LINE
        pdf.drawString(DATE_X, y, period)
        y -= LINE
        if first:
            pdf.drawString(DATE_X, y, "Opening Balance")
            pdf.drawRightString(200, y, rupees(statement.opening_balance_paise))
            y -= LINE
        y -= 6
        pdf.drawString(DATE_X, y, "Date")
        pdf.drawString(VALUE_X, y, "Value")
        pdf.drawString(NARRATION_X, y, "Narration")
        pdf.drawRightString(WITHDRAWAL_RIGHT, y, "Withdrawals")
        pdf.drawRightString(DEPOSIT_RIGHT, y, "Deposits")
        pdf.drawRightString(BALANCE_RIGHT, y, "Balance")
        y -= LINE

    new_page(first=True)
    for t in statement.transactions:
        if y < BOTTOM:
            new_page(first=False)
        day = f"{t.txn_date:%d-%m-%Y}"
        pdf.drawString(DATE_X, y, day)
        pdf.drawString(VALUE_X, y, day)
        pdf.drawString(NARRATION_X, y, t.narration)
        right = WITHDRAWAL_RIGHT if t.direction is Direction.DEBIT else DEPOSIT_RIGHT
        pdf.drawRightString(right, y, rupees(t.amount_paise))
        pdf.drawRightString(BALANCE_RIGHT, y, rupees(t.balance_paise))
        y -= LINE

    if y - 6 < BOTTOM:
        new_page(first=False)
    y -= 6
    pdf.drawString(DATE_X, y, "Closing Balance")
    pdf.drawRightString(200, y, rupees(statement.closing_balance_paise))
    pdf.save()
    return buffer.getvalue()
