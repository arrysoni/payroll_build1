"""Tests for app/repository.py: transaction behavior."""

import sqlite3
from datetime import date

import pytest

from app.models import Employee, PayStub, PayType
from app.repository import PayrollRepository

PERIOD_START = date(2026, 1, 5)


def make_salaried_stub(employee_id: int) -> PayStub:
    """Build a simple salaried stub for the test period."""
    return PayStub(
        employee_id=employee_id,
        period_start=PERIOD_START,
        pay_type=PayType.SALARIED,
        rate_cents=5_200_000,
        regular_quarter_hours=0,
        overtime_quarter_hours=0,
        gross_cents=200_000,
    )


def test_save_payroll_run_is_all_or_nothing_when_one_stub_fails():
    # Arrange
    repository = PayrollRepository(":memory:")
    employee = repository.add_employee(
        Employee(name="Sam", pay_type=PayType.SALARIED, rate_cents=5_200_000)
    )
    valid_stub = make_salaried_stub(employee.id)
    stub_for_missing_employee = make_salaried_stub(99)  # breaks the foreign key

    # Act
    with pytest.raises(sqlite3.IntegrityError):
        repository.save_payroll_run(PERIOD_START, [valid_stub, stub_for_missing_employee])

    # Assert: the valid stub and the run row were both rolled back
    assert repository.list_stubs(PERIOD_START) == []
    assert repository.payroll_has_run(PERIOD_START) is False