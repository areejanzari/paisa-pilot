import io
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

from paisa_pilot.parsers.bank.layout import Word


class StatementLocked(Exception):
    """The PDF is password-protected and the password was missing or wrong."""


class UnreadablePDF(Exception):
    """The file starts like a PDF but cannot be read: damaged, or cut short."""


class NoTextLayer(Exception):
    """The PDF has pages but no text: a scanned statement, which needs OCR."""


def read_words(source: Path | bytes, password: str | None = None) -> list[Word]:
    """Every word in the PDF (a file, or its bytes) with its position, pages numbered from 0."""
    pdf_file = io.BytesIO(source) if isinstance(source, bytes) else source
    try:
        with pdfplumber.open(pdf_file, password=password) as pdf:
            page_count = len(pdf.pages)
            words = [
                Word(w["text"], w["x0"], w["x1"], w["top"], page_number)
                for page_number, page in enumerate(pdf.pages)
                for w in page.extract_words()
            ]
    except PdfminerException as error:
        # pdfplumber wraps pdfminer's errors; a wrong password is one of them.
        if error.args and isinstance(error.args[0], PDFPasswordIncorrect):
            raise StatementLocked("wrong or missing password") from error
        raise UnreadablePDF("this PDF is damaged or not a statement") from error
    if page_count and not words:
        raise NoTextLayer(f"{page_count} page(s) but no text; a scanned statement needs OCR")
    return words
