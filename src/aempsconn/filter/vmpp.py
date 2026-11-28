"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.vmpp import (
    Atc,
    Dosis,
    Forma,
    IdPActivo1,
    ModoArbol,
    Nombre,
    PActivo1,
    Pagina,
    VmppFilter,
)

__all__ = [
    "Atc",
    "Dosis",
    "Forma",
    "IdPActivo1",
    "ModoArbol",
    "Nombre",
    "PActivo1",
    "Pagina",
    "VmppFilter",
]

warn_deprecated("aempsconn.filter.vmpp", "`aempsconn.query`")
