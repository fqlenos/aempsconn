"""Validation and encoding of CIMA query parameters.

CIMA silently ignores parameter values it does not understand and then returns
unfiltered results, so every value is checked before a request is sent. Each
builder returns an :class:`Encoder` that validates one value and converts it to
its wire form. :func:`build_params` applies a specification of encoders to the
keyword arguments of a resource method, and the legacy filter objects use the
same encoders, so both query styles send identical requests.

Every failure raises :class:`~aempsconn.exceptions.QueryValidationError` naming
the parameter and the accepted values.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Protocol
from urllib.parse import quote

from aempsconn._dates import MADRID
from aempsconn.exceptions import QueryValidationError

__all__ = [
    "MAX_DIGITS",
    "Encoder",
    "build_params",
    "enum_param",
    "fecha_ddmmyyyy",
    "flag01",
    "flag_only_one",
    "flag_only_zero",
    "ident",
    "invalid",
    "is_long_number",
    "path_segment",
    "positive_int",
    "repeatable",
    "require",
    "section_path",
    "text",
]

_DATE_FORMAT = "%d/%m/%Y"
_DATE_PATTERN = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")
_SECTION_PATTERN = re.compile(r"[0-9]+(\.[0-9]+){0,2}")
_PATH_FORBIDDEN = frozenset("/?#\\")
_PATH_ACCEPTED = "non-empty text without whitespace, '/', '\\', '?' or '#'"
_REPR_LIMIT = 60
MAX_DIGITS = 18
"""Most digits accepted in a numeric parameter; SNOMED CT identifiers have at most 18."""
_LARGEST: int = 10**MAX_DIGITS


class Encoder(Protocol):
    """Validates one parameter value and returns its wire values.

    An empty tuple means that the parameter is not sent. Most encoders return
    one value; repeatable parameters return one value per item.
    """

    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        """Validate ``value`` for parameter ``name`` and encode it.

        Raises:
            QueryValidationError: If the value is not accepted.
        """
        ...


def is_long_number(value: int | str) -> bool:
    """Whether an ``int`` or a digit string has more than :data:`MAX_DIGITS` significant digits.

    It never converts the value, so very long values (which ``int()`` and
    ``str()`` refuse beyond 4300 digits) are detected safely.
    """
    if isinstance(value, int):
        return abs(value) >= _LARGEST
    return len(value.lstrip("0")) > MAX_DIGITS


def _shown(value: object) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and is_long_number(value):
        return f"an integer of more than {MAX_DIGITS} digits"
    shown = repr(value)
    if len(shown) > _REPR_LIMIT:
        shown = shown[: _REPR_LIMIT - 1] + "…"
    return shown


def invalid(name: str, value: object, accepted: str) -> QueryValidationError:
    """Build the error for an invalid ``value`` of parameter ``name``.

    Args:
        name: The CIMA parameter name.
        value: The rejected value (shown truncated in the message).
        accepted: A description of the accepted values.

    Returns:
        The error, ready to be raised.
    """
    return QueryValidationError(f"invalid value for {name}: {_shown(value)}", parameter=name, accepted=accepted)


def require(name: str, value: object, accepted: str = _PATH_ACCEPTED) -> None:
    """Raise when a required parameter is missing (``None``).

    Args:
        name: The CIMA parameter name.
        value: The given value.
        accepted: A description of the accepted values; by default that of an
            identifier sent in the URL path.

    Raises:
        QueryValidationError: ``"<name> is required"``, if ``value`` is ``None``.
    """
    if value is None:
        raise QueryValidationError(f"{name} is required", parameter=name, accepted=accepted)


def _digits(value: str) -> bool:
    return value.isascii() and value.isdigit()


@dataclass(frozen=True, slots=True)
class _Text:
    no_whitespace: bool

    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        accepted = "non-empty text without whitespace" if self.no_whitespace else "non-empty text"
        if not isinstance(value, str) or not value.strip():
            raise invalid(name, value, accepted)
        if self.no_whitespace and any(char.isspace() for char in value):
            raise invalid(name, value, accepted)
        return (value,)


def text(*, no_whitespace: bool = False) -> Encoder:
    """Return an encoder of free text, sent verbatim.

    The ``*`` wildcard that CIMA accepts in text parameters is passed through.

    Args:
        no_whitespace: Reject any whitespace (identifiers such as ``cn`` or
            ``nregistro``).
    """
    return _Text(no_whitespace)


@dataclass(frozen=True, slots=True)
class _Ident:
    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        accepted = f"an identifier of at most {MAX_DIGITS} digits (int or str)"
        if isinstance(value, bool):
            raise invalid(name, value, accepted)
        if isinstance(value, int):
            if value < 0 or is_long_number(value):
                raise invalid(name, value, accepted)
            return (str(value),)
        if isinstance(value, str) and _digits(value) and len(value) <= MAX_DIGITS:
            return (value,)
        raise invalid(name, value, accepted)


def ident() -> Encoder:
    """Return an encoder of numeric identifiers: a non-negative ``int`` or a digit string."""
    return _Ident()


@dataclass(frozen=True, slots=True)
class _PositiveInt:
    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        accepted = f"an integer >= 1 of at most {MAX_DIGITS} digits"
        if isinstance(value, bool) or not isinstance(value, int | str):
            raise invalid(name, value, accepted)
        if isinstance(value, str) and not _digits(value):
            raise invalid(name, value, accepted)
        if is_long_number(value):
            raise invalid(name, value, accepted)
        number = int(value.lstrip("0") or "0") if isinstance(value, str) else value
        if number < 1:
            raise invalid(name, value, accepted)
        return (str(number),)


def positive_int() -> Encoder:
    """Return an encoder of integers >= 1 (a digit string is also accepted)."""
    return _PositiveInt()


def _as_flag(name: str, value: object, accepted: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise invalid(name, value, accepted)


@dataclass(frozen=True, slots=True)
class _Flag01:
    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        return ("1" if _as_flag(name, value, "True or False (sent as 1 or 0)") else "0",)


def flag01() -> Encoder:
    """Return an encoder of 0/1 flags: ``True`` sends ``1`` and ``False`` sends ``0``."""
    return _Flag01()


@dataclass(frozen=True, slots=True)
class _FlagOnly:
    sent_when: bool

    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        wire = "1" if self.sent_when else "0"
        accepted = f"True or False ({self.sent_when} sends {wire}; otherwise not sent)"
        if _as_flag(name, value, accepted) is self.sent_when:
            return (wire,)
        return ()


def flag_only_one() -> Encoder:
    """Return an encoder of flags documented only with ``1``.

    ``True`` sends ``1``; ``False`` sends nothing.
    """
    return _FlagOnly(sent_when=True)


def flag_only_zero() -> Encoder:
    """Return an encoder of flags documented only with ``0`` (``enuso``).

    ``False`` sends ``0``; ``True`` sends nothing.
    """
    return _FlagOnly(sent_when=False)


@dataclass(frozen=True, slots=True)
class _EnumParam:
    enum: type[Enum]

    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        members = list(self.enum)
        accepted = ", ".join(f"{member.value} ({member.name})" for member in members)
        if isinstance(value, self.enum):
            return (str(value.value),)
        if isinstance(value, bool) or not isinstance(value, int | str):
            raise invalid(name, value, accepted)
        for member in members:
            if member.value == value:
                return (str(member.value),)
        raise invalid(name, value, accepted)


def enum_param(enum: type[Enum]) -> Encoder:
    """Return an encoder of a closed value set.

    A member of ``enum`` or one of its raw values is accepted; the raw value is
    sent.

    Args:
        enum: The enumeration of the documented values.
    """
    return _EnumParam(enum)


@dataclass(frozen=True, slots=True)
class _Fecha:
    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        accepted = "a date, a datetime or a dd/mm/yyyy string"
        if isinstance(value, datetime):
            local = value.astimezone(MADRID) if value.tzinfo is not None else value
            return (local.strftime(_DATE_FORMAT),)
        if isinstance(value, date):
            return (value.strftime(_DATE_FORMAT),)
        if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
            # Parsing checks that the day exists; the value is sent as given.
            try:
                datetime.strptime(value, _DATE_FORMAT)
            except ValueError:
                raise invalid(name, value, accepted) from None
            return (value,)
        raise invalid(name, value, accepted)


def fecha_ddmmyyyy() -> Encoder:
    """Return an encoder of dates, sent as ``dd/mm/yyyy``.

    A ``date`` or ``datetime`` is formatted (an aware datetime in its
    Europe/Madrid date). A string must already be ``dd/mm/yyyy`` and name a real
    day.
    """
    return _Fecha()


@dataclass(frozen=True, slots=True)
class _Repeatable:
    item: Encoder

    def __call__(self, name: str, value: object) -> tuple[str, ...]:
        if isinstance(value, str):
            return self.item(name, value)
        if not isinstance(value, Sequence) or isinstance(value, bytes | bytearray) or not value:
            raise invalid(name, value, "a value or a non-empty sequence of values")
        encoded: list[str] = []
        for item in value:
            encoded.extend(self.item(name, item))
        return tuple(encoded)


def repeatable(item: Encoder) -> Encoder:
    """Return an encoder of a parameter that may be repeated.

    A single value or a non-empty sequence is accepted; each item is checked
    with ``item`` and sent as its own ``name=value`` pair.

    Args:
        item: The encoder of one value.
    """
    return _Repeatable(item)


def path_segment(name: str, value: object) -> str:
    r"""Validate and percent-encode one URL path segment (``cn``, ``nregistro``, …).

    Args:
        name: The CIMA parameter name.
        value: The segment value.

    Returns:
        The percent-encoded segment.

    Raises:
        QueryValidationError: If the value is not a non-empty string, contains
            whitespace, ``/``, ``\\``, ``?`` or ``#``, or is ``.`` or ``..``.
    """
    accepted = _PATH_ACCEPTED
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or any(char.isspace() or char in _PATH_FORBIDDEN for char in value)
    ):
        raise invalid(name, value, accepted)
    return quote(value, safe="")


def section_path(name: str, value: object) -> str:
    """Validate a document section used as a path segment (``N[.N[.N]]``).

    Args:
        name: The parameter name.
        value: The section, for example ``"4.1"``.

    Returns:
        The section, unchanged.

    Raises:
        QueryValidationError: If the value is not a section number of at most
            three levels.
    """
    if not isinstance(value, str) or not _SECTION_PATTERN.fullmatch(value):
        raise invalid(name, value, "a section number such as 4 or 4.1 (at most three levels)")
    return value


def build_params(spec: Mapping[str, Encoder], values: Mapping[str, object]) -> list[tuple[str, str]]:
    """Validate and encode keyword arguments into ordered query parameters.

    Args:
        spec: The encoder of each accepted parameter, keyed by CIMA wire name,
            in the order the parameters are sent.
        values: The given values, keyed by wire name; ``None`` means not given.

    Returns:
        The ``(name, value)`` pairs in ``spec`` order; repeated names are kept.

    Raises:
        QueryValidationError: If a value is not accepted.
        TypeError: If ``values`` names a parameter missing from ``spec``.
    """
    unknown = sorted(set(values) - set(spec))
    if unknown:
        raise TypeError(f"unknown parameters: {', '.join(unknown)}")
    params: list[tuple[str, str]] = []
    for name, encode in spec.items():
        value = values.get(name)
        if value is None:
            continue
        params.extend((name, encoded) for encoded in encode(name, value))
    return params
