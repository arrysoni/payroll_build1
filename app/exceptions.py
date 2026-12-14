"""Custom exceptions for the payroll CLI.

The CLI catches PayrollError once, so every expected failure
gets a clean message instead of a stack trace.
"""


class PayrollError(Exception):
    """Base class for every expected payroll error; the CLI catches this once."""


class ValidationError(PayrollError):
    """Raised when user input is invalid, e.g. 7.3 hours, an empty name or a bad date."""


class NotFoundError(PayrollError):
    """Raised when a requested record doesn't exist, e.g. no employee with that ID."""


class PayrollAlreadyRunError(PayrollError):
    """Raised when payroll has already been run for the given period."""