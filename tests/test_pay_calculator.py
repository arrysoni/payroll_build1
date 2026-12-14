"""Unit tests for app/pay_calculator.py: pay math, boundaries and rounding."""

import pytest

from app.pay_calculator import (
    calculate_hourly_pay,
    calculate_salaried_pay,
    round_half_up,
)


@pytest.mark.parametrize(
    "numerator, denominator, expected",
    [
        (5, 2, 3),  # 2.5 -> exactly half rounds up
        (7, 4, 2),  # 1.75 -> rounds up
        (9, 4, 2),  # 2.25 -> rounds down
        (8, 4, 2),  # 2.0 -> divides evenly
        (0, 4, 0),  # zero stays zero
    ],
)
def test_round_half_up_rounds_to_nearest_with_half_going_up(numerator, denominator, expected):
    assert round_half_up(numerator, denominator) == expected


# At rate 2500 cents/h: one regular quarter-hour = 625 cents,
# one overtime quarter-hour = 625 x 1.5 = 937.5 cents.
@pytest.mark.parametrize(
    "quarter_hours, expected_regular, expected_overtime, expected_gross",
    [
        (319, 319, 0, 199_375),   # 79.75 h: 319 x 625, just under the threshold
        (320, 320, 0, 200_000),   # 80 h: exactly at the threshold, no overtime
        (321, 320, 1, 200_938),   # 80.25 h: 200,000 + 937.5 = 200,937.5 -> half rounds up
        (330, 320, 10, 209_375),  # 82.5 h: 200,000 + 10 x 937.5
        (400, 320, 80, 275_000),  # 100 h (maximum allowed): 200,000 + 80 x 937.5
    ],
)
def test_hourly_pay_at_overtime_boundaries(
    quarter_hours, expected_regular, expected_overtime, expected_gross
):
    result = calculate_hourly_pay(rate_cents=2500, quarter_hours=quarter_hours)

    assert result.regular_quarter_hours == expected_regular
    assert result.overtime_quarter_hours == expected_overtime
    assert result.gross_cents == expected_gross


def test_hourly_pay_rounds_exact_half_cent_up():
    # 0.25 h at 2,502 cents/h = 625.5 cents -> 626
    result = calculate_hourly_pay(rate_cents=2502, quarter_hours=1)

    assert result.gross_cents == 626


@pytest.mark.parametrize(
    "annual_salary_cents, expected_gross_cents",
    [
        (5_200_013, 200_001),  # 200,000.5 -> exactly half rounds up
        (5_200_012, 200_000),  # 200,000.46 -> rounds down
        (7_800_000, 300_000),  # divides evenly
    ],
)
def test_salaried_pay_divides_annual_salary_by_26_and_rounds_half_up(
    annual_salary_cents, expected_gross_cents
):
    assert calculate_salaried_pay(annual_salary_cents) == expected_gross_cents