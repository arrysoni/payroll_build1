"""Business rules for the payroll CLI.

The service validates and converts the CLI's string input, applies the payroll
rules and calls the repository for storage. No SQL here.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from app.exceptions import NotFoundError, PayrollAlreadyRunError, ValidationError
from app.models import Employee, PayStub, PayType, Timesheet
from app.pay_calculator import (
    QUARTER_HOURS_PER_HOUR,
    calculate_hourly_pay,
    calculate_salaried_pay,
)
from app.repository import PayrollRepository

MAX_NAME_LENGTH = 100
MAX_HOURS_PER_PERIOD = 100


@dataclass(frozen=True)
class SkippedEmployee:
    """An employee who was not paid in a run, and why."""

    employee_id: int
    name: str
    reason: str


@dataclass(frozen=True)
class PayrollRunResult:
    """What a payroll run produced: saved stubs and skipped employees."""

    stubs: list[PayStub]
    skipped: list[SkippedEmployee]


class PayrollService:
    """Payroll use cases: employees, hours, payroll runs and stubs."""

    def __init__(self, repository: PayrollRepository) -> None:
        """Receive the repository from outside, so tests can pass an in-memory one."""
        self.repository = repository

    # ---------- Employees ----------

    def add_employee(self, name: str, pay_type: str, rate_cents: int) -> Employee:
        """Validate and save a new active employee."""
        # Name: trimmed, required, at most 100 characters
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationError("Name is required")
        if len(cleaned_name) > MAX_NAME_LENGTH:
            raise ValidationError(f"Name must be at most {MAX_NAME_LENGTH} characters")

        # Pay type: must be one of the PayType values
        try:
            parsed_pay_type = PayType(pay_type.strip().lower())
        except ValueError as error:
            allowed_values = ", ".join(member.value for member in PayType)
            raise ValidationError(
                f"Invalid pay type '{pay_type}': must be one of {allowed_values}"
            ) from error

        # Rate: a whole number of cents above 0 (bool is a subclass of int, so exclude it)
        if isinstance(rate_cents, bool) or not isinstance(rate_cents, int) or rate_cents <= 0:
            raise ValidationError("Rate must be a whole number of cents greater than 0")

        new_employee = Employee(
            name=cleaned_name,
            pay_type=parsed_pay_type,
            rate_cents=rate_cents,
        )
        return self.repository.add_employee(new_employee)

    def list_employees(self) -> list[Employee]:
        """Return every employee, ordered by id."""
        return self.repository.list_employees()

    def deactivate_employee(self, employee_id: int) -> None:
        """Mark an employee inactive. Already inactive is not an error."""
        if not self.repository.deactivate_employee(employee_id):
            raise NotFoundError(f"No employee with id {employee_id}")

    # ---------- Hours ----------

    def record_hours(self, employee_id: int, period_start: str, hours: str) -> Timesheet:
        """Validate and save hours for an hourly employee for one period.

        Raises PayrollAlreadyRunError if the period is already paid, NotFoundError if
        the employee doesn't exist, and ValidationError for bad input or a salaried employee.
        """
        period_date = self._parse_period_start(period_start)

        # Hours for an already-paid period would never be paid, so block them
        if self.repository.payroll_has_run(period_date):
            raise PayrollAlreadyRunError(
                f"Payroll has already been run for period {period_date.isoformat()}; "
                "hours can't be added"
            )

        employee = self._get_employee_or_raise(employee_id)
        if employee.pay_type is not PayType.HOURLY:
            raise ValidationError("Hours can only be recorded for hourly employees")

        quarter_hours = self._parse_quarter_hours(hours)

        new_timesheet = Timesheet(
            employee_id=employee_id,
            period_start=period_date,
            quarter_hours=quarter_hours,
        )
        return self.repository.add_timesheet(new_timesheet)

    # ---------- Payroll ----------

    def run_payroll(self, period_start: str) -> PayrollRunResult:
        """Pay every active employee for the period and save all stubs in one transaction.

        Inactive employees and hourly employees with no hours are skipped and reported.
        """
        period_date = self._parse_period_start(period_start)

        # Friendly early check; the UNIQUE constraint on payroll_runs is the real guarantee
        if self.repository.payroll_has_run(period_date):
            raise PayrollAlreadyRunError(
                f"Payroll has already been run for period {period_date.isoformat()}"
            )

        stubs_to_save: list[PayStub] = []
        skipped_employees: list[SkippedEmployee] = []

        for employee in self.repository.list_employees():
            # Skip inactive employees
            if not employee.is_active:
                skipped_employees.append(
                    SkippedEmployee(employee.id, employee.name, "inactive")
                )
                continue

            # Hourly: needs a timesheet for this period
            if employee.pay_type is PayType.HOURLY:
                timesheet = self.repository.get_timesheet(employee.id, period_date)
                if timesheet is None:
                    skipped_employees.append(
                        SkippedEmployee(employee.id, employee.name, "no hours recorded")
                    )
                    continue

                hourly_result = calculate_hourly_pay(employee.rate_cents, timesheet.quarter_hours)
                regular_quarter_hours = hourly_result.regular_quarter_hours
                overtime_quarter_hours = hourly_result.overtime_quarter_hours
                gross_cents = hourly_result.gross_cents

            # Salaried: annual salary / 26, no hours
            else:
                regular_quarter_hours = 0
                overtime_quarter_hours = 0
                gross_cents = calculate_salaried_pay(employee.rate_cents)

            # Snapshot pay type and rate so the stub never changes later
            stubs_to_save.append(
                PayStub(
                    employee_id=employee.id,
                    period_start=period_date,
                    pay_type=employee.pay_type,
                    rate_cents=employee.rate_cents,
                    regular_quarter_hours=regular_quarter_hours,
                    overtime_quarter_hours=overtime_quarter_hours,
                    gross_cents=gross_cents,
                )
            )

        # One call, one transaction, even with zero stubs, so the run itself is recorded
        saved_stubs = self.repository.save_payroll_run(period_date, stubs_to_save)
        return PayrollRunResult(stubs=saved_stubs, skipped=skipped_employees)

    def list_stubs(self, period_start: str) -> list[PayStub]:
        """Return every pay stub for the period, ordered by employee id."""
        period_date = self._parse_period_start(period_start)
        return self.repository.list_stubs(period_date)

    # ---------- Private helpers ----------

    def _get_employee_or_raise(self, employee_id: int) -> Employee:
        """Return the employee, or raise NotFoundError if there isn't one."""
        employee = self.repository.get_employee(employee_id)
        if employee is None:
            raise NotFoundError(f"No employee with id {employee_id}")
        return employee

    @staticmethod
    def _parse_period_start(period_start: str) -> date:
        """Turn 'YYYY-MM-DD' text into a date, or raise ValidationError."""
        cleaned_text = period_start.strip()
        try:
            parsed_date = date.fromisoformat(cleaned_text)
        except ValueError as error:
            raise ValidationError(
                f"Invalid period start '{period_start}': use a real date as YYYY-MM-DD"
            ) from error

        # fromisoformat also accepts forms like '20260105'; only allow YYYY-MM-DD
        if parsed_date.isoformat() != cleaned_text:
            raise ValidationError(
                f"Invalid period start '{period_start}': use a real date as YYYY-MM-DD"
            )
        return parsed_date

    @staticmethod
    def _parse_quarter_hours(hours: str) -> int:
        """Turn hours text like '7.5' into integer quarter-hours (30), or raise ValidationError.

        Uses Decimal, never float, so '7.3' is seen as exactly 7.3 and rejected.
        """
        # Parse as an exact decimal
        try:
            parsed_hours = Decimal(hours.strip())
        except InvalidOperation as error:
            raise ValidationError(f"Invalid hours '{hours}': enter a number like 7.5") from error
        if not parsed_hours.is_finite():
            raise ValidationError(f"Invalid hours '{hours}': enter a number like 7.5")

        # Range: more than 0, at most 100
        if parsed_hours <= 0 or parsed_hours > MAX_HOURS_PER_PERIOD:
            raise ValidationError(
                f"Hours must be more than 0 and at most {MAX_HOURS_PER_PERIOD}, got {hours}"
            )

        # Quarter-hour steps: hours x 4 must be a whole number
        quarter_hours = parsed_hours * QUARTER_HOURS_PER_HOUR
        if quarter_hours != quarter_hours.to_integral_value():
            raise ValidationError(
                f"Hours must be in quarter-hour steps (e.g. 7.25, 7.5, 7.75), got {hours}"
            )
        return int(quarter_hours)