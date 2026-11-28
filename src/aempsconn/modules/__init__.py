"""Deprecated 1.1.1 package of the resources; use the attributes of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources import (
    Material,
    Medicamento,
    Medicamentos,
    Notas,
    Presentaciones,
    RegistroCambios,
    Vmpp,
)

__all__ = [
    "Material",
    "Medicamento",
    "Medicamentos",
    "Notas",
    "Presentaciones",
    "RegistroCambios",
    "Vmpp",
]

warn_deprecated("aempsconn.modules", "the attributes of `aempsconn.AempsConn`, such as `client.medicamentos`")
