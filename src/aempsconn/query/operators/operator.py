"""Operator sets of each parameter type."""

from datetime import date
from typing import ClassVar, Generic

from aempsconn._validation import Encoder, fecha_ddmmyyyy, flag01, positive_int
from aempsconn.query.operators.base_operator import Contains, Equals, R, StartsWith

__all__ = ["Bool", "Date", "Integer", "Text"]


class Text(
    Equals[str, R],
    Contains[str, R],
    StartsWith[str, R],
    Generic[R],
):
    """A text parameter: ``equals``, ``contains`` and ``startswith``."""


class Bool(
    Equals[bool, R],
    Generic[R],
):
    """A 0/1 flag: ``equals(True)`` sends ``1`` and ``equals(False)`` sends ``0``."""

    encoder: ClassVar[Encoder] = flag01()


class Integer(
    Equals[int, R],
    Generic[R],
):
    """An integer parameter (>= 1 unless the parameter accepts other values)."""

    encoder: ClassVar[Encoder] = positive_int()


class Date(
    Equals[str | date, R],
    Generic[R],
):
    """A date parameter: a ``dd/mm/yyyy`` string, a ``date`` or a ``datetime``."""

    encoder: ClassVar[Encoder] = fecha_ddmmyyyy()
