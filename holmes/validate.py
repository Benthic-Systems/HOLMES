"""Validation entry points for HOLMES.

Two layers:

1. Config validation (``validate_config``): structural checks and the
   offline-only consent gate. Any problem stops the run.
2. The predeclared static gate V1..V8 (``run_gate``): reproduces ground truth
   from the cited frozen sources with zero divergence or FAILS. A FAIL means
   STOP - no ranking is published from a failed gate.

Neither layer touches a device: no VM, adb, guest or game action.
"""

from .config import validate_config
from .gate import (
    GATE_CONSTANTS,
    constants_canonical_json,
    gate_constants_sha256,
    run_gate,
)

__all__ = [
    "validate_config",
    "run_gate",
    "GATE_CONSTANTS",
    "constants_canonical_json",
    "gate_constants_sha256",
]
