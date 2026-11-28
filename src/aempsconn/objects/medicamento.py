"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.medicamento import (
    MedicamentoBase,
    MedicamentoModel,
    MedicamentosModel,
)

__all__ = [
    "MedicamentoBase",
    "MedicamentoModel",
    "MedicamentosModel",
]

warn_deprecated("aempsconn.objects.medicamento", "`aempsconn.models`")
