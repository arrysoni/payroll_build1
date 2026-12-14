"""Command-line interface for the payroll app.

This file only parses arguments, calls PayrollService and prints results.
It holds no business rules. Expected errors (PayrollError) are caught once here.
"""

import argparse
import sys
from collections.abc import Callable

from app.exceptions import PayrollError
from app.models import Employee, PayStub, PayType
from app.repository import PayrollRepository
from app.service import PayrollService, SkippedEmployee

DEFAULT_DB_PATH = "payroll.db"


# ---------- Formatting helpers (integer math only, no floats) ----------


def format_cents(cents: int) -> str:
    """Format integer cents as dollars, e.g. 209375 -> '$2,093.75'."""
    dollars, remaining_cents = divmod(cents, 100)
    return f"${dollars:,}.{remaining_cents:02d}"


def format_quarter_hours(quarter_hours: int) -> str:
    """Format integer quarter-hours as hours, e.g. 330 -> '82.50'."""
    whole_hours, leftover_quarters = divmod(quarter_hours, 4)
    hundredths = leftover_quarters * 25  # each quarter-hour is 0.25 h
    return f"{whole_hours}.{hundredths:02d}"


def format_employee_line(employee: Employee) -> str:
    """One line describing an employee."""
    rate_unit = "hour" if employee.pay_type is PayType.HOURLY else "year"
    status = "active" if employee.is_active else "inactive"
    return (
        f"{employee.id}: {employee.name} | {employee.pay_type.value} | "
        f"{format_cents(employee.rate_cents)}/{rate_unit} | {status}"
    )


def format_stub_line(stub: PayStub) -> str:
    """One line describing a pay stub."""
    return (
        f"Employee {stub.employee_id}: "
        f"regular {format_quarter_hours(stub.regular_quarter_hours)} h, "
        f"overtime {format_quarter_hours(stub.overtime_quarter_hours)} h, "
        f"gross {format_cents(stub.gross_cents)}"
    )


def format_skipped_line(skipped: SkippedEmployee) -> str:
    """One line describing a skipped employee."""
    return f"  Employee {skipped.employee_id} ({skipped.name}): {skipped.reason}"


# ---------- Command handlers ----------


def handle_add_employee(service: PayrollService, args: argparse.Namespace) -> None:
    """Add an employee and print its new id."""
    employee = service.add_employee(args.name, args.pay_type, args.rate_cents)
    print(f"Added employee {employee.id}")


def handle_list_employees(service: PayrollService, args: argparse.Namespace) -> None:
    """Print every employee, or a message if there are none."""
    employees = service.list_employees()
    if not employees:
        print("No employees.")
        return
    for employee in employees:
        print(format_employee_line(employee))


def handle_deactivate_employee(service: PayrollService, args: argparse.Namespace) -> None:
    """Mark an employee inactive."""
    service.deactivate_employee(args.employee_id)
    print(f"Employee {args.employee_id} is inactive")


def handle_record_hours(service: PayrollService, args: argparse.Namespace) -> None:
    """Record hours for an hourly employee for one period."""
    timesheet = service.record_hours(
        args.employee_id, args.period_start, args.hours)
    print(
        f"Recorded {format_quarter_hours(timesheet.quarter_hours)} h for employee "
        f"{timesheet.employee_id}, period {timesheet.period_start.isoformat()}"
    )


def handle_run_payroll(service: PayrollService, args: argparse.Namespace) -> None:
    """Run payroll for a period and print stubs, total gross and skipped employees."""
    result = service.run_payroll(args.period_start)

    # Stubs
    if not result.stubs:
        print("No pay stubs created.")
    for stub in result.stubs:
        print(format_stub_line(stub))

    # Total
    total_gross_cents = sum(stub.gross_cents for stub in result.stubs)
    print(f"Total gross: {format_cents(total_gross_cents)}")

    # Skipped
    if not result.skipped:
        print("Skipped: none")
        return
    print("Skipped:")
    for skipped in result.skipped:
        print(format_skipped_line(skipped))


def handle_list_stubs(service: PayrollService, args: argparse.Namespace) -> None:
    """Print every stub for a period, or a message if there are none."""
    stubs = service.list_stubs(args.period_start)
    if not stubs:
        print(f"No pay stubs for {args.period_start}.")
        return
    for stub in stubs:
        print(format_stub_line(stub))


# Maps each subcommand name to the function that runs it
COMMAND_HANDLERS: dict[str, Callable[[PayrollService, argparse.Namespace], None]] = {
    "add-employee": handle_add_employee,
    "list-employees": handle_list_employees,
    "deactivate-employee": handle_deactivate_employee,
    "record-hours": handle_record_hours,
    "run-payroll": handle_run_payroll,
    "list-stubs": handle_list_stubs,
}


# ---------- Argument parsing ----------


def build_parser() -> argparse.ArgumentParser:
    """Define the global --db option and every subcommand with its arguments."""
    parser = argparse.ArgumentParser(description="Payroll pay run CLI")
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"SQLite database file (default: {DEFAULT_DB_PATH})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_employee_parser = subparsers.add_parser(
        "add-employee", help="Add an employee")
    add_employee_parser.add_argument("--name", required=True)
    add_employee_parser.add_argument(
        "--pay-type", required=True, help="hourly or salaried")
    add_employee_parser.add_argument(
        "--rate-cents", required=True, type=int,
        help="cents per hour (hourly) or cents per year (salaried)",
    )

    subparsers.add_parser("list-employees", help="List all employees")

    deactivate_parser = subparsers.add_parser(
        "deactivate-employee", help="Mark an employee inactive")
    deactivate_parser.add_argument("--employee-id", required=True, type=int)

    record_hours_parser = subparsers.add_parser(
        "record-hours", help="Record hours for an hourly employee")
    record_hours_parser.add_argument("--employee-id", required=True, type=int)
    record_hours_parser.add_argument(
        "--period-start", required=True, help="YYYY-MM-DD")
    # Kept as text so the service parses it exactly with Decimal
    record_hours_parser.add_argument(
        "--hours", required=True, help="quarter-hour steps, e.g. 7.5")

    run_payroll_parser = subparsers.add_parser(
        "run-payroll", help="Run payroll for a period")
    run_payroll_parser.add_argument(
        "--period-start", required=True, help="YYYY-MM-DD")

    list_stubs_parser = subparsers.add_parser(
        "list-stubs", help="List pay stubs for a period")
    list_stubs_parser.add_argument(
        "--period-start", required=True, help="YYYY-MM-DD")

    return parser


# ---------- Entry point ----------


def main(argv: list[str] | None = None) -> None:
    """Parse arguments, build the service, run one command and print the result."""
    args = build_parser().parse_args(argv)

    # The only place objects are built: the service gets its repository injected
    repository = PayrollRepository(args.db)
    service = PayrollService(repository)

    try:
        COMMAND_HANDLERS[args.command](service, args)
    except PayrollError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    finally:
        repository.close()


if __name__ == "__main__":
    main()
