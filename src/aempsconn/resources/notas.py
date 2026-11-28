"""Resource of the ``notas`` operations (safety notes)."""

from collections.abc import Iterator
from typing import overload

from aempsconn._validation import path_segment, require
from aempsconn.models.nota import NotaModel
from aempsconn.query.nota import NotaFilter
from aempsconn.resources.base import ItemModule, parse_list

__all__ = ["Notas"]


class Notas(ItemModule[NotaFilter, list[NotaModel]]):
    """Safety notes of a medicine (``GET notas/{nregistro}`` or ``GET notas?nregistro=``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "notas"

    def parse_result(self, data: object) -> list[NotaModel]:
        """Parse the list of notes returned by CIMA."""
        return parse_list(NotaModel, data)

    @overload
    def get(self, filter: NotaFilter) -> Iterator[list[NotaModel]]: ...

    @overload
    def get(self, filter: None = None, *, nregistro: str) -> list[NotaModel]: ...

    def get(
        self, filter: NotaFilter | None = None, *, nregistro: str | None = None
    ) -> Iterator[list[NotaModel]] | list[NotaModel]:
        """Return the safety notes of a medicine.

        With ``nregistro`` the path form ``notas/{nregistro}`` is used and the
        list of notes is returned (empty when there are none). With a legacy
        filter object the query form ``notas?nregistro=`` is used and an
        iterator yields that list once, or nothing when there are no notes, as
        in 1.1.1.

        Args:
            filter: A legacy :class:`~aempsconn.query.NotaFilter`; cannot be
                combined with keyword arguments.
            nregistro: Registration number of the medicine.

        Returns:
            The notes, in CIMA order.

        Raises:
            QueryValidationError: If ``nregistro`` is missing or not accepted,
                ``filter`` is not a ``NotaFilter``, or it is combined with
                ``nregistro``. Nothing is sent.
        """
        self._check_filter(filter, NotaFilter)
        self._reject_mixed(filter, {"nregistro": nregistro})
        if filter is not None:
            return super().get(filter)
        require("nregistro", nregistro)
        path = f"{self.endpoint}/{path_segment('nregistro', nregistro)}"
        return self._get_item(path, None, self.parse_result) or []
