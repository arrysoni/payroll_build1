"""Tests for app/service.py: validation, hours, payroll runs and skipping."""

import pytest

from app.exceptions import NotFoundError, PayrollAlreadyRunError, ValidationError
from app.models import PayType
from app.repository import PayrollRepository
from app.service import PayrollService

PERIOD_START = "2026-01-05"
NEXT_PERIOD_START = "2026-01-19"


@pytest.fixture
def service() -> PayrollService:
    """A service backed by a fresh, empty in-memory database for every test."""
    return PayrollService(PayrollRepository(":memory:"))


# ---------- Employees ----------


def test_add_employee_trims_name_and_normalizes_pay_type(service):
    # Act
    employee = service.add_employee("  Priya  ", " Hourly ", 2500)

    # Assert
    assert employee.name == "Priya"
    assert employee.pay_type == PayType.HOURLY
    assert employee.is_active is True
    assert employee.id is not None


@pytest.mark.parametrize(
    "invalid_name, expected_message",
    [
        ("", "Name is required"),
        ("   ", "Name is required"),
        ("a" * 101, "at most 100 characters"),
    ],
)
def test_add_employee_rejects_invalid_names(service, invalid_name, expected_message):
    with pytest.raises(ValidationError, match=expected_message):
        service.add_employee(invalid_name, "hourly", 2500)


def test_add_employee_accepts_name_of_exactly_100_characters(service):
    # Arrange
    longest_valid_name = "a" * 100

    # Act
    employee = service.add_employee(longest_valid_name, "hourly", 2500)

    # Assert
    assert employee.name == longest_valid_name


def test_add_employee_rejects_unknown_pay_type(service):
    with pytest.raises(ValidationError, match="Invalid pay type"):
        service.add_employee("Priya", "contract", 2500)


@pytest.mark.parametrize("invalid_rate", [0, -1, True])
def test_add_employee_rejects_invalid_rates(service, invalid_rate):
    with pytest.raises(ValidationError, match="greater than 0"):
        service.add_employee("Priya", "hourly", invalid_rate)


def test_deactivate_unknown_employee_raises_not_found(service):
    with pytest.raises(NotFoundError, match="No employee with id 99"):
        service.deactivate_employee(99)


def test_deactivate_employee_twice_is_allowed_and_leaves_employee_inactive(service):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)

    # Act
    service.deactivate_employee(employee.id)
    service.deactivate_employee(employee.id)  # second call must not raise

    # Assert
    stored_employee = service.list_employees()[0]
    assert stored_employee.is_active is False


# ---------- Hours ----------


def test_record_hours_converts_hours_to_quarter_hours(service):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)

    # Act
    timesheet = service.record_hours(employee.id, PERIOD_START, "82.5")

    # Assert
    assert timesheet.quarter_hours == 330


@pytest.mark.parametrize(
    "hours_text, expected_quarter_hours",
    [
        ("0.25", 1),  # smallest valid
        ("100", 400),  # largest valid
    ],
)
def test_record_hours_accepts_boundary_values(service, hours_text, expected_quarter_hours):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)

    # Act
    timesheet = service.record_hours(employee.id, PERIOD_START, hours_text)

    # Assert
    assert timesheet.quarter_hours == expected_quarter_hours


@pytest.mark.parametrize(
    "invalid_hours, expected_message",
    [
        ("7.3", "quarter-hour steps"),
        ("0", "more than 0"),
        ("-1", "more than 0"),
        ("100.25", "at most 100"),
        ("abc", "Invalid hours"),
        ("nan", "Invalid hours"),
    ],
)
def test_record_hours_rejects_invalid_hours(service, invalid_hours, expected_message):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)

    # Act / Assert
    with pytest.raises(ValidationError, match=expected_message):
        service.record_hours(employee.id, PERIOD_START, invalid_hours)


@pytest.mark.parametrize(
    "invalid_date",
    [
        "2026-02-30",  # not a real date
        "20260105",  # real date, but not YYYY-MM-DD
    ],
)
def test_record_hours_rejects_invalid_dates(service, invalid_date):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)

    # Act / Assert
    with pytest.raises(ValidationError, match="Invalid period start"):
        service.record_hours(employee.id, invalid_date, "8")


def test_record_hours_rejects_salaried_employee(service):
    # Arrange
    employee = service.add_employee("Sam", "salaried", 5_200_000)

    # Act / Assert
    with pytest.raises(ValidationError, match="hourly employees"):
        service.record_hours(employee.id, PERIOD_START, "8")


