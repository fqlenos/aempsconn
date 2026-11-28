"""The total limit per attempt holds against a real server that sends data very slowly.

Each test starts a small HTTP or HTTPS server on 127.0.0.1 that answers one
byte at a time, always well within the read timeout, so only the total limit
can stop the attempt. pytest-socket allows connections to 127.0.0.1 for these
tests only.

The HTTPS servers, and the https proxies, use a throwaway self-signed certificate
for 127.0.0.1 that is generated when the tests start and is trusted through
``verify``. No key material is stored in the repository.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import math
import secrets
import select
import socket
import ssl
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aempsconn import AempsConn, CimaTimeoutError, PaginationError, RedirectError, Timeout

LOOPBACK = "127.0.0.1"
TOTAL = 0.6
DRIP_INTERVAL = 0.05
# Scheduling slack on a busy machine; far below the time a drip could last.
MARGIN = 0.4
# A drip lasts DRIP_BYTES * DRIP_INTERVAL = 10 s: well past the total limit, yet
# short enough that a deadline which no longer works fails the test quickly.
DRIP_BYTES = 200

pytestmark = pytest.mark.allow_hosts([LOOPBACK])


# A minimal DER writer and RSA key generator, enough for one self-signed
# certificate: the test environment has no certificate tooling.
_SMALL_PRIMES = [n for n in range(3, 2000, 2) if all(n % d for d in range(3, math.isqrt(n) + 1, 2))]
_PUBLIC_EXPONENT = 65537


def _is_probable_prime(candidate: int, rounds: int = 32) -> bool:
    if any(candidate % prime == 0 for prime in _SMALL_PRIMES):
        return candidate in _SMALL_PRIMES
    odd, twos = candidate - 1, 0
    while odd % 2 == 0:
        odd //= 2
        twos += 1
    for _ in range(rounds):
        witness = pow(secrets.randbelow(candidate - 3) + 2, odd, candidate)
        if witness in (1, candidate - 1):
            continue
        for _ in range(twos - 1):
            witness = pow(witness, 2, candidate)
            if witness == candidate - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    while True:
        # The two top bits make the product of two such primes exactly 2 * bits long.
        candidate = secrets.randbits(bits) | (0b11 << (bits - 2)) | 1
        if math.gcd(candidate - 1, _PUBLIC_EXPONENT) == 1 and _is_probable_prime(candidate):
            return candidate


def _tlv(tag: int, content: bytes) -> bytes:
    size = len(content)
    if size < 0x80:
        return bytes([tag, size]) + content
    encoded = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(encoded)]) + encoded + content


def _integer(value: int) -> bytes:
    return _tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def _sequence(*parts: bytes) -> bytes:
    return _tlv(0x30, b"".join(parts))


def _oid(dotted: str) -> bytes:
    first, second, *rest = (int(part) for part in dotted.split("."))
    body = bytearray([first * 40 + second])
    for arc in rest:
        chunk = [arc & 0x7F]
        arc >>= 7
        while arc:
            chunk.append(0x80 | (arc & 0x7F))
            arc >>= 7
        body += bytes(reversed(chunk))
    return _tlv(0x06, bytes(body))


def _pem(label: str, der: bytes) -> str:
    text = base64.b64encode(der).decode()
    lines = [text[start : start + 64] for start in range(0, len(text), 64)]
    return "\n".join([f"-----BEGIN {label}-----", *lines, f"-----END {label}-----", ""])


def write_self_signed_certificate(directory: Path) -> tuple[Path, Path]:
    """Write a 2048-bit RSA key and a self-signed certificate for 127.0.0.1, valid for two days."""
    first, second = _prime(1024), _prime(1024)
    modulus = first * second
    private = pow(_PUBLIC_EXPONENT, -1, (first - 1) * (second - 1))
    key = _sequence(
        *(
            _integer(value)
            for value in (
                0,
                modulus,
                _PUBLIC_EXPONENT,
                private,
                first,
                second,
                private % (first - 1),
                private % (second - 1),
                pow(second, -1, first),
            )
        )
    )
    null = b"\x05\x00"
    sha256_with_rsa = _sequence(_oid("1.2.840.113549.1.1.11"), null)
    name = _sequence(_tlv(0x31, _sequence(_oid("2.5.4.3"), _tlv(0x0C, b"localhost"))))
    now = datetime.now(UTC)
    validity = _sequence(
        *(
            _tlv(0x17, moment.strftime("%y%m%d%H%M%SZ").encode())
            for moment in (now - timedelta(days=1), now + timedelta(days=1))
        )
    )
    public_key = _sequence(
        _sequence(_oid("1.2.840.113549.1.1.1"), null),
        _tlv(0x03, b"\x00" + _sequence(_integer(modulus), _integer(_PUBLIC_EXPONENT))),
    )
    alt_names = _sequence(_tlv(0x82, b"localhost"), _tlv(0x87, ipaddress.ip_address(LOOPBACK).packed))
    extensions = _tlv(0xA3, _sequence(_sequence(_oid("2.5.29.17"), _tlv(0x04, alt_names))))
    to_be_signed = _sequence(
        _tlv(0xA0, _integer(2)),
        _integer(secrets.randbits(63) | 1),
        sha256_with_rsa,
        name,
        validity,
        name,
        public_key,
        extensions,
    )
    digest = _sequence(
        _sequence(_oid("2.16.840.1.101.3.4.2.1"), null), _tlv(0x04, hashlib.sha256(to_be_signed).digest())
    )
    size = (modulus.bit_length() + 7) // 8
    padded = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    signature = pow(int.from_bytes(padded, "big"), private, modulus).to_bytes(size, "big")
    certificate = _sequence(to_be_signed, sha256_with_rsa, _tlv(0x03, b"\x00" + signature))
    certificate_path, key_path = directory / "certificate.pem", directory / "key.pem"
    certificate_path.write_text(_pem("CERTIFICATE", certificate), encoding="ascii")
    key_path.write_text(_pem("RSA PRIVATE KEY", key), encoding="ascii")
    return certificate_path, key_path


@dataclass(frozen=True)
class Tls:
    """The trusted certificate, for ``verify``, and the context of the servers that present it."""

    certificate: Path
    context: ssl.SSLContext


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Tls:
    certificate, key = write_self_signed_certificate(tmp_path_factory.mktemp("tls"))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    return Tls(certificate, context)


@dataclass(frozen=True)
class Reply:
    """What the server sends: ``head`` at once, then ``drip`` one byte at a time."""

    head: bytes
    drip: bytes = b""


JSON_HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n"


def drip_body_with_length() -> Reply:
    return Reply(JSON_HEAD + b"Content-Length: 100000\r\n\r\n", b" " * DRIP_BYTES)


def drip_body_until_close() -> Reply:
    return Reply(JSON_HEAD + b"\r\n", b" " * DRIP_BYTES)


def drip_headers() -> Reply:
    return Reply(b"HTTP/1.1 200 OK\r\n", b"X-Slow: " + b"a" * DRIP_BYTES)


def drip_location(start: bytes, rest: bytes) -> Reply:
    """A redirect whose Location header starts with ``start`` and drips ``rest``.

    Cut short at the total limit, the header names another host or is not a
    valid URL at all.
    """
    return Reply(b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\nLocation: " + start, rest)


def page_one() -> Reply:
    results = [{"nregistro": str(number), "nombre": f"medicine {number}"} for number in range(200)]
    body = json.dumps({"totalFilas": 201, "pagina": 1, "tamanioPagina": 200, "resultados": results}).encode()
    return Reply(JSON_HEAD + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)


@dataclass
class SlowServer:
    """A loopback HTTP server that answers every request with a reply chosen by its query."""

    replies: dict[str, Reply]
    default: Reply
    tls: ssl.SSLContext | None = None
    listener: socket.socket = field(init=False)
    stop: threading.Event = field(default_factory=threading.Event)
    client_gone: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self.listener = socket.create_server((LOOPBACK, 0))
        self.listener.settimeout(0.05)
        threading.Thread(target=self._accept, daemon=True).start()

    @property
    def port(self) -> int:
        port: int = self.listener.getsockname()[1]
        return port

    @property
    def url(self) -> str:
        scheme = "http" if self.tls is None else "https"
        return f"{scheme}://{LOOPBACK}:{self.port}/cima/rest"

    def _accept(self) -> None:
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, raw: socket.socket) -> None:
        try:
            conn = raw if self.tls is None else self.tls.wrap_socket(raw, server_side=True)
        except OSError:
            raw.close()
            return
        with conn:
            request = b""
            while b"\r\n\r\n" not in request:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                request += chunk
            line = request.split(b"\r\n", 1)[0].decode()
            reply = next((reply for key, reply in self.replies.items() if key in line), self.default)
            try:
                conn.sendall(reply.head)
                for index in range(len(reply.drip)):
                    if self.stop.wait(DRIP_INTERVAL):
                        return
                    conn.sendall(reply.drip[index : index + 1])
            except OSError:
                # The client shut the connection down.
                self.client_gone.set()

    def close(self) -> None:
        self.stop.set()
        self.listener.close()


ESTABLISHED = Reply(b"HTTP/1.1 200 Connection established\r\n\r\n")


def drip_connect_status() -> Reply:
    return Reply(b"", b"HTTP/1.1 200 " + b"a" * DRIP_BYTES)


def drip_connect_headers() -> Reply:
    return Reply(b"HTTP/1.1 200 Connection established\r\n", b"X-Slow: " + b"a" * DRIP_BYTES)


@dataclass
class ConnectProxy:
    """A loopback http proxy (https with ``tls``) that opens a CONNECT tunnel to the target.

    ``reply`` is its answer to CONNECT; a slow one drips until the client leaves.
    """

    tls: ssl.SSLContext | None = None
    reply: Reply = ESTABLISHED
    listener: socket.socket = field(init=False)
    stop: threading.Event = field(default_factory=threading.Event)
    tunnels: list[str] = field(default_factory=list)
    client_gone: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self.listener = socket.create_server((LOOPBACK, 0))
        self.listener.settimeout(0.05)
        threading.Thread(target=self._accept, daemon=True).start()

    @property
    def url(self) -> str:
        scheme = "http" if self.tls is None else "https"
        return f"{scheme}://{LOOPBACK}:{self.listener.getsockname()[1]}"

    def _accept(self) -> None:
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            threading.Thread(target=self._tunnel, args=(conn,), daemon=True).start()

    def _tunnel(self, raw: socket.socket) -> None:
        try:
            client = raw if self.tls is None else self.tls.wrap_socket(raw, server_side=True)
        except OSError:
            raw.close()
            return
        with client:
            request = b""
            while b"\r\n\r\n" not in request:
                chunk = client.recv(4096)
                if not chunk:
                    return
                request += chunk
            method, target, _ = request.split(b"\r\n", 1)[0].decode().split(" ", 2)
            host, _, port = target.rpartition(":")
            if method != "CONNECT" or host != LOOPBACK:
                client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            self.tunnels.append(target)
            with socket.create_connection((host, int(port))) as upstream:
                try:
                    client.sendall(self.reply.head)
                    for index in range(len(self.reply.drip)):
                        if self.stop.wait(DRIP_INTERVAL):
                            return
                        client.sendall(self.reply.drip[index : index + 1])
                except OSError:
                    # The client shut the connection down.
                    self.client_gone.set()
                    return
                self._relay(client, upstream)

    def _relay(self, client: socket.socket, upstream: socket.socket) -> None:
        # One thread reads and writes both sides: an SSLSocket is not used from two threads at once.
        peers = {client: upstream, upstream: client}
        while not self.stop.is_set():
            pending = isinstance(client, ssl.SSLSocket) and client.pending()
            ready = [client] if pending else select.select(list(peers), [], [], 0.05)[0]
            for source in ready:
                try:
                    data = source.recv(65536)
                    if not data:
                        return
                    peers[source].sendall(data)
                except OSError:
                    return

    def close(self) -> None:
        self.stop.set()
        self.listener.close()


@pytest.fixture
def server(request: pytest.FixtureRequest) -> Iterator[SlowServer]:
    replies, default, secure = (*request.param, False)[:3]
    context = request.getfixturevalue("tls").context if secure else None
    slow = SlowServer(replies, default, context)
    yield slow
    slow.close()


@pytest.fixture
def https_proxy(tls: Tls) -> Iterator[ConnectProxy]:
    proxy = ConnectProxy(tls.context)
    yield proxy
    proxy.close()


@pytest.fixture
def slow_proxy(request: pytest.FixtureRequest) -> Iterator[ConnectProxy]:
    reply, secure = request.param
    proxy = ConnectProxy(request.getfixturevalue("tls").context if secure else None, reply)
    yield proxy
    proxy.close()


@pytest.fixture
def empty_tls_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report the end of a TLS connection as an empty read, as Python 3.11 does.

    After the socket beneath TLS is shut down, newer Python versions raise a
    broken pipe or an unexpected EOF on the next read, while 3.11 returns an
    empty read; with this fixture every version behaves as 3.11.
    """
    recv, recv_into = ssl.SSLSocket.recv, ssl.SSLSocket.recv_into

    def empty_recv(self: ssl.SSLSocket, buflen: int = 1024, flags: int = 0) -> bytes:
        try:
            return recv(self, buflen, flags)
        except (ConnectionError, ssl.SSLEOFError):
            return b""

    def empty_recv_into(
        self: ssl.SSLSocket, buffer: bytearray | memoryview, nbytes: int | None = None, flags: int = 0
    ) -> int:
        try:
            return recv_into(self, buffer, nbytes, flags)
        except (ConnectionError, ssl.SSLEOFError):
            return 0

    monkeypatch.setattr(ssl.SSLSocket, "recv", empty_recv)
    monkeypatch.setattr(ssl.SSLSocket, "recv_into", empty_recv_into)


