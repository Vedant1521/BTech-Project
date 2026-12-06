"""Independent Python 3 exhaustive reference enumerator for M06.

This package intentionally contains zero DPOR, dependency-predicate, or
pruning logic so it serves as an independent ground-truth oracle.
"""

from .engine import (
    EnumerationResult,
    ScheduleRecord,
    StepRecord,
    TerminalReason,
    ViolationSignature,
    enumerate_workflow,
)

__all__ = [
    "EnumerationResult",
    "ScheduleRecord",
    "StepRecord",
    "TerminalReason",
    "ViolationSignature",
    "enumerate_workflow",
]
