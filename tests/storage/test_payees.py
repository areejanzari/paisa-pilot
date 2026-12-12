import pytest

from paisa_pilot.storage.payees import clean_name, load_names, save_name


@pytest.mark.parametrize(
    "text, name",
    [
        ("  Swiggy  ", "Swiggy"),
        ("Bajaj   Finance", "Bajaj Finance"),
        ("", None),
        ("   ", None),
        (None, None),
        ("ankit@okaxis", None),
        ("Airtel 9876543210", None),
        ("A" * 41, None),
        ("A" * 40, "A" * 40),
    ],
)
def test_clean_name(text, name):
    assert clean_name(text) == name


@pytest.mark.integration
def test_user_name_wins_over_llm(conn):
    key = "debit:UPI DR SWIGGY"
    assert save_name(conn, key, "Swiggy", "user")
    assert not save_name(conn, key, "Swiggy Ltd", "llm")
    assert load_names(conn)[key] == "Swiggy"


@pytest.mark.integration
def test_llm_name_can_be_replaced(conn):
    key = "debit:UPI DR SWIGGY"
    assert save_name(conn, key, "Swiggy Ltd", "llm")
    assert save_name(conn, key, "Swiggy", "llm")
    assert load_names(conn)[key] == "Swiggy"
    assert save_name(conn, key, "Swiggy Food", "user")
    assert load_names(conn)[key] == "Swiggy Food"


@pytest.mark.parametrize("text", ["Unknown", "N/A", "na", "None", "XXXX", "sw***", "UPI", "-"])
def test_placeholders_are_not_names(text):
    assert clean_name(text) is None