def client_for(
    server: SlowServer,
    *,
    max_workers: int = 1,
    verify: bool | Path = True,
    proxy: ConnectProxy | None = None,
) -> AempsConn:
    # The target is reached through a CONNECT tunnel, so only https targets use the proxy.
    return AempsConn(
        url=server.url,
        timeout=Timeout(connect=TOTAL, read=TOTAL, total=TOTAL),
        retries=0,
        trust_env=False,
        max_workers=max_workers,
        verify=str(verify) if isinstance(verify, Path) else verify,
        proxies={"https": proxy.url} if proxy is not None else None,
    )


@pytest.mark.parametrize(
    "server",
    [
        pytest.param(({}, drip_body_with_length()), id="body-with-length"),
        pytest.param(({}, drip_body_until_close()), id="body-until-close"),
        pytest.param(({}, drip_headers()), id="headers"),
    ],
    indirect=True,
)
def test_a_slow_drip_stops_at_the_total_limit(server: SlowServer) -> None:
    with client_for(server) as client:
        started = time.monotonic()
        with pytest.raises(CimaTimeoutError) as info:
            client.medicamento.get(nregistro="51347")
        elapsed = time.monotonic() - started
    assert TOTAL - 0.05 <= elapsed < TOTAL + MARGIN, elapsed
    assert str(info.value) == f"GET medicamento: the total limit of {TOTAL:g}s per attempt was exceeded"
    # The connection is shut down, not left to drip in the background.
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize(
    "server",
    [pytest.param(({"pagina=1": page_one()}, drip_body_with_length()), id="page-2-drips")],
    indirect=True,
)
def test_a_slow_drip_in_a_prefetch_thread_stops_at_the_total_limit(server: SlowServer) -> None:
    with client_for(server, max_workers=2) as client:
        result = client.medicamentos.get(nombre="medicine")
        assert result.total == 201
        started = time.monotonic()
        with pytest.raises(PaginationError) as info:
            list(result)
        elapsed = time.monotonic() - started
    assert elapsed < TOTAL + MARGIN, elapsed
    assert info.value.page == 2
    assert isinstance(info.value.__cause__, CimaTimeoutError)
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize(
    "server",
    [
        pytest.param(({}, drip_body_with_length(), True), id="body-with-length"),
        pytest.param(({}, drip_body_until_close(), True), id="body-until-close"),
        pytest.param(({}, drip_headers(), True), id="headers"),
    ],
    indirect=True,
)
def test_a_slow_drip_over_tls_stops_at_the_total_limit(server: SlowServer, tls: Tls) -> None:
    # The socket is shut down beneath the TLS layer, which stays usable by the
    # reading thread: the read sees the end of the connection (an error, or an
    # empty read on Python 3.11), never an error of a closed TLS object.
    with client_for(server, verify=tls.certificate) as client:
        started = time.monotonic()
        with pytest.raises(CimaTimeoutError) as info:
            client.medicamento.get(nregistro="51347")
        elapsed = time.monotonic() - started
    assert TOTAL - 0.05 <= elapsed < TOTAL + MARGIN, elapsed
    assert str(info.value) == f"GET medicamento: the total limit of {TOTAL:g}s per attempt was exceeded"
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize(
    "server",
    [
        pytest.param(({}, drip_body_with_length(), True), id="body-with-length"),
        pytest.param(({}, drip_headers(), True), id="headers"),
    ],
    indirect=True,
)
def test_a_slow_drip_through_an_https_proxy_stops_at_the_total_limit(
    server: SlowServer, tls: Tls, https_proxy: ConnectProxy
) -> None:
    # TLS to the target runs inside the TLS connection to the proxy (urllib3's
    # SSLTransport); the deadline shuts down the socket beneath both layers.
    with client_for(server, verify=tls.certificate, proxy=https_proxy) as client:
        started = time.monotonic()
        with pytest.raises(CimaTimeoutError) as info:
            client.medicamento.get(nregistro="51347")
        elapsed = time.monotonic() - started
    assert TOTAL - 0.05 <= elapsed < TOTAL + MARGIN, elapsed
    assert str(info.value) == f"GET medicamento: the total limit of {TOTAL:g}s per attempt was exceeded"
    assert https_proxy.tunnels == [f"{LOOPBACK}:{server.port}"]
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize("server", [pytest.param(({}, page_one(), True), id="fast")], indirect=True)
def test_a_fast_tls_reply_is_unaffected(server: SlowServer, tls: Tls, https_proxy: ConnectProxy) -> None:
    # The same servers answer normally when nothing is slow, directly and through the proxy.
    for proxy in (None, https_proxy):
        with client_for(server, verify=tls.certificate, proxy=proxy) as client:
            assert client.medicamentos.get(nombre="medicine", pagina=1).total == 201
    assert len(https_proxy.tunnels) == 1


