"""Smoke test against the live CIMA API (network; opt-in with ``make live``).

These tests are outside the deterministic validation gate: they are deselected
by default and re-enable sockets only for this module.
"""

import itertools

import pytest

from aempsconn import AempsConn
from aempsconn.query import MedicamentosFilter

pytestmark = [pytest.mark.live, pytest.mark.enable_socket]


def test_medicamentos_search_returns_models() -> None:
    flt = MedicamentosFilter()
    flt.nombre.equals("a")
    with AempsConn() as client:
        first = next(iter(itertools.islice(client.medicamentos.get(flt), 1)), None)
    assert first is not None
    assert first.nregistro
    assert first.nombre
