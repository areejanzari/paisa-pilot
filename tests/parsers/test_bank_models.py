import pytest

from paisa_pilot.parsers.bank.models import to_paise


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("24,000.00", 2_400_000),
        ("0.00", 0),
        ("1,23,456.78", 12_345_678),
        (" 914.89 ", 91_489),
        ("5", 500),
    ],
)
def test_to_paise_parses_valid_amounts(text, expected):
    assert to_paise(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "12.345", "1,2,3.4.5"])
def test_to_paise_rejects_invalid_amounts(text):
    with pytest.raises(ValueError):
        to_paise(text)
