"""Operators of the filter objects: equality, contains and starts-with.

Every value is validated with the same encoder as the matching keyword
argument of the resource method, so both query styles send identical
requests. An invalid value raises
:class:`~aempsconn.exceptions.QueryValidationError` (a ``ValueError``) when the
operator is called.
"""

from typing import ClassVar, Generic, TypeVar

from aempsconn._validation import Encoder, text
from aempsconn.query.operators.filter import Filter, Filterable

__all__ = ["BaseOperator", "Contains", "Equals", "StartsWith"]

T = TypeVar("T")
R = TypeVar("R", bound=Filterable)


class BaseOperator(Generic[T, R]):
    """An operator bound to one parameter of a filter object.

    Subclasses set :attr:`key` (the CIMA parameter name) and may override
    :attr:`encoder` (the validator of the values).

    Args:
        instance: The filter object that receives the parameter.
    """

    key: ClassVar[str] = ""
    """The CIMA parameter name."""

    encoder: ClassVar[Encoder] = text()
    """Validates and encodes the values of this parameter."""

    def __init__(self, instance: R) -> None:
        """Bind the operator to ``instance``."""
        super().__init__()
        self.instance: R = instance

    def _add(self, value: object) -> R:
        for encoded in self.encoder(self.key, value):
            self.instance.query.append(Filter(key=self.key, value=encoded))
        return self.instance


class Equals(BaseOperator[T, R], Generic[T, R]):
    """The ``equals`` operator."""

    def equals(self, value: T) -> R:
        """Add ``<key>=<value>`` to the filter.

        Args:
            value: The parameter value.

        Returns:
            The filter object, so that calls can be chained.

        Raises:
            QueryValidationError: If the value is not accepted.
        """
        return self._add(value)


class Contains(BaseOperator[T, R], Generic[T, R]):
    """The ``contains`` operator (CIMA ``*`` wildcards around the value)."""

    def contains(self, value: T) -> R:
        """Add ``<key>=*<value>*`` to the filter.

        Args:
            value: The text that the parameter must contain.

        Returns:
            The filter object, so that calls can be chained.

        Raises:
            QueryValidationError: If the value is not accepted.
        """
        return self._add(f"*{value}*")


class StartsWith(BaseOperator[T, R], Generic[T, R]):
    """The ``startswith`` operator (CIMA ``*`` wildcard after the value)."""

    def startswith(self, value: T) -> R:
        """Add ``<key>=<value>*`` to the filter.

        Args:
            value: The text that the parameter must start with.

        Returns:
            The filter object, so that calls can be chained.

        Raises:
            QueryValidationError: If the value is not accepted.
        """
        return self._add(f"{value}*")
