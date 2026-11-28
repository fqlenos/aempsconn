"""Query parameters collected by the filter objects."""

from typing import Any

from pydantic import Field
from pydantic.dataclasses import dataclass

from aempsconn._validation import MAX_DIGITS, invalid, is_long_number

__all__ = ["Filter", "Filterable"]


@dataclass
class Filter:
    """One query parameter of a filter object.

    Attributes:
        key: The CIMA parameter name.
        value: The parameter value; booleans are sent as ``1`` or ``0``.
    """

    key: str
    value: Any

    @property
    def payload(self) -> tuple[str, str]:
        """The ``(name, value)`` pair sent to CIMA.

        Raises:
            QueryValidationError: If the value is an integer of more than 18
                digits (``str()`` refuses very long integers).
        """
        if isinstance(self.value, bool):
            self.value = int(self.value)
        if isinstance(self.value, int) and is_long_number(self.value):
            raise invalid(self.key, self.value, f"an integer of at most {MAX_DIGITS} digits")
        return (self.key, str(object=self.value))


@dataclass
class Filterable:
    """Base of the filter objects: an ordered list of query parameters.

    Attributes:
        query: The parameters added so far, in the order they are sent.
    """

    query: list[Filter] = Field(default_factory=list)

    @property
    def payload(self) -> list[tuple[str, str]]:
        """The ``(name, value)`` pairs sent to CIMA, in order."""
        return [filter.payload for filter in self.query]
