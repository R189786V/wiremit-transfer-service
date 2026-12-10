from decimal import Decimal

import pytest

from app.fee import calculate_fee


@pytest.mark.parametrize(
    "amount, expected",
    [
        ("10.00", "2.00"),      # minimum fee applies
        ("50.00", "2.00"),      # 3% = 1.50, below minimum
        ("66.67", "2.00"),      # 3% = 2.0001, rounds to 2.00
        ("100.00", "3.00"),     # 3% = 3.00
        ("1000.00", "30.00"),   # 3% = 30.00
    ],
)
def test_fee_matches_brief(amount, expected):
    assert calculate_fee(Decimal(amount)) == Decimal(expected)


def test_minimum_fee_boundary():
    # 66.66 * 3% = 1.9998, still below the 2.00 minimum
    assert calculate_fee(Decimal("66.66")) == Decimal("2.00")


def test_rounds_half_up_to_cents():
    # 83.50 * 3% = 2.505, must round up to 2.51 (not down to 2.50)
    assert calculate_fee(Decimal("83.50")) == Decimal("2.51")


def test_returns_decimal_with_two_places():
    fee = calculate_fee(Decimal("100"))
    assert isinstance(fee, Decimal)
    assert fee == Decimal("3.00")
    assert str(fee) == "3.00"


def test_accepts_float_input_without_float_errors():
    assert calculate_fee(66.67) == Decimal("2.00")


@pytest.mark.parametrize("bad", [0, -5, "0.00"])
def test_rejects_non_positive_amounts(bad):
    with pytest.raises(ValueError):
        calculate_fee(bad)