def expect_total_limit(client: AempsConn) -> None:
    """Fetch one medicine and check that the attempt stops, as a timeout, at the total limit."""
    started = time.monotonic()
    with pytest.raises(CimaTimeoutError) as info:
        client.medicamento.get(nregistro="51347")
    elapsed = time.monotonic() - started
    assert TOTAL - 0.05 <= elapsed < TOTAL + MARGIN, elapsed
    assert str(info.value) == f"GET medicamento: the total limit of {TOTAL:g}s per attempt was exceeded"


@pytest.mark.parametrize(
    "server",
    [
        pytest.param(({}, drip_body_with_length(), True), id="body-with-length"),
        pytest.param(({}, drip_body_until_close(), True), id="body-until-close"),
        pytest.param(({}, drip_headers(), True), id="headers"),
    ],
    indirect=True,
)
@pytest.mark.parametrize("through_a_proxy", [False, True], ids=["direct", "https-proxy"])
@pytest.mark.usefixtures("empty_tls_reads")
def test_an_empty_tls_read_at_the_total_limit_is_still_a_timeout(
    server: SlowServer, tls: Tls, https_proxy: ConnectProxy, through_a_proxy: bool
) -> None:
    # A truncated status line, header or body is never returned as a response.
    proxy = https_proxy if through_a_proxy else None
    with client_for(server, verify=tls.certificate, proxy=proxy) as client:
        expect_total_limit(client)
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize(
    "server",
    [
        pytest.param(({}, drip_location(b"http://", b"a" * DRIP_BYTES)), id="another-host"),
        pytest.param(({}, drip_location(b"http://[", b"::" + b"1" * DRIP_BYTES)), id="invalid-url"),
    ],
    indirect=True,
)
def test_a_location_cut_short_at_the_total_limit_is_a_timeout(server: SlowServer) -> None:
    # Cut short, the header is refused as a redirect; the cause is the total limit.
    with client_for(server) as client:
        started = time.monotonic()
        with pytest.raises(CimaTimeoutError) as info:
            client.medicamento.get(nregistro="51347")
        elapsed = time.monotonic() - started
    assert TOTAL - 0.05 <= elapsed < TOTAL + MARGIN, elapsed
    assert isinstance(info.value.__cause__, RedirectError)
    assert server.client_gone.wait(1.0)


