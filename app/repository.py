"""SQLite storage for the payroll CLI.

This is the only module that talks to the database. It takes and returns
models only, and does every conversion between Python types and SQLite here:
date <-> ISO text, PayType <-> its value, bool <-> 1/0.
No business rules: no pay math and no input validation.
"""

import sqlite3
from dataclasses import replace
from datetime import date

from app.exceptions import PayrollAlreadyRunError, ValidationError
from app.models import Employee, PayStub, PayType, Timesheet

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS employees (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    pay_type    TEXT    NOT NULL,
    rate_cents  INTEGER NOT NULL,
    is_active   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS timesheets (
    id             INTEGER PRIMARY KEY,
    employee_id    INTEGER NOT NULL REFERENCES employees(id),
    period_start   TEXT    NOT NULL,
    quarter_hours  INTEGER NOT NULL,
    UNIQUE (employee_id, period_start)
);

CREATE TABLE IF NOT EXISTS payroll_runs (
    id            INTEGER PRIMARY KEY,
    period_start  TEXT    NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS pay_stubs (
    id                      INTEGER PRIMARY KEY,
    employee_id             INTEGER NOT NULL REFERENCES employees(id),
    period_start            TEXT    NOT NULL,
    pay_type                TEXT    NOT NULL,
    rate_cents              INTEGER NOT NULL,
    regular_quarter_hours   INTEGER NOT NULL,
    overtime_quarter_hours  INTEGER NOT NULL,
    gross_cents             INTEGER NOT NULL,
    UNIQUE (employee_id, period_start)
);
"""


class PayrollRepository:
    """Stores and loads employees, timesheets, payroll runs and pay stubs."""

    def __init__(self, db_path: str) -> None:
        """Open one connection, turn on foreign keys and create tables if missing.

        One connection is kept for the object's lifetime, because every new
        connection to ":memory:" would be a fresh, empty database.
        """
        self.connection = sqlite3.connect(db_path)
        self.connection.row_factory = sqlite3.Row  # rows readable by column name
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(SCHEMA_SQL)

    def close(self) -> None:
        """Close the database connection."""
        self.connection.close()

    # ---------- Employees ----------

    def add_employee(self, employee: Employee) -> Employee:
        """Save a new employee and return a copy with its database id."""
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO employees (name, pay_type, rate_cents, is_active) "
                "VALUES (?, ?, ?, ?)",
                (
                    employee.name,
                    employee.pay_type.value,
                    employee.rate_cents,
                    int(employee.is_active),
                ),
            )
        return replace(employee, id=cursor.lastrowid)

    def get_employee(self, employee_id: int) -> Employee | None:
        """Return the employee with this id, or None if there isn't one."""
        row = self.connection.execute(
            "SELECT id, name, pay_type, rate_cents, is_active FROM employees WHERE id = ?",
            (employee_id,),
        ).fetchone()
        return _row_to_employee(row) if row is not None else None

    def list_employees(self) -> list[Employee]:
        """Return every employee, ordered by id."""
        rows = self.connection.execute(
            "SELECT id, name, pay_type, rate_cents, is_active FROM employees ORDER BY id"
        ).fetchall()
        return [_row_to_employee(row) for row in rows]

    def deactivate_employee(self, employee_id: int) -> bool:
        """Mark an employee inactive. Return True if a row matched, False if no such employee."""
        with self.connection:
            cursor = self.connection.execute(
                "UPDATE employees SET is_active = 0 WHERE id = ?",
                (employee_id,),
            )
        return cursor.rowcount > 0

    # ---------- Timesheets ----------

    def add_timesheet(self, timesheet: Timesheet) -> Timesheet:
        """Save hours for one employee and period, and return a copy with its id.

        Raises ValidationError if hours are already recorded for that employee and period.
        """
        try:
            with self.connection:
                cursor = self.connection.execute(
                    "INSERT INTO timesheets (employee_id, period_start, quarter_hours) "
                    "VALUES (?, ?, ?)",
                    (
                        timesheet.employee_id,
                        timesheet.period_start.isoformat(),
                        timesheet.quarter_hours,
                    ),
                )
        except sqlite3.IntegrityError as error:
            # Only a duplicate is the user's mistake; anything else is a real bug, so let it through
            if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            raise ValidationError(
                "Hours already recorded for this employee and period"
            ) from error
        return replace(timesheet, id=cursor.lastrowid)

    def get_timesheet(self, employee_id: int, period_start: date) -> Timesheet | None:
        """Return the timesheet for this employee and period, or None if there isn't one."""
        row = self.connection.execute(
            "SELECT id, employee_id, period_start, quarter_hours FROM timesheets "
            "WHERE employee_id = ? AND period_start = ?",
            (employee_id, period_start.isoformat()),
        ).fetchone()
        return _row_to_timesheet(row) if row is not None else None

    # ---------- Payroll runs and pay stubs ----------

    def payroll_has_run(self, period_start: date) -> bool:
        """Return True if payroll has already been run for this period."""
        row = self.connection.execute(
            "SELECT 1 FROM payroll_runs WHERE period_start = ?",
            (period_start.isoformat(),),
        ).fetchone()
        return row is not None

    def save_payroll_run(self, period_start: date, stubs: list[PayStub]) -> list[PayStub]:
        """Save the run record and every stub in one transaction, and return the stubs with ids.

        All-or-nothing: if any insert fails, nothing is saved.
        Raises PayrollAlreadyRunError if a unique constraint is hit.
        """
        saved_stubs: list[PayStub] = []
        try:
            # One transaction: commits if every insert succeeds, rolls back all of them if any fails
            with self.connection:
                self.connection.execute(
                    "INSERT INTO payroll_runs (period_start) VALUES (?)",
                    (period_start.isoformat(),),
                )
                for stub in stubs:
                    cursor = self.connection.execute(
                        "INSERT INTO pay_stubs (employee_id, period_start, pay_type, rate_cents, "
                        "regular_quarter_hours, overtime_quarter_hours, gross_cents) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            stub.employee_id,
                            stub.period_start.isoformat(),
                            stub.pay_type.value,
                            stub.rate_cents,
                            stub.regular_quarter_hours,
                            stub.overtime_quarter_hours,
                            stub.gross_cents,
                        ),
                    )
                    saved_stubs.append(replace(stub, id=cursor.lastrowid))
        except sqlite3.IntegrityError as error:
            # Only a duplicate run is expected; anything else is a real bug, so let it through
            if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            raise PayrollAlreadyRunError(
                f"Payroll has already been run for period {period_start.isoformat()}"
            ) from error
        return saved_stubs

    def list_stubs(self, period_start: date) -> list[PayStub]:
        """Return every pay stub for this period, ordered by employee id."""
        rows = self.connection.execute(
            "SELECT id, employee_id, period_start, pay_type, rate_cents, "
            "regular_quarter_hours, overtime_quarter_hours, gross_cents "
            "FROM pay_stubs WHERE period_start = ? ORDER BY employee_id",
            (period_start.isoformat(),),
        ).fetchall()
        return [_row_to_pay_stub(row) for row in rows]


# ---------- Row -> model conversions ----------


def _row_to_employee(row: sqlite3.Row) -> Employee:
    """Turn an employees row into an Employee."""
    return Employee(
        id=row["id"],
        name=row["name"],
        pay_type=PayType(row["pay_type"]),
        rate_cents=row["rate_cents"],
        is_active=bool(row["is_active"]),
    )


def _row_to_timesheet(row: sqlite3.Row) -> Timesheet:
    """Turn a timesheets row into a Timesheet."""
    return Timesheet(
        id=row["id"],
        employee_id=row["employee_id"],
        period_start=date.fromisoformat(row["period_start"]),
        quarter_hours=row["quarter_hours"],
    )


def _row_to_pay_stub(row: sqlite3.Row) -> PayStub:
    """Turn a pay_stubs row into a PayStub."""
    return PayStub(
        id=row["id"],
        employee_id=row["employee_id"],
        period_start=date.fromisoformat(row["period_start"]),
        pay_type=PayType(row["pay_type"]),
        rate_cents=row["rate_cents"],
        regular_quarter_hours=row["regular_quarter_hours"],
        overtime_quarter_hours=row["overtime_quarter_hours"],
        gross_cents=row["gross_cents"],
    )