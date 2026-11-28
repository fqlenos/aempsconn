"""Filter object of the ``medicamentos`` search (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, enum_param, ident, positive_int, text
from aempsconn.enums import Sust as SustCode
from aempsconn.query.operators import Bool, Filterable, Integer, Text

__all__ = [
    "Atc",
    "Autorizados",
    "Biosimilar",
    "CodNacional",
    "Comerc",
    "Estuopsico",
    "Estupefaciente",
    "Huerfano",
    "IdPActivo1",
    "IdPActivo2",
    "Lab",
    "MedicamentosFilter",
    "Nombre",
    "NumPActivos",
    "NumRegistro",
    "PActivo1",
    "PActivo2",
    "Pagina",
    "Psicotropo",
    "Receta",
    "Sust",
    "Triangulo",
    "Vmp",
]


class Nombre(Text["MedicamentosFilter"]):
    """Medicine name (``nombre``)."""

    key = "nombre"


class Lab(Text["MedicamentosFilter"]):
    """Marketing authorisation holder or marketing laboratory (``laboratorio``)."""

    key = "laboratorio"


class PActivo1(Text["MedicamentosFilter"]):
    """Name of an active ingredient (``practiv1``)."""

    key = "practiv1"


class PActivo2(Text["MedicamentosFilter"]):
    """Name of a second active ingredient (``practiv2``)."""

    key = "practiv2"


class IdPActivo1(Text["MedicamentosFilter"]):
    """Identifier of an active ingredient (``idpractiv1``, digits)."""

    key = "idpractiv1"
    encoder: ClassVar[Encoder] = ident()


class IdPActivo2(Text["MedicamentosFilter"]):
    """Identifier of a second active ingredient (``idpractiv2``, digits)."""

    key = "idpractiv2"
    encoder: ClassVar[Encoder] = ident()


class CodNacional(Text["MedicamentosFilter"]):
    """National code of a presentation (``cn``)."""

    key = "cn"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class Atc(Text["MedicamentosFilter"]):
    """ATC code or description (``atc``)."""

    key = "atc"


class NumRegistro(Text["MedicamentosFilter"]):
    """Registration number (``nregistro``)."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class NumPActivos(Text["MedicamentosFilter"]):
    """Number of active ingredients (``npactiv``, an integer >= 1)."""

    key = "npactiv"
    encoder: ClassVar[Encoder] = positive_int()


class Triangulo(Bool["MedicamentosFilter"]):
    """Black triangle, additional monitoring (``triangulo``)."""

    key = "triangulo"


class Huerfano(Bool["MedicamentosFilter"]):
    """Orphan medicine (``huerfano``)."""

    key = "huerfano"


class Biosimilar(Bool["MedicamentosFilter"]):
    """Biosimilar medicine (``biosimilar``)."""

    key = "biosimilar"


class Sust(Integer["MedicamentosFilter"]):
    """Special medicine type (``sust``, see :class:`aempsconn.enums.Sust`)."""

    key = "sust"
    encoder: ClassVar[Encoder] = enum_param(SustCode)


class Vmp(Text["MedicamentosFilter"]):
    """Virtual medicinal product identifier (``vmp``, digits)."""

    key = "vmp"
    encoder: ClassVar[Encoder] = ident()


class Comerc(Bool["MedicamentosFilter"]):
    """Marketed (``comerc``)."""

    key = "comerc"


class Autorizados(Bool["MedicamentosFilter"]):
    """Authorised (``autorizados``)."""

    key = "autorizados"


class Receta(Bool["MedicamentosFilter"]):
    """Needs a prescription (``receta``)."""

    key = "receta"


class Estupefaciente(Bool["MedicamentosFilter"]):
    """Narcotic (``estupefaciente``)."""

    key = "estupefaciente"


class Psicotropo(Bool["MedicamentosFilter"]):
    """Psychotropic (``psicotropo``)."""

    key = "psicotropo"


class Estuopsico(Bool["MedicamentosFilter"]):
    """Narcotic or psychotropic (``estuopsico``)."""

    key = "estuopsico"


class Pagina(Integer["MedicamentosFilter"]):
    """Page number (``pagina``); only that page is requested."""

    key = "pagina"


class MedicamentosFilter(Filterable):
    """Chainable filter of the ``medicamentos`` search.

    Example: ``MedicamentosFilter().nombre.startswith("meto").comercializado.equals(True)``.
    """

    @property
    def nombre(self) -> Nombre:
        """Medicine name (``nombre``)."""
        return Nombre(instance=self)

    @property
    def laboratorio(self) -> Lab:
        """Laboratory (``laboratorio``)."""
        return Lab(instance=self)

    @property
    def pactivo1(self) -> PActivo1:
        """Name of an active ingredient (``practiv1``)."""
        return PActivo1(instance=self)

    @property
    def pactivo2(self) -> PActivo2:
        """Name of a second active ingredient (``practiv2``)."""
        return PActivo2(instance=self)

    @property
    def id_pactivo1(self) -> IdPActivo1:
        """Identifier of an active ingredient (``idpractiv1``)."""
        return IdPActivo1(instance=self)

    @property
    def id_pactivo2(self) -> IdPActivo2:
        """Identifier of a second active ingredient (``idpractiv2``)."""
        return IdPActivo2(instance=self)

    @property
    def cod_nacional(self) -> CodNacional:
        """National code (``cn``)."""
        return CodNacional(instance=self)

    @property
    def atc(self) -> Atc:
        """ATC code or description (``atc``)."""
        return Atc(instance=self)

    @property
    def num_registro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)

    @property
    def num_pactivo(self) -> NumPActivos:
        """Number of active ingredients (``npactiv``)."""
        return NumPActivos(instance=self)

    @property
    def triangulo(self) -> Triangulo:
        """Black triangle (``triangulo``)."""
        return Triangulo(instance=self)

    @property
    def huerfano(self) -> Huerfano:
        """Orphan medicine (``huerfano``)."""
        return Huerfano(instance=self)

    @property
    def biosimilar(self) -> Biosimilar:
        """Biosimilar (``biosimilar``)."""
        return Biosimilar(instance=self)

    @property
    def sust(self) -> Sust:
        """Special medicine type (``sust``)."""
        return Sust(instance=self)

    @property
    def vmp(self) -> Vmp:
        """Virtual medicinal product (``vmp``)."""
        return Vmp(instance=self)

    @property
    def comercializado(self) -> Comerc:
        """Marketed (``comerc``)."""
        return Comerc(instance=self)

    @property
    def autorizado(self) -> Autorizados:
        """Authorised (``autorizados``)."""
        return Autorizados(instance=self)

    @property
    def receta(self) -> Receta:
        """Needs a prescription (``receta``)."""
        return Receta(instance=self)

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
