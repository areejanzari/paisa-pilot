import argparse

import pytest

from paisa_pilot.importer import account_label, import_statement
from paisa_pilot.parsers.bank.statement import Status


@pytest.mark.parametrize(
    ("text", "expected"), [("jio-savings", "jio-savings"), ("  HDFC-Salary ", "hdfc-salary")]
)
def test_account_labels_are_normalised(text, expected):
    assert account_label(text) == expected


@pytest.mark.parametrize("text", ["", "my account", "jio_savings", "-jio", "x" * 65])
def test_bad_account_labels_are_refused(text):
    with pytest.raises(argparse.ArgumentTypeError):
        account_label(text)


@pytest.mark.integration
def test_imports_a_pdf_into_the_database(conn, statement_pdf):
    result, saved = import_statement(conn, statement_pdf(), "test-account")

    assert result.status is Status.VERIFIED
    assert (saved.already_imported, saved.inserted, saved.skipped) == (False, 4, 0)


@pytest.mark.integration
def test_importing_the_same_pdf_again_saves_nothing(conn, statement_pdf):
    path = statement_pdf()
    import_statement(conn, path, "test-account")

    _, again = import_statement(conn, path, "test-account")

    assert again.already_imported


@pytest.mark.integration
def test_a_locked_pdf_imports_with_its_password(conn, statement_pdf):
    _, saved = import_statement(conn, statement_pdf(password="secret"), "test-account", "secret")

    assert saved.inserted == 4


@pytest.mark.integration
def test_imports_a_pdf_from_memory(conn, statement_pdf):
    result, saved = import_statement(conn, statement_pdf().read_bytes(), "test-account")

    assert result.status is Status.VERIFIED
    assert saved.inserted == 4


@pytest.mark.integration
def test_the_same_pdf_from_disk_then_memory_is_one_file(conn, statement_pdf):
    path = statement_pdf()
    import_statement(conn, path, "test-account")

    _, again = import_statement(conn, path.read_bytes(), "test-account")

    assert again.already_imported
