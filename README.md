# Payroll Pay Run

A command-line app that manages employees and runs payroll for a pay period. It calculates gross pay for hourly and salaried employees, saves a pay stub for each, and stores everything in SQLite.

## Requirements
- Python 3.12+ (built with 3.14)
- pytest (for tests)

## Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run
Run every command from the project root.

```bash
# Add employees (rate is in cents: cents per hour for hourly, cents per year for salaried)
python3 -m app.main add-employee --name "Priya Shah" --pay-type hourly --rate-cents 2500
python3 -m app.main add-employee --name "Sam Lee" --pay-type salaried --rate-cents 7800000

# List employees (shows each employee's ID)
python3 -m app.main list-employees

# Record hours for an hourly employee (by ID) for a period starting on a date
python3 -m app.main record-hours --employee-id 1 --period-start 2026-01-05 --hours 82.5

# Mark an employee inactive (they are skipped in future payroll runs)
python3 -m app.main deactivate-employee --employee-id 2

# Run payroll for a period, then list the stubs
python3 -m app.main run-payroll --period-start 2026-01-05
python3 -m app.main list-stubs --period-start 2026-01-05
```

Errors:
- Invalid input or a rule being broken (e.g. 7.3 hours, payroll already run) prints `Error: <message>` and exits with code **1**.
- A missing or wrongly typed argument (e.g. `--rate-cents 25.00`) is caught by argparse before the app runs; it prints usage and exits with code **2**.

The database file defaults to `payroll.db`. To use another file, put `--db` **before** the command:
```bash
python3 -m app.main --db other.db list-employees
```

## How to test
```bash
python3 -m pytest -v
```
Tests use an in-memory SQLite database (`:memory:`), so each test starts clean and never touches the real database file.

## Project structure
```
app/
  models.py          # Employee, PayStub, PayType
  exceptions.py      # PayrollError -> ValidationError, NotFoundError
  repository.py      # all SQLite access (parameterized queries, transactions)
  pay_calculator.py  # gross pay rules for hourly and salaried employees
  service.py         # business rules and validation
  main.py            # argparse CLI
tests/
  test_pay_calculator.py
  test_repository.py
  test_service.py
```

## Assumptions
1. Each employee gets a unique ID when added, and that ID is how employees are told apart. Names don't have to be unique (two people can share a name), so `record-hours` and pay stubs refer to employees by ID, not name.
2. Hours are entered in quarter-hour steps (7.25, 7.5, 7.75). Anything else (e.g. 7.3), 0, or more than 100 is rejected.
3. Hours can be recorded once per employee per period. Recording again for the same employee and period is rejected. Hours can't be recorded for a period whose payroll has already run, because they would never be paid. Hours can still be recorded for inactive employees; they are kept but skipped at run time.
4. Hourly employees with no hours recorded for a period are skipped (they may be on unpaid leave) and listed in the run output with the reason "no hours recorded".
5. Inactive employees are skipped and listed in the run output with the reason "inactive". `deactivate-employee` marks an employee inactive; an unknown ID is an error, and deactivating someone who is already inactive does nothing (no error), so running the command twice is safe. Reactivating is out of scope.
6. Pay periods can start on any valid date (YYYY-MM-DD). Invalid dates like 2026-02-30 are rejected. Overlapping periods are out of scope.
7. Changing an employee's pay type or rate is out of scope.
8. CLI only, no API.

## Design decisions
1. **Employee IDs are assigned by the database** (`id INTEGER PRIMARY KEY`), so they're always unique and never reused. Hours and pay stubs reference employees by this ID (`employee_id`).
2. **Hours are stored as integer quarter-hours** (7.25 h → 29), so all math is exact. No floats anywhere in hours or money. Input is parsed with `Decimal` and checked to be a quarter step before converting.
3. **Money is stored as integer cents.**
4. **Pay rules:**
   - Hourly: the first 80 hours at the normal rate; hours over 80 at 1.5×.
   - Salaried: annual salary ÷ 26.
