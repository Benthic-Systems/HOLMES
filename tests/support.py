"""Shared test support: frozen-data gating and STRICT verification mode.

By default a test that needs the external frozen Atlas snapshot is SKIPPED
when the snapshot is not available on this host, so the suite can report
"OK (skipped=N)" on a machine that never executed the V1..V8 gate. That is
convenient for development but unsafe for verification.

Set ``HOLMES_STRICT=1`` to turn those skips into FAILURES: every test that
would have been skipped for missing frozen data fails loudly instead, with
the reason and the remedy. Environmental skips that are not about frozen
data (for example real-symlink tests when the host cannot create symlinks)
are not affected.

This module is test support only: it never changes production behavior and
never unblocks Phase 2.
"""

import os
import unittest

STRICT_ENV = "HOLMES_STRICT"
_TRUTHY = ("1", "true", "yes", "on")


def strict_mode():
    """True when strict verification mode is requested (HOLMES_STRICT=1)."""
    return os.environ.get(STRICT_ENV, "").strip().lower() in _TRUTHY


def _strict_message(reason):
    return (
        "strict mode (%s=1): required test data is not available: %s. "
        "Point HOLMES_CONFIG at a config with the frozen Atlas snapshot, or "
        "unset %s to allow skips." % (STRICT_ENV, reason, STRICT_ENV)
    )


def requires_frozen_data(available, reason):
    """Decorate a test class or function that needs the frozen Atlas data.

    ``available`` is the availability decision (computed at import time by
    the caller). ``reason`` is the skip message used when data is missing.

    - data available: the test runs unchanged;
    - data missing, default mode: the test is skipped with ``reason``;
    - data missing, strict mode: the test FAILS with a clear message.

    In strict mode a decorated class is not skipped: a ``setUp`` that fails
    is injected so every test in the class reports a failure instead of a
    skip. A ``setUp`` the class already defines (or inherits) is PRESERVED:
    it runs first, then the strict failure is raised, so its behaviour and
    side effects are unchanged. A ``SkipTest`` raised by the preserved
    ``setUp`` is converted into the strict failure, carrying the original
    skip reason - strict mode never passes by skipping. Any other exception
    propagates unchanged.
    """

    def decorate(obj):
        if available:
            return obj
        if not strict_mode():
            return unittest.skip(reason)(obj)
        if isinstance(obj, type):
            original_setup = getattr(obj, "setUp", None)

            def setUp(self):
                if original_setup is not None:
                    try:
                        original_setup(self)
                    except unittest.SkipTest as exc:
                        self.fail(
                            "%s (the preserved setUp skipped: %s)"
                            % (_strict_message(reason), exc)
                        )
                self.fail(_strict_message(reason))

            obj.setUp = setUp
            return obj

        def strict_failure(*args, **kwargs):
            raise AssertionError(_strict_message(reason))

        strict_failure.__name__ = getattr(obj, "__name__", "required_data")
        strict_failure.__doc__ = getattr(obj, "__doc__", None)
        return strict_failure

    return decorate
