"""Filter objects of the ``vmpp`` search (legacy chainable style).

``VmppFilter`` searches clinical descriptions. Calling
``modo_arbol.equals(True)`` adds ``modoArbol=1`` to the filter and returns the
same query as a :class:`VmppArbolFilter`, so that type checkers know that the
search returns the VMP/VMPP tree::

    query = VmppFilter().nombre.contains("metotrexato").modo_arbol.equals(True)
    for vmp in client.vmpp.get(query):  # VmpArbolModel items
        print(vmp.vmp)
"""

from __future__ import annotations

from typing import ClassVar, Literal, Self, TypeVar, overload

from aempsconn._validation import Encoder, flag01, ident
from aempsconn.query.operators import Filterable, Integer, Text
from aempsconn.query.operators.base_operator import BaseOperator
from aempsconn.query.operators.filter import Filter

__all__ = [
    "Atc",
    "Dosis",
    "Forma",
    "IdPActivo1",
    "ModoArbol",
    "Nombre",
    "PActivo1",
    "Pagina",
    "VmppArbolFilter",
    "VmppFilter",
]

_F = TypeVar("_F", bound=Filterable)

_MODO_ARBOL = "modoArbol"
_TREE_VALUE = "1"


class PActivo1(Text[_F]):
    """Name of an active ingredient (``practiv1``)."""

    key = "practiv1"


class IdPActivo1(Text[_F]):
    """Identifier of an active ingredient (``idpractiv1``, digits)."""

    key = "idpractiv1"
    encoder: ClassVar[Encoder] = ident()


class Dosis(Text[_F]):
    """Strength (``dosis``)."""

    key = "dosis"


class Forma(Text[_F]):
    """Pharmaceutical form (``forma``)."""

    key = "forma"


class Atc(Text[_F]):
    """ATC code or description (``atc``)."""

    key = "atc"


class Nombre(Text[_F]):
    """Name (``nombre``)."""

    key = "nombre"


class Pagina(Integer[_F]):
    """Page number (``pagina``); only that page is requested."""

    key = "pagina"


class ModoArbol(BaseOperator[bool, "VmppFilter"]):
    """Tree view (``modoArbol``); ``equals(True)`` returns a :class:`VmppArbolFilter`."""

    key = "modoArbol"
    encoder: ClassVar[Encoder] = flag01()

    @overload
    def equals(self, value: Literal[True]) -> VmppArbolFilter: ...

    @overload
    def equals(self, value: Literal[False]) -> VmppFilter: ...

    @overload
    def equals(self, value: bool) -> VmppFilter | VmppArbolFilter: ...

    def equals(self, value: bool) -> VmppFilter | VmppArbolFilter:
        """Add ``modoArbol=1`` (``True``) or ``modoArbol=0`` (``False``) to the filter.

        Args:
            value: Whether the search returns the VMP/VMPP tree.

        Returns:
            For ``True``, the same query as a :class:`VmppArbolFilter`, whose
            search yields :class:`~aempsconn.models.VmpArbolModel` items; for
            ``False``, the filter itself.

        Raises:
            QueryValidationError: If the value is not accepted.
        """
        instance = self._add(value)
        if instance.query and instance.query[-1].payload == (_MODO_ARBOL, _TREE_VALUE):
            return VmppArbolFilter.of(instance)
        return instance


class _VmppQuery(Filterable):
    """The parameters shared by both ``vmpp`` filter objects."""

    @property
    def pactivo1(self) -> PActivo1[Self]:
        """Name of an active ingredient (``practiv1``)."""
        return PActivo1(instance=self)

    @property
    def id_pactivo1(self) -> IdPActivo1[Self]:
        """Identifier of an active ingredient (``idpractiv1``)."""
        return IdPActivo1(instance=self)

    @property
    def dosis(self) -> Dosis[Self]:
        """Strength (``dosis``)."""
        return Dosis(instance=self)

    @property
    def forma(self) -> Forma[Self]:
        """Pharmaceutical form (``forma``)."""
        return Forma(instance=self)

    @property
    def atc(self) -> Atc[Self]:
        """ATC code or description (``atc``)."""
        return Atc(instance=self)

    @property
    def nombre(self) -> Nombre[Self]:
        """Name (``nombre``)."""
        return Nombre(instance=self)

    @property
    def pagina(self) -> Pagina[Self]:
        """Page number (``pagina``)."""
        return Pagina(instance=self)


class VmppFilter(_VmppQuery):
    """Chainable filter of the ``vmpp`` search of clinical descriptions."""

    @property
    def modo_arbol(self) -> ModoArbol:
        """Tree view (``modoArbol``); ``equals(True)`` returns a :class:`VmppArbolFilter`."""
        return ModoArbol(instance=self)


class VmppArbolFilter(_VmppQuery):
    """Chainable filter of the ``vmpp`` search in tree view (``modoArbol=1``).

    Its search yields :class:`~aempsconn.models.VmpArbolModel` items. It is
    usually obtained with ``VmppFilter().modo_arbol.equals(True)``; one built
    directly sends ``modoArbol=1`` first.
    """

    def __init__(self, query: list[Filter] | None = None) -> None:
        """Create the filter; ``modoArbol=1`` is added first unless ``query`` holds it.

        Args:
            query: The initial parameters, as for any filter object.
        """
        super().__init__(query=[] if query is None else query)
        if (_MODO_ARBOL, _TREE_VALUE) not in self.payload:
            self.query.insert(0, Filter(key=_MODO_ARBOL, value=_TREE_VALUE))

    @classmethod
    def of(cls, source: VmppFilter) -> VmppArbolFilter:
        """Return a tree-view filter that shares the query of ``source``.

        Parameters added through either object are sent by both.

        Args:
            source: A filter whose query already holds ``modoArbol=1``.
        """
        tree = cls()
        tree.query = source.query
        return tree
