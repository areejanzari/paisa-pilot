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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("amex 3782 822463 10005", "amex XXXX XXXXXX X0005"),
        ("3782-822463-10005", "XXXX-XXXXXX-X0005"),
        ("diners 3056 930902 5904", "diners XXXX XXXXXX 5904"),
        ("9 8 7 65 43210", "X X X XX X3210"),
        ("98 76 54 32 10", "XX XX XX 32 10"),
        ("9876 543 210", "XXXX XX3 210"),
        ("+91 9 8 7 65 43210", "+XX X X X XX X3210"),
        ("9,8,7,6,5,4,3,2,1,0", "X,X,X,X,X,X,3,2,1,0"),
        ("2026-12-19 98765 43210", "2026-12-19 XXXXX X3210"),
        ("9, 8, 7, 6, 5, 4, 3, 2, 1, 0", "X, X, X, X, X, X, 3, 2, 1, 0"),
        (
            "nine eight seven six five four three two one zero",
            "XXXX XXXX XXXX XXXX XXXX XXXX three two one zero",
        ),
        ("Nine-eight-seven-six-five-four", "XXXX-XXXX-seven-six-five-four"),
    ],
)
def test_numbers_in_any_grouping_are_masked(text, expected):
    assert mask_text(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "₹1,25,000",
        "12 12 2026",
        "2026-12-19",
        "7, 8, 9, 10, 11, 12",
        "twenty five thousand",
        "₹9 ₹8",
        "one two three",
        "1234, 5678, 9012",  # a known limit: multi-digit comma groups
        "[1, 2, 3, 4, 5, 6, 7, 8, 9]",  # a list in a tool result
        "20261219 103045",  # a bank date and time
        "2026-12-19 2026-12-20 2026-12-21",
    ],
)
def test_ordinary_numbers_stay_unchanged(text):
    assert mask_text(text) == text
