"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.presentaciones import (
    CodNacional,
    Comerc,
    Estuopsico,
    Estupefaciente,
    IdPActivo1,
    NumRegistro,
    Pagina,
    PresentacionesFilter,
    Psicotropo,
    Vmp,
    Vmpp,
)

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

warn_deprecated("aempsconn.filter.presentaciones", "`aempsconn.query`")