def test_record_hours_for_unknown_employee_raises_not_found(service):
    with pytest.raises(NotFoundError, match="No employee with id 99"):
        service.record_hours(99, PERIOD_START, "8")


def test_record_hours_twice_for_same_period_is_rejected(service):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)
    service.record_hours(employee.id, PERIOD_START, "8")

    # Act / Assert
    with pytest.raises(ValidationError, match="already recorded"):
        service.record_hours(employee.id, PERIOD_START, "4")


def test_record_hours_after_payroll_run_for_that_period_is_rejected(service):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)
    service.run_payroll(PERIOD_START)

    # Act / Assert
    with pytest.raises(PayrollAlreadyRunError, match="already been run"):
        service.record_hours(employee.id, PERIOD_START, "8")


def test_record_hours_for_a_different_period_after_a_run_still_works(service):
    # Arrange
    employee = service.add_employee("Priya", "hourly", 2500)
    service.run_payroll(PERIOD_START)

    # Act
    timesheet = service.record_hours(employee.id, NEXT_PERIOD_START, "8")

    # Assert
    assert timesheet.quarter_hours == 32


# ---------- Payroll runs ----------


def test_run_payroll_creates_snapshot_stubs_for_hourly_and_salaried(service):
    # Arrange
    hourly_employee = service.add_employee("Priya", "hourly", 2500)
    salaried_employee = service.add_employee("Sam", "salaried", 5_200_013)
    service.record_hours(hourly_employee.id, PERIOD_START, "82.5")

    # Act
    result = service.run_payroll(PERIOD_START)

    # Assert
    assert len(result.stubs) == 2
    hourly_stub, salaried_stub = result.stubs

    assert hourly_stub.employee_id == hourly_employee.id
    assert hourly_stub.pay_type == PayType.HOURLY
    assert hourly_stub.rate_cents == 2500
    assert hourly_stub.regular_quarter_hours == 320
    assert hourly_stub.overtime_quarter_hours == 10
    assert hourly_stub.gross_cents == 209_375

    assert salaried_stub.employee_id == salaried_employee.id
    assert salaried_stub.pay_type == PayType.SALARIED
    assert salaried_stub.rate_cents == 5_200_013
    assert salaried_stub.regular_quarter_hours == 0
    assert salaried_stub.overtime_quarter_hours == 0
    assert salaried_stub.gross_cents == 200_001  # 200,000.5 rounds half up


def test_run_payroll_skips_no_hours_and_inactive_employees_with_reasons(service):
    # Arrange
    no_hours_employee = service.add_employee("Ana", "hourly", 2500)
    inactive_employee = service.add_employee("Ben", "salaried", 5_200_000)
    service.deactivate_employee(inactive_employee.id)

    # Act
    result = service.run_payroll(PERIOD_START)

    # Assert
    assert result.stubs == []
    skipped_summary = [(skipped.employee_id, skipped.reason) for skipped in result.skipped]
    assert skipped_summary == [
        (no_hours_employee.id, "no hours recorded"),
        (inactive_employee.id, "inactive"),
    ]


def test_run_payroll_twice_for_same_period_is_rejected(service):
    # Arrange
    service.add_employee("Sam", "salaried", 5_200_000)
    service.run_payroll(PERIOD_START)

    # Act / Assert
    with pytest.raises(PayrollAlreadyRunError, match="already been run"):
        service.run_payroll(PERIOD_START)


def test_run_where_everyone_is_skipped_still_blocks_a_second_run(service):
    # Arrange
    service.add_employee("Ana", "hourly", 2500)  # no hours recorded
    first_result = service.run_payroll(PERIOD_START)
    assert first_result.stubs == []

    # Act / Assert
    with pytest.raises(PayrollAlreadyRunError, match="already been run"):
        service.run_payroll(PERIOD_START)


def test_list_stubs_returns_saved_stubs_ordered_by_employee_id(service):
    # Arrange
    service.add_employee("Sam", "salaried", 5_200_000)
    service.add_employee("Lee", "salaried", 7_800_000)
    run_result = service.run_payroll(PERIOD_START)

    # Act
    listed_stubs = service.list_stubs(PERIOD_START)

    # Assert
    assert listed_stubs == run_result.stubs
    listed_employee_ids = [stub.employee_id for stub in listed_stubs]
    assert listed_employee_ids == sorted(listed_employee_ids)