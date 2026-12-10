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
