"""Exam item selection (pure core).

Dependency rule (MT-D22): this package imports no I/O module.
"""

from mt.selector.select import InvalidPinError, SelectionError, UnfillableSlotError, select

__all__ = ["InvalidPinError", "SelectionError", "UnfillableSlotError", "select"]
