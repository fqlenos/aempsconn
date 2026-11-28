"""Search criteria of the technical sheet text search (``buscarEnFichaTecnica``)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from aempsconn._validation import invalid
from aempsconn.enums import Contiene

__all__ = ["CriterioFichaTecnica"]

_SECCION = re.compile(r"(10|[1-9])(\.[0-9]+){0,2}")


@dataclass(frozen=True, slots=True)
class CriterioFichaTecnica:
    """One criterion of a technical sheet search: a text in a section.

    Example: ``CriterioFichaTecnica("4.1", "acidez", Contiene.SI)`` finds the
    medicines whose section 4.1 contains "acidez".

    Attributes:
        seccion: The technical sheet section, ``N[.N[.N]]`` with a top level
            from 1 to 10 (for example ``"4.1"``).
        texto: The text to look for; must not be blank.
        contiene: Whether the section must contain the text (``Contiene.SI``
            or ``True``) or must not contain it (``Contiene.NO`` or
            ``False``). A ``bool`` is stored as the matching ``Contiene``.

    Raises:
        QueryValidationError: If a value is not accepted.
    """

    seccion: str
    texto: str
    contiene: Contiene | bool

    def __post_init__(self) -> None:
        """Validate the values and convert ``contiene`` to :class:`~aempsconn.enums.Contiene`."""
        if not isinstance(self.seccion, str) or not _SECCION.fullmatch(self.seccion):
            raise invalid(
                "seccion",
                self.seccion,
                "a section N[.N[.N]] with a top level from 1 to 10, such as 4.1",
            )
        if not isinstance(self.texto, str) or not self.texto.strip():
            raise invalid("texto", self.texto, "non-empty text")
        object.__setattr__(self, "contiene", _contiene(self.contiene))

    def to_json(self) -> dict[str, str | int]:
        """Return the criterion as sent in the request body.

        Returns:
            ``{"seccion": ..., "texto": ..., "contiene": 1 or 2}``.
        """
        return {"seccion": self.seccion, "texto": self.texto, "contiene": int(self.contiene)}


def _contiene(value: object) -> Contiene:
    accepted = "Contiene.SI (1), Contiene.NO (2), True or False"
    if isinstance(value, bool):
        return Contiene.SI if value else Contiene.NO
    if isinstance(value, Contiene):
        return value
    if isinstance(value, int) and value in {member.value for member in Contiene}:
        return Contiene(value)
    raise invalid("contiene", value, accepted)
