"""Primary user-facing client for the CIMA REST API."""

from __future__ import annotations

import threading
from collections.abc import Collection, Mapping
from typing import Self

from pydantic import HttpUrl

from aempsconn.config import DEFAULT_MAX_RESPONSE_BYTES, ClientConfig, Timeout
from aempsconn.http.retry import RetryPolicy
from aempsconn.http.transport import Transport
from aempsconn.resources import (
    BuscarEnFichaTecnica,
    DocSegmentado,
    DocumentosHtml,
    Maestras,
    Material,
    Medicamento,
    Medicamentos,
    Notas,
    Presentacion,
    Presentaciones,
    ProblemasSuministro,
    RegistroCambios,
    Vmpp,
)

__all__ = ["AempsConn"]


class AempsConn:
    """Client of the AEMPS CIMA REST API.

    It works with no configuration: the official base URL, TLS verification,
    explicit timeouts and bounded retries apply by default. One client holds
    one connection pool, can be shared between threads, and should be closed
    when no longer needed, preferably with a ``with`` block.

    The base URL defaults to the ``AEMPSCONN_CIMA_BASE_URL`` environment
    variable, read when the client is created, or to the official URL.

    Args:
        url: CIMA REST base URL (http or https, without credentials, query or
            fragment), as a string or a pydantic ``HttpUrl`` as in 1.1.1.
        retry: 1.1.1 argument; ``False`` disables retries.
        status_force_list: 1.1.1 argument; HTTP statuses to retry.
        proxies: Proxy URLs by scheme, as in :mod:`requests`. Credentials in
            them are never shown in reprs, logs or errors.
        timeout: Time limits per attempt: a :class:`~aempsconn.Timeout`, a
            number of seconds or a ``(connect, read)`` tuple.
        retries: Number of retries or a :class:`~aempsconn.RetryPolicy`;
            cannot be combined with ``retry=False`` or ``status_force_list``.
        verify: TLS verification: ``True`` (default), the path of a CA bundle,
            or ``False`` (insecure; only for testing).
        headers: Extra request headers; ``Accept``, ``Content-Type`` and
            ``Host`` cannot be changed.
        trust_env: Whether proxy and CA bundle environment variables apply.
        max_workers: Pages requested concurrently while iterating results
            (1 = sequential, at most 4).
        max_response_bytes: Size limit of a response body (at least 1 KiB).
        documents_url: Base URL of the HTML technical sheets and leaflets;
            derived from the base URL when it has the official layout.

    Raises:
        ConfigurationError: If a setting is invalid or settings conflict.
    """

    medicamentos: Medicamentos
    """Search of medicines (``medicamentos``)."""
    medicamento: Medicamento
    """One medicine by registration number or national code (``medicamento``)."""
    buscar_en_ficha_tecnica: BuscarEnFichaTecnica
    """Search of medicines by technical sheet text (``buscarEnFichaTecnica``)."""
    presentaciones: Presentaciones
    """Search of presentations (``presentaciones``)."""
    presentacion: Presentacion
    """One presentation by national code (``presentacion/{cn}``)."""
    psuministro: ProblemasSuministro
    """Supply problems (``psuministro``)."""
    vmpp: Vmpp
    """Clinical descriptions, VMP/VMPP (``vmpp``)."""
    notas: Notas
    """Safety notes of a medicine (``notas``)."""
    materiales: Material
    """Informational materials of a medicine (``materiales``)."""
    maestras: Maestras
    """Master data catalogues (``maestras``)."""
    registro_cambios: RegistroCambios
    """Changes to the medicine registry (``registroCambios``)."""
    doc_segmentado: DocSegmentado
    """Technical sheet and leaflet sections (``docSegmentado``)."""
    documentos: DocumentosHtml
    """Technical sheets and leaflets as HTML documents (``dochtml``)."""

    def __init__(
        self,
        url: str | HttpUrl | None = None,
        retry: bool = True,
        status_force_list: Collection[int] | None = None,
        proxies: Mapping[str, str] | None = None,
        *,
        timeout: float | tuple[float, float] | Timeout | None = None,
        retries: int | RetryPolicy | None = None,
        verify: bool | str = True,
        headers: Mapping[str, str] | None = None,
        trust_env: bool = True,
        max_workers: int = 1,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        documents_url: str | None = None,
    ) -> None:
        """Validate the settings and create the connection pool and resources."""
        self._config = ClientConfig.from_arguments(
            url if url is None or isinstance(url, str) else str(url),
            retry,
            status_force_list,
            proxies,
            timeout=timeout,
            retries=retries,
            verify=verify,
            headers=headers,
            trust_env=trust_env,
            max_workers=max_workers,
            max_response_bytes=max_response_bytes,
            documents_url=documents_url,
        )
        self._lock = threading.Lock()
        self._transport = Transport(self._config)
        transport, config = self._transport, self._config
        self.medicamentos = Medicamentos(transport, config)
        self.medicamento = Medicamento(transport, config)
        self.buscar_en_ficha_tecnica = BuscarEnFichaTecnica(transport, config)
        self.presentaciones = Presentaciones(transport, config)
        self.presentacion = Presentacion(transport, config)
        self.psuministro = ProblemasSuministro(transport, config)
        self.vmpp = Vmpp(transport, config)
        self.notas = Notas(transport, config)
        self.materiales = Material(transport, config)
        self.maestras = Maestras(transport, config)
        self.registro_cambios = RegistroCambios(transport, config)
        self.doc_segmentado = DocSegmentado(transport, config)
        self.documentos = DocumentosHtml(transport, config)

    @property
    def closed(self) -> bool:
        """Whether :meth:`close` was called; a closed client sends no requests."""
        return self._transport.closed

    def close(self) -> None:
        """Release the connection pool.

        Later calls through this client raise
        :class:`~aempsconn.exceptions.ClientClosedError`. Calling ``close`` again
        has no effect, and it is safe to call from any thread.
        """
        with self._lock:
            self._transport.close()

    def __enter__(self) -> Self:
        """Return the client itself for use in a ``with`` block."""
        return self

    def __exit__(self, *exc: object) -> None:
        """Close the client when the ``with`` block exits."""
        self.close()

    def __repr__(self) -> str:
        """Return the settings without credentials or header values."""
        return f"AempsConn({self._config.describe(retry_label='retries')}, closed={self.closed!r})"
