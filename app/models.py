"""Data models for the payroll CLI.

Plain data containers only: no validation and no database code.
Money is always stored as integer cents.
Hours are always stored as integer quarter-hours (1 hour = 4 quarter-hours).
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum


class PayType(str, Enum):
    """How an employee is paid. Values match the CLI input text."""

    HOURLY = "hourly"
    SALARIED = "salaried"


@dataclass
class Employee:
    """A person on payroll.

    rate_cents means cents per hour for HOURLY,
    and annual salary in cents for SALARIED.
    """

    name: str
    pay_type: PayType
    rate_cents: int
    is_active: bool = True
    id: int | None = None


@dataclass
class Timesheet:
    """Hours one employee worked in one pay period, in quarter-hours."""

    employee_id: int
    period_start: date
    quarter_hours: int
    id: int | None = None


@dataclass
class PayStub:
    """A saved record of what one employee was paid for one period.

    pay_type and rate_cents are copied from the employee at run time,
    so the stub still shows what was actually paid if the rate later changes.
    For SALARIED stubs, both hour fields are 0.
    """

    employee_id: int
    period_start: date
    pay_type: PayType
    rate_cents: int
    regular_quarter_hours: int
    overtime_quarter_hours: int
    gross_cents: int
    id: int | None = None