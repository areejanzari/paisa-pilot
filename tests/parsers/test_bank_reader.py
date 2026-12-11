import pytest
from reportlab.pdfgen import canvas

from paisa_pilot.parsers.bank.__main__ import main
from paisa_pilot.parsers.bank.reader import NoTextLayer, StatementLocked, read_words
from paisa_pilot.parsers.bank.statement import Status, parse_statement


def test_reads_words_with_positions_and_pages(statement_pdf):
    words = read_words(statement_pdf())

    balance = next(w for w in words if w.text == "9,300.00" and w.x0 > 500)
    assert balance.page == 0
    assert balance.x1 == pytest.approx(550, abs=0.5)  # right-aligned edge survives


def test_a_real_pdf_parses_and_verifies(statement_pdf):
    result = parse_statement(read_words(statement_pdf()))

    assert result.status is Status.VERIFIED, (result.reason, result.checks, result.problems)
    assert len(result.transactions) == 4


def test_a_locked_pdf_opens_with_the_right_password(statement_pdf):
    path = statement_pdf(password="secret")

    assert read_words(path, password="secret")


@pytest.mark.parametrize("password", [None, "wrong"])
def test_a_locked_pdf_without_the_right_password_says_so(statement_pdf, password):
    path = statement_pdf(password="secret")

    with pytest.raises(StatementLocked):
        read_words(path, password=password)


def test_a_pdf_without_text_is_reported_as_needing_ocr(tmp_path):
    path = tmp_path / "scanned.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.rect(50, 50, 200, 200)  # a page with a picture-like shape and no text
    pdf.save()

    with pytest.raises(NoTextLayer):
        read_words(path)


def test_command_line_prints_no_amounts(statement_pdf, capsys):
    exit_code = main([str(statement_pdf())])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "status: verified" in output
    for amount in ("9,300.00", "10,000.00", "500.00", "9300", "930000"):
        assert amount not in output


def test_a_damaged_pdf_says_so(tmp_path):
    from paisa_pilot.parsers.bank.reader import UnreadablePDF

    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 garbage")

    with pytest.raises(UnreadablePDF):
        read_words(path)


def test_reads_a_pdf_straight_from_memory(statement_pdf):
    path = statement_pdf()

    assert read_words(path.read_bytes()) == read_words(path)


def test_a_locked_pdf_in_memory_without_the_password_says_so(statement_pdf):
    content = statement_pdf(password="secret").read_bytes()

    with pytest.raises(StatementLocked):
        read_words(content)
    assert read_words(content, password="secret")
