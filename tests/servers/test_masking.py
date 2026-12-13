import pytest

from paisa_pilot.mcp.masking import mask_text, mask_value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("UPI/DR/123/rahulsharma@okaxis/Pay", "UPI/DR/123/ra***@okaxis/Pay"),
        ("UPI/swiggy@icici", "UPI/sw***@icici"),
        ("9876543210@ybl", "98***@ybl"),
        ("CALL 9876543210 FOR HELP", "CALL XXXXXX3210 FOR HELP"),
        ("NEFT REF 123456789012", "NEFT REF XXXXXXXX9012"),
        ("ATM WDL", "ATM WDL"),
    ],
)
def test_personal_identifiers_are_masked(text, expected):
    assert mask_text(text) == expected


@pytest.mark.parametrize("text", ["123456789.00", "38355.05", "2026-11-30", "164.24"])
def test_amounts_and_dates_are_left_alone(text):
    assert mask_text(text) == text


def test_masking_reaches_inside_nested_results():
    result = {"rows": [{"narration": "UPI/ravi@okaxis", "amount_rupees": "500.00", "n": 3}]}

    assert mask_value(result) == {
        "rows": [{"narration": "UPI/ra***@okaxis", "amount_rupees": "500.00", "n": 3}]
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("did I pay 98765 43210?", "did I pay XXXXX X3210?"),
        ("call +91-98765-43210", "call +91-XXXXX-X3210"),
        ("card 4111 1111 1111 1111", "card XXXX XXXX XXXX 1111"),
        ("card 4111-1111-1111-1111", "card XXXX-XXXX-XXXX-1111"),
    ],
)
def test_spaced_phone_and_card_numbers_are_masked(text, expected):
    assert mask_text(text) == expected


@pytest.mark.parametrize("text", ["₹1,250 and ₹3,400", "12 Dec 2026", "18000 5000"])
def test_spaced_amounts_are_left_alone(text):
    assert mask_text(text) == text
