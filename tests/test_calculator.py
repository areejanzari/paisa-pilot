import pytest

from paisa_pilot.calculator import OPS, CalcError, calculate
from paisa_pilot.numbercheck import allowed_numbers

ALLOWED = allowed_numbers(['{"a": "6800.00", "b": "5100.00", "c": "0", "d": "10", "e": "3"}'])


def test_subtract():
    done = calculate("subtract", ["6800.00", "5100.00"], ALLOWED)
    assert done.result == "1700.00"
    assert done.text == "6800.00 − 5100.00 = 1700.00"


def test_commas_and_rupee_sign_accepted():
    assert calculate("subtract", ["₹6,800", "5,100"], ALLOWED).result == "1700.00"


def test_add_many_and_divide_rounds_half_up():
    assert calculate("add", ["6800", "5100", "10"], ALLOWED).result == "11910.00"
    assert calculate("divide", ["10", "3"], ALLOWED).result == "3.33"
    assert calculate("multiply", ["10", "3"], ALLOWED).text == "10 × 3 = 30.00"


def test_percent_of_and_change():
    assert calculate("percent_of", ["5100", "6800"], ALLOWED).result == "75.00"
    change = calculate("percent_change", ["5100", "6800"], ALLOWED)
    assert change.result == "33.33"
    assert change.text == "% change from 5100 to 6800 = 33.33"


def test_made_up_input_refused():
    with pytest.raises(CalcError, match="9999"):
        calculate("subtract", ["6800", "9999"], ALLOWED)


def test_not_a_number():
    with pytest.raises(CalcError, match="not a number"):
        calculate("add", ["6800", "lots"], ALLOWED)


def test_divide_by_zero():
    for op in ("divide", "percent_of", "percent_change"):
        numbers = ["0", "10"] if op == "percent_change" else ["10", "0"]
        with pytest.raises(CalcError, match="divide by zero"):
            calculate(op, numbers, ALLOWED)


def test_unknown_op():
    with pytest.raises(CalcError):
        calculate("__import__('os')", ["10", "3"], ALLOWED)


def test_wrong_number_of_inputs():
    with pytest.raises(CalcError):
        calculate("subtract", ["10", "3", "0"], ALLOWED)
    with pytest.raises(CalcError):
        calculate("add", ["10"], ALLOWED)
    with pytest.raises(CalcError):
        calculate("add", ["10"] * 21, ALLOWED)


def test_ops_list():
    assert OPS == ("add", "subtract", "multiply", "divide", "percent_of", "percent_change")


def test_huge_result_is_a_calc_error():
    with pytest.raises(CalcError, match="too large"):
        calculate("multiply", ["6800"] * 20, ALLOWED)


def test_negative_figures_can_be_used():
    from decimal import Decimal

    from paisa_pilot.numbercheck import calculator_numbers

    allowed = calculator_numbers(
        ['{"food": {"budget_left_rupees": "-500.00"}, "travel": {"budget_left_rupees": "2000.00"}}']
    )
    assert calculate("add", ["-500.00", "2000.00"], allowed).result == "1500.00"
    # The hyphens in a date are not minus signs.
    assert Decimal("-12") not in calculator_numbers(['{"day": "2026-12-13"}'])
