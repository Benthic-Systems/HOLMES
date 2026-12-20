"""Declared error types for HOLMES.

``InputError`` marks EXPECTED user-input problems: malformed config or roster
files, ambiguous references, invalid declared values. The CLI reports these
as one concise stderr line with a nonzero exit code.

It subclasses ``ValueError`` so existing callers that catch ValueError keep
working, but the CLI catches ``InputError`` specifically: a plain ValueError
from a programming bug keeps its traceback.
"""


class InputError(ValueError):
    """Expected invalid input, reported at the CLI boundary instead of a crash."""