@pytest.mark.parametrize("server", [pytest.param(({}, page_one(), True), id="fast")], indirect=True)
@pytest.mark.parametrize(
    "slow_proxy",
    [
        pytest.param((drip_connect_status(), False), id="http-proxy-status-line"),
        pytest.param((drip_connect_headers(), False), id="http-proxy-headers"),
        pytest.param((drip_connect_status(), True), id="https-proxy-status-line"),
        pytest.param((drip_connect_headers(), True), id="https-proxy-headers"),
    ],
    indirect=True,
)
@pytest.mark.parametrize("empty_reads", [False, True], ids=["tls-errors", "empty-tls-reads"])
def test_a_slow_proxy_tunnel_stops_at_the_total_limit(
    request: pytest.FixtureRequest, server: SlowServer, tls: Tls, slow_proxy: ConnectProxy, empty_reads: bool
) -> None:
    # The proxy answers CONNECT one byte at a time: the connection is set up
    # under the total limit too, before any request reaches CIMA.
    if empty_reads:
        request.getfixturevalue("empty_tls_reads")
    with client_for(server, verify=tls.certificate, proxy=slow_proxy) as client:
        expect_total_limit(client)
    assert slow_proxy.tunnels == [f"{LOOPBACK}:{server.port}"]
    assert slow_proxy.client_gone.wait(1.0)
