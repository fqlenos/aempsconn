"""Filter object of the ``maestras`` catalogues (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, enum_param, ident
from aempsconn.enums import Maestra as MaestraCode
from aempsconn.query.operators import Bool, Filterable, Integer, Text

__all__ = [
    "Codigo",
    "EnUso",
    "Estuopsico",
    "Estupefaciente",
    "Id",
    "Maestra",
    "MaestrasFilter",
    "Nombre",
    "Pagina",
    "Psicotropo",
]


class Maestra(Integer["MaestrasFilter"]):
    """Catalogue (``maestra``, see :class:`aempsconn.enums.Maestra`); required."""

    key = "maestra"
    encoder: ClassVar[Encoder] = enum_param(MaestraCode)


class Nombre(Text["MaestrasFilter"]):
    """Item name (``nombre``)."""

    key = "nombre"


class Id(Integer["MaestrasFilter"]):
    """Item identifier, sent with the documented spelling ``Id``."""

    key = "Id"
    encoder: ClassVar[Encoder] = ident()


class Codigo(Text["MaestrasFilter"]):
    """Item code (``codigo``)."""

    key = "codigo"


class Estupefaciente(Bool["MaestrasFilter"]):
    """Narcotic (``estupefaciente``)."""

    key = "estupefaciente"


class Psicotropo(Bool["MaestrasFilter"]):
    """Psychotropic (``psicotropo``)."""

    key = "psicotropo"


class Estuopsico(Bool["MaestrasFilter"]):
    """Narcotic or psychotropic (``estuopsico``)."""

    key = "estuopsico"


class EnUso(Bool["MaestrasFilter"]):
    """In use (``enuso``); ``equals(False)`` also returns items not linked to medicines."""

    key = "enuso"


class Pagina(Integer["MaestrasFilter"]):
    """Page number (``pagina``); only that page is requested."""

    key = "pagina"


class MaestrasFilter(Filterable):
    """Chainable filter of the ``maestras`` catalogues; ``maestra`` is required."""

    @property
    def maestra(self) -> Maestra:
        """Catalogue (``maestra``)."""
        return Maestra(instance=self)

    @property
    def nombre(self) -> Nombre:
        """Item name (``nombre``)."""
        return Nombre(instance=self)

    @property
    def id(self) -> Id:
        """Item identifier (sent as ``Id``)."""
        return Id(instance=self)

    @property
    def codigo(self) -> Codigo:
        """Item code (``codigo``)."""
        return Codigo(instance=self)

    @property
    def estupefaciente(self) -> Estupefaciente:
        """Narcotic (``estupefaciente``)."""
        return Estupefaciente(instance=self)

    @property
    def psicotropo(self) -> Psicotropo:
        """Psychotropic (``psicotropo``)."""
        return Psicotropo(instance=self)

    @property
    def estuopsico(self) -> Estuopsico:
        """Narcotic or psychotropic (``estuopsico``)."""
        return Estuopsico(instance=self)

    @property
    def en_uso(self) -> EnUso:
        """In use (``enuso``)."""
        return EnUso(instance=self)

    @property
    def pagina(self) -> Pagina:
        """Page number (``pagina``)."""
        return Pagina(instance=self)
