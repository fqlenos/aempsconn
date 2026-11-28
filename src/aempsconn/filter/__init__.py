"""Deprecated 1.1.1 package of the filter objects; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query import (
    MaestrasFilter,
    MaterialFilter,
    MedicamentoFilter,
    MedicamentosFilter,
    NotaFilter,
    PresentacionesFilter,
    RegistroCambiosFilter,
    VmppFilter,
)
from aempsconn.query.operators import (
    Bool,
    Date,
    Filter,
    Filterable,
    Integer,
    Text,
)

__all__ = [
    "Bool",
    "Date",
    "Filter",
    "Filterable",
    "Integer",
    "MaestrasFilter",
    "MaterialFilter",
    "MedicamentoFilter",
    "MedicamentosFilter",
    "NotaFilter",
    "PresentacionesFilter",
    "RegistroCambiosFilter",
    "Text",
    "VmppFilter",
]

warn_deprecated("aempsconn.filter", "`aempsconn.query`")
