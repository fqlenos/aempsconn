"""One client shared by many threads (scenario 7, SC-010)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import responses
from responses import matchers

from aempsconn import AempsConn

THREADS = 8
CALLS = 25


def test_threads_receive_only_their_own_results(
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
    make_page: Callable[..., dict[str, Any]],
) -> None:
    template = cima_fixture("medicamentos.json")["resultados"][0]
    for index in range(THREADS):
        items = [{**template, "nregistro": f"q{index}-{n}", "nombre": f"q{index}"} for n in range(3)]
        mocked.get(
            f"{base_url}/medicamentos",
            match=[matchers.query_param_matcher({"nombre": f"q{index}", "pagina": "1"})],
            json=make_page(items, total=len(items), page=1),
        )
    client = AempsConn(max_workers=4)
    barrier = threading.Barrier(THREADS)
    errors: list[BaseException] = []
    mismatches: list[str] = []

    def worker(index: int) -> None:
        try:
            barrier.wait(timeout=10)
            for _ in range(CALLS):
                results = list(client.medicamentos.get(nombre=f"q{index}"))
                expected = [f"q{index}-{n}" for n in range(3)]
                if [item.nregistro for item in results] != expected:
                    mismatches.append(f"thread {index}: {[r.nregistro for r in results]}")
                if {item.nombre for item in results} != {f"q{index}"}:
                    mismatches.append(f"thread {index}: names {[r.nombre for r in results]}")
        except BaseException as err:  # collected and asserted in the main thread
            errors.append(err)

    with client:
        threads = [threading.Thread(target=worker, args=(index,)) for index in range(THREADS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        assert not any(thread.is_alive() for thread in threads)

    assert errors == []
    assert mismatches == []
    assert len(mocked.calls) == THREADS * CALLS
    assert len(client._transport._session.cookies) == 0
