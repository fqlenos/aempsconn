"""Filter object of the ``presentaciones`` search (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, ident, text
from aempsconn.query.operators import Bool, Filterable, Integer, Text

__all__ = [
    "CodNacional",
    "Comerc",
    "Estuopsico",
    "Estupefaciente",
    "IdPActivo1",
    "NumRegistro",
    "Pagina",
    "PresentacionesFilter",
    "Psicotropo",
    "Vmp",
    "Vmpp",
]


class CodNacional(Text["PresentacionesFilter"]):
    """National code (``cn``)."""

    key = "cn"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class NumRegistro(Text["PresentacionesFilter"]):
    """Registration number (``nregistro``)."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class Vmp(Text["PresentacionesFilter"]):
    """Virtual medicinal product identifier (``vmp``, digits)."""

    key = "vmp"
    encoder: ClassVar[Encoder] = ident()


class Vmpp(Text["PresentacionesFilter"]):
    """Virtual medicinal product pack identifier (``vmpp``, digits)."""

    key = "vmpp"
    encoder: ClassVar[Encoder] = ident()


class IdPActivo1(Text["PresentacionesFilter"]):
    """Identifier of an active ingredient (``idpractiv1``, digits)."""

    key = "idpractiv1"
    encoder: ClassVar[Encoder] = ident()


class Comerc(Bool["PresentacionesFilter"]):
    """Marketed (``comerc``)."""

    key = "comerc"


class Estupefaciente(Bool["PresentacionesFilter"]):
    """Narcotic (``estupefaciente``)."""

    key = "estupefaciente"


class Psicotropo(Bool["PresentacionesFilter"]):
    """Psychotropic (``psicotropo``)."""

    key = "psicotropo"


class Estuopsico(Bool["PresentacionesFilter"]):
    """Narcotic or psychotropic (``estuopsico``)."""

    key = "estuopsico"


class Pagina(Integer["PresentacionesFilter"]):
    """Page number (``pagina``); only that page is requested."""

    key = "pagina"


class PresentacionesFilter(Filterable):
    """Chainable filter of the ``presentaciones`` search."""

    @property
    def cn(self) -> CodNacional:
        """National code (``cn``)."""
        return CodNacional(instance=self)

    @property
    def nregistro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)

    @property
    def vmp(self) -> Vmp:
        """Virtual medicinal product (``vmp``)."""
        return Vmp(instance=self)

    @property
    def vmpp(self) -> Vmpp:
        """Virtual medicinal product pack (``vmpp``)."""
        return Vmpp(instance=self)

    @property
    def id_pactivo1(self) -> IdPActivo1:
        """Identifier of an active ingredient (``idpractiv1``)."""
        return IdPActivo1(instance=self)

    @property
    def comercializado(self) -> Comerc:
        """Marketed (``comerc``)."""
        return Comerc(instance=self)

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
    def pagina(self) -> Pagina:
        """Page number (``pagina``)."""
        return Pagina(instance=self)
