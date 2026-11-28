"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.maestras import (
    Codigo,
    EnUso,
    Estuopsico,
    Estupefaciente,
    Id,
    Maestra,
    MaestrasFilter,
    Nombre,
    Pagina,
    Psicotropo,
)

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

warn_deprecated("aempsconn.filter.maestras", "`aempsconn.query`")