5. **Rounding:** the full amount is calculated exactly first, then rounded once to the nearest cent; exactly half a cent rounds up. The same rule applies to hourly and salaried pay. Python's `round()` is not used, because it rounds halves to the nearest even number (`round(2.5) == 2`).
6. **Pay stubs are snapshots:** each stub stores the pay type, rate, regular and overtime hours, and gross pay at the time of the run, so past stubs never change if an employee's rate changes later.
7. **A payroll run is all-or-nothing:** all stubs for a run are saved in one database transaction. If anything fails, nothing is saved.
8. **Payroll can't run twice for a period:** every run inserts one row into `payroll_runs`, whose `period_start` is UNIQUE. This blocks a second run even if the first run skipped everyone (in which case no stubs exist to check). The service checks first and gives a clear error; the UNIQUE constraint is the real guarantee and also covers two runs at the same moment. The run row and all its stubs are saved in one transaction.
9. **Database errors are translated in the repository:** a duplicate run (`sqlite3.IntegrityError`) becomes `PayrollAlreadyRunError`, and a duplicate timesheet becomes `ValidationError`, so the CLI's single `except PayrollError` catches them. Dates, pay types and booleans are converted to and from text/integers inside the repository, so the service only ever sees models. Foreign keys are enforced with `PRAGMA foreign_keys = ON`.
10. **Layers:** the CLI only reads input and prints output; the service holds the business rules; the repository is the only code that talks to SQLite. The service receives its repository as an argument (dependency injection), so tests can pass an in-memory database.
11. **Patterns:** Repository (storage behind one class). *[Add Strategy / registry for pay types here only if you used it, and why.]*

## Data model
```
employees
  id            INTEGER PRIMARY KEY
  name          TEXT     NOT NULL
  pay_type      TEXT     NOT NULL   -- 'hourly' or 'salaried'
  rate_cents    INTEGER  NOT NULL   -- > 0; per hour or per year
  is_active     INTEGER  NOT NULL   -- 1 or 0

timesheets
  id             INTEGER PRIMARY KEY
  employee_id    INTEGER NOT NULL REFERENCES employees(id)
  period_start   TEXT    NOT NULL   -- YYYY-MM-DD
  quarter_hours  INTEGER NOT NULL   -- 1 to 400 (0.25 h to 100 h)
  UNIQUE (employee_id, period_start)

payroll_runs
  id            INTEGER PRIMARY KEY
  period_start  TEXT    NOT NULL UNIQUE   -- one run per period

pay_stubs
  id                      INTEGER PRIMARY KEY
  employee_id             INTEGER NOT NULL REFERENCES employees(id)
  period_start            TEXT    NOT NULL
  pay_type                TEXT    NOT NULL   -- snapshot
  rate_cents              INTEGER NOT NULL   -- snapshot
  regular_quarter_hours   INTEGER NOT NULL   -- 0 for salaried
  overtime_quarter_hours  INTEGER NOT NULL   -- 0 for salaried
  gross_cents             INTEGER NOT NULL
  UNIQUE (employee_id, period_start)
```

## Testing approach
- Pay math, including boundaries: 79.75, 80 and 80.25 hours; 100 and 100.25 hours; a case that lands exactly on half a cent (hourly and salaried) to prove half-up rounding.
- Validation: names, rates, hours (7.3, 0, 100.25), invalid dates, hourly-only `record-hours`.
- Payroll runs: inactive and no-hours employees are skipped and reported; running twice fails; a run that fails partway saves zero stubs.
- Each test uses a fresh in-memory database.

## Tradeoffs
- **SQLite** is a single file with no server: simple for a CLI, but not built for many users writing at once. Because SQL access is behind the repository, moving to Postgres would only change the repository.
- **Integer quarter-hours and cents** keep math exact but need converting for display.
- **Snapshotting the rate on each stub** stores some data twice, in exchange for history that never changes.
- **Recording hours checks "payroll already run" and then inserts, in two steps.** A payroll run landing between them could still let hours in. That's acceptable for a single-user CLI; a proper fix would check and insert in the same transaction.
- **Skipping no-hours employees** keeps payroll moving for everyone else, but someone has to read the skipped list.

## Next steps
- Tax withholding from an external tax service (an interface, a fake in tests, and handling the service being down).
- A command to reactivate employees.
- Commands to change pay type or rate, with rate history.
- Validation for overlapping pay periods.
- A REST API in front of the same service layer.

## How I used AI
*[Fill in: which tool, what you asked it for, what it got wrong, and how you caught it.]*