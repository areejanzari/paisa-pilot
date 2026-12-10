from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from paisa_pilot.parsers.bank.__main__ import main
from paisa_pilot.parsers.bank.reader import NoTextLayer, StatementLocked, read_words
from paisa_pilot.parsers.bank.statement import Status, parse_statement

PAGE_HEIGHT = 842  # A4 in points; reportlab measures y from the bottom


def draw_statement(path: Path, password: str | None = None) -> None:
    """An invented statement drawn as a real PDF, with right-aligned amounts."""
    pdf = canvas.Canvas(str(path), pagesize=(595, PAGE_HEIGHT), encrypt=password)
    pdf.setFont("Helvetica", 9)
    y = PAGE_HEIGHT - 60

    def text(x: float, s: str) -> None:
        pdf.drawString(x, y, s)

    def right(x: float, s: str) -> None:
        pdf.drawRightString(x, y, s)

    text(40, "Statement period 01-Nov-2026 to 30-Nov-2026")
    y -= 14
    text(40, "Opening Balance")
    right(200, "10,000.00")
    y -= 20
    for day, narration, withdrawal, deposit, balance in [
        ("03-11-2026", "UPI/DR/1/SHOP", "500.00", "", "9,500.00"),
        ("10-11-2026", "NEFT SALARY", "", "1,000.00", "10,500.00"),
        ("15-11-2026", "UPI/DR/2/GROCER", "1,000.00", "", "9,500.00"),
        ("20-11-2026", "ATM WDL", "200.00", "", "9,300.00"),
    ]:
        text(40, day)
        text(100, day)
        text(160, narration)
        if withdrawal:
            right(400, withdrawal)
        if deposit:
            right(470, deposit)
        right(550, balance)
        y -= 14
    y -= 6
    text(40, "Closing Balance")
    right(200, "9,300.00")
    pdf.save()


def test_reads_words_with_positions_and_pages(tmp_path):
    path = tmp_path / "statement.pdf"
    draw_statement(path)

    words = read_words(path)

    balance = next(w for w in words if w.text == "9,300.00" and w.x0 > 500)
    assert balance.page == 0
    assert balance.x1 == pytest.approx(550, abs=0.5)  # right-aligned edge survives


def test_a_real_pdf_parses_and_verifies(tmp_path):
    path = tmp_path / "statement.pdf"
    draw_statement(path)

    result = parse_statement(read_words(path))

    assert result.status is Status.VERIFIED, (result.reason, result.checks, result.problems)
    assert len(result.transactions) == 4


def test_a_locked_pdf_opens_with_the_right_password(tmp_path):
    path = tmp_path / "locked.pdf"
    draw_statement(path, password="secret")

    assert read_words(path, password="secret")


@pytest.mark.parametrize("password", [None, "wrong"])
def test_a_locked_pdf_without_the_right_password_says_so(tmp_path, password):
    path = tmp_path / "locked.pdf"
    draw_statement(path, password="secret")

    with pytest.raises(StatementLocked):
        read_words(path, password=password)


def test_a_pdf_without_text_is_reported_as_needing_ocr(tmp_path):
    path = tmp_path / "scanned.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.rect(50, 50, 200, 200)  # a page with a picture-like shape and no text
    pdf.save()

    with pytest.raises(NoTextLayer):
        read_words(path)


def test_command_line_prints_no_amounts(tmp_path, capsys):
    path = tmp_path / "statement.pdf"
    draw_statement(path)

    exit_code = main([str(path)])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "status: verified" in output
    for amount in ("9,300.00", "10,000.00", "500.00", "9300", "930000"):
        assert amount not in output
