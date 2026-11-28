"""Resource of the ``materiales`` operations (informational safety materials)."""

from collections.abc import Iterator
from typing import overload

from aempsconn._validation import path_segment, require
from aempsconn.models.material import MaterialModel
from aempsconn.query.material import MaterialFilter
from aempsconn.resources.base import ItemModule, parse_object

__all__ = ["Material"]


class Material(ItemModule[MaterialFilter, MaterialModel]):
    """Informational materials of a medicine (``GET materiales/{nregistro}``).

    The class keeps its 1.1.1 name; the client exposes it as ``materiales``.
    """

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "materiales"

    def parse_result(self, data: object) -> MaterialModel:
        """Parse the materials object returned by CIMA."""
        return parse_object(MaterialModel, data)

    @overload
    def get(self, filter: MaterialFilter) -> Iterator[MaterialModel]: ...

    @overload
    def get(self, filter: None = None, *, nregistro: str) -> MaterialModel | None: ...

    def get(
        self, filter: MaterialFilter | None = None, *, nregistro: str | None = None
    ) -> Iterator[MaterialModel] | MaterialModel | None:
        """Return the informational materials of a medicine.

        With ``nregistro`` the path form ``materiales/{nregistro}`` is used and
        the materials, or ``None``, are returned. With a legacy filter object
        the query form ``materiales?nregistro=`` is used and an iterator yields
        the materials, or nothing, as in 1.1.1.

        Args:
            filter: A legacy :class:`~aempsconn.query.MaterialFilter`; cannot
                be combined with keyword arguments.
            nregistro: Registration number of the medicine.

        Returns:
            The materials, or ``None`` when the medicine has none (CIMA answers
            with an empty list).

        Raises:
            QueryValidationError: If ``nregistro`` is missing or not accepted,
                ``filter`` is not a ``MaterialFilter``, or it is combined with
                ``nregistro``. Nothing is sent.
        """
        self._check_filter(filter, MaterialFilter)
        self._reject_mixed(filter, {"nregistro": nregistro})
        if filter is not None:
            return super().get(filter)
        require("nregistro", nregistro)
        path = f"{self.endpoint}/{path_segment('nregistro', nregistro)}"
        return self._get_item(path, None, self.parse_result)
