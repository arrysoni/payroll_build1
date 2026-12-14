"""Gross pay rules for hourly and salaried employees.

All money is integer cents, and all hours are integer quarter-hours (4 per hour).
Only integer math is used: no floats, no round(), no Decimal.
Each amount is calculated exactly as one fraction, then rounded once.
"""

from dataclasses import dataclass

QUARTER_HOURS_PER_HOUR = 4
OVERTIME_THRESHOLD_QUARTER_HOURS = 320  # 80 hours
PAY_PERIODS_PER_YEAR = 26

# Overtime pays 1.5x, which is 3/2. Writing it as a fraction keeps the math in integers.
OVERTIME_MULTIPLIER_NUMERATOR = 3
OVERTIME_MULTIPLIER_DENOMINATOR = 2


@dataclass(frozen=True)
class HourlyPayResult:
    """Gross pay for one hourly employee, with the hours split into regular and overtime."""

    gross_cents: int
    regular_quarter_hours: int
    overtime_quarter_hours: int


def round_half_up(numerator: int, denominator: int) -> int:
    """Divide numerator by denominator and round to the nearest integer.

    Exactly .5 rounds up. Both inputs must be non-negative, and denominator must be > 0.
    Doubling both sides turns "add one half, then floor" into whole-number math,
    so it works for any denominator, odd or even.
    """
    return (2 * numerator + denominator) // (2 * denominator)


def calculate_hourly_pay(rate_cents: int, quarter_hours: int) -> HourlyPayResult:
    """Calculate gross pay for an hourly employee for one pay period.

    The first 320 quarter-hours (80 hours) are paid at the normal rate.
    Quarter-hours above 320 are paid at 1.5x.
    The total is built as one exact fraction and rounded once at the end.
    """
    # Split hours at the overtime threshold
    regular_quarter_hours = min(quarter_hours, OVERTIME_THRESHOLD_QUARTER_HOURS)
    overtime_quarter_hours = quarter_hours - regular_quarter_hours

    # Put both parts over one shared denominator:
    #   regular  = rate * regular_qh / 4         = (rate * regular_qh * 2) / 8
    #   overtime = rate * overtime_qh * 3/2 / 4  = (rate * overtime_qh * 3) / 8
    shared_denominator = QUARTER_HOURS_PER_HOUR * OVERTIME_MULTIPLIER_DENOMINATOR
    regular_numerator = rate_cents * regular_quarter_hours * OVERTIME_MULTIPLIER_DENOMINATOR
    overtime_numerator = rate_cents * overtime_quarter_hours * OVERTIME_MULTIPLIER_NUMERATOR

    # Round once, after adding the exact parts
    gross_cents = round_half_up(regular_numerator + overtime_numerator, shared_denominator)

    return HourlyPayResult(
        gross_cents=gross_cents,
        regular_quarter_hours=regular_quarter_hours,
        overtime_quarter_hours=overtime_quarter_hours,
    )


def calculate_salaried_pay(annual_salary_cents: int) -> int:
    """Calculate gross pay for a salaried employee for one pay period.

    Annual salary divided by 26, rounded once to the nearest cent (half up).
    """
    return round_half_up(annual_salary_cents, PAY_PERIODS_PER_YEAR)