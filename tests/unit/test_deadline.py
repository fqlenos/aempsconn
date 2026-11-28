"""Unit tests for the attempt deadline (socket pairs only; no network)."""

from __future__ import annotations

import logging
import socket
import ssl
import threading
import time
from collections.abc import Callable, Iterator

import pytest
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection
from urllib3.poolmanager import PoolManager
from urllib3.util.ssltransport import SSLTransport

from aempsconn.http import deadline as deadline_module
from aempsconn.http.deadline import (
    AttemptDeadline,
    DeadlineAdapter,
    _abort,
    _duplicate,
    _Guarded,
    _GuardedHTTPPool,
    _GuardedHTTPS,
    _GuardedHTTPSPool,
    _raw_socket,
    _release,
)


@pytest.fixture
def pair() -> Iterator[tuple[socket.socket, socket.socket]]:
    left, right = socket.socketpair()
    yield left, right
    left.close()
    right.close()


def connection_on(sock: socket.socket | None) -> _Guarded:
    connection = _Guarded("cima.aemps.es", 80)
    connection.sock = sock
    return connection


def is_shut_down(peer: socket.socket) -> bool:
    peer.settimeout(1.0)
    return peer.recv(1) == b""


def test_the_timer_starts_with_the_first_connection(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    with AttemptDeadline(time.monotonic() + 0.05, time.monotonic) as deadline:
        assert deadline._timer is None
        connection = connection_on(left)
        deadline.attach(connection)
        assert deadline._timer is not None
        assert deadline._timer.daemon
        assert deadline._timer.name == "aempsconn-deadline"
        assert is_shut_down(right)
        assert deadline.expired
    assert connection.deadline is None
    assert connection.watched is None


def test_a_connection_attached_after_expiry_is_aborted_at_once(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    with AttemptDeadline(time.monotonic() - 1, time.monotonic) as deadline:
        deadline._expire()
        deadline.attach(connection_on(left))
        assert is_shut_down(right)


def test_nothing_happens_after_the_attempt_ends(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    deadline = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with deadline:
        deadline.attach(connection_on(left))
    timer = deadline._timer
    assert timer is not None
    timer.join(1.0)
    assert not timer.is_alive()
    late = connection_on(left)
    deadline.attach(late)
    deadline._expire()
    assert late.deadline is None
    assert not deadline.expired
    right.setblocking(False)
    with pytest.raises(BlockingIOError):
        right.recv(1)


def test_a_released_connection_is_never_aborted(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        connection = connection_on(left)
        deadline.attach(connection)
        deadline.release(connection)
        assert (connection.deadline, connection.watched) == (None, None)
        deadline._expire()
    right.setblocking(False)
    with pytest.raises(BlockingIOError):
        right.recv(1)


def test_releasing_a_connection_of_another_deadline_keeps_it(pair: tuple[socket.socket, socket.socket]) -> None:
    left, _ = pair
    first = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    second = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with first, second:
        connection = connection_on(left)
        second.attach(connection)
        first.release(connection)
        assert connection.deadline is second


def test_the_thread_deadline_is_restored() -> None:
    outer = AttemptDeadline(0.0, time.monotonic)
    inner = AttemptDeadline(0.0, time.monotonic)
    assert deadline_module._current() is None
    with outer:
        with inner:
            assert deadline_module._current() is inner
        assert deadline_module._current() is outer
    assert deadline_module._current() is None


def test_the_deadline_belongs_to_one_thread() -> None:
    seen: list[AttemptDeadline | None] = []
    with AttemptDeadline(0.0, time.monotonic):
        worker = threading.Thread(target=lambda: seen.append(deadline_module._current()))
        worker.start()
        worker.join()
    assert seen == [None]


def test_abort_tolerates_missing_and_closed_sockets() -> None:
    _abort(connection_on(None))
    closed = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection = connection_on(closed)
    connection.watched = closed
    closed.close()
    _abort(connection)


@pytest.mark.parametrize(
    ("pool_class", "connection_class"),
    [(_GuardedHTTPPool, _Guarded), (_GuardedHTTPSPool, _GuardedHTTPS)],
)
def test_pools_release_connections_before_reuse(
    pool_class: type[_GuardedHTTPPool] | type[_GuardedHTTPSPool],
    connection_class: type[_Guarded],
    pair: tuple[socket.socket, socket.socket],
) -> None:
    pool = pool_class("cima.aemps.es", maxsize=1)
    connection = pool._get_conn()
    assert isinstance(connection, connection_class)
    connection.sock = pair[0]
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection)
        pool._put_conn(connection)
        assert connection.deadline is None
        assert connection not in deadline._connections
    pool._put_conn(None)
    pool.close()


def test_the_adapter_installs_the_pool_classes() -> None:
    adapter = DeadlineAdapter()
    try:
        assert adapter.poolmanager.pool_classes_by_scheme == {"http": _GuardedHTTPPool, "https": _GuardedHTTPSPool}
        manager = adapter.proxy_manager_for("http://proxy.example:3128")
        assert manager.pool_classes_by_scheme == {"http": _GuardedHTTPPool, "https": _GuardedHTTPSPool}
    finally:
        adapter.close()


def test_socks_proxies_keep_their_own_pool_classes(monkeypatch: pytest.MonkeyPatch) -> None:
    socks_manager = PoolManager()
    original = dict(socks_manager.pool_classes_by_scheme)

    def fake_proxy_manager_for(self: HTTPAdapter, proxy: str, **kwargs: object) -> PoolManager:
        return socks_manager

    monkeypatch.setattr(HTTPAdapter, "proxy_manager_for", fake_proxy_manager_for)
    adapter = DeadlineAdapter()
    try:
        assert adapter.proxy_manager_for("socks5://proxy.example:1080") is socks_manager
        assert socks_manager.pool_classes_by_scheme == original
    finally:
        adapter.close()


def test_one_timer_serves_every_connection_of_the_attempt() -> None:
    first_pair, second_pair = socket.socketpair(), socket.socketpair()
    try:
        with AttemptDeadline(time.monotonic() + 0.05, time.monotonic) as deadline:
            deadline.attach(connection_on(first_pair[0]))
            timer = deadline._timer
            deadline.attach(connection_on(second_pair[0]))
            assert deadline._timer is timer
            assert is_shut_down(first_pair[1])
            assert is_shut_down(second_pair[1])
    finally:
        for sock in (*first_pair, *second_pair):
            sock.close()


def test_ending_an_attempt_keeps_connections_taken_over_by_another(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    first = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    second = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    connection = connection_on(pair[0])
    with second:
        with first:
            first.attach(connection)
            second.attach(connection)
        assert connection.deadline is second
        assert connection.watched is pair[0]
    assert connection.deadline is None


@pytest.mark.parametrize("inside_an_attempt", [True, False])
def test_a_sent_request_registers_with_the_current_attempt(
    pair: tuple[socket.socket, socket.socket], inside_an_attempt: bool
) -> None:
    left, right = pair
    connection = connection_on(left)
    deadline = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    if inside_an_attempt:
        with deadline:
            connection.request("GET", "/cima/rest/medicamentos")
            assert connection in deadline._connections
            assert connection.watched is left
    else:
        connection.request("GET", "/cima/rest/medicamentos")
        assert connection.deadline is None
    right.settimeout(1.0)
    assert right.recv(1024).startswith(b"GET /cima/rest/medicamentos HTTP/1.1\r\n")


def client_tls_socket(sock: socket.socket) -> ssl.SSLSocket:
    """Wrap ``sock`` in client TLS without a handshake: the TLS object exists at once."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context.wrap_socket(sock, do_handshake_on_connect=False)


def tls_state(sock: ssl.SSLSocket) -> object:
    """The private TLS object of ``sock``, which SSLSocket.shutdown() would discard."""
    return vars(sock).get("_sslobj")


class Wrapper:
    """A socket wrapper unknown to the deadline, which keeps its inner socket in ``socket``."""

    def __init__(self, inner: object) -> None:
        self.socket = inner


def watching(sock: socket.socket | SSLTransport) -> _Guarded:
    """A connection whose response is read from ``sock``, as after ``attach``."""
    connection = connection_on(None)
    connection.watched = sock
    return connection


def tunnelled(inner: socket.socket) -> SSLTransport:
    """An SSLTransport over ``inner``, built without its TLS handshake."""
    transport = SSLTransport.__new__(SSLTransport)
    transport.socket = inner
    return transport


def test_abort_keeps_the_tls_state_of_an_ssl_socket(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    secure = client_tls_socket(left)
    try:
        assert tls_state(secure) is not None
        _abort(watching(secure))
        # Only the file descriptor is shut down; the reading thread keeps a valid TLS object.
        assert tls_state(secure) is not None
        assert is_shut_down(right)
    finally:
        secure.close()


def ends_the_connection(read: Callable[[], bytes | int]) -> bool:
    """Whether ``read`` sees the end of the connection: an empty read, or a socket error.

    Python 3.11 reports an unexpected end of a TLS connection as an empty read;
    later versions raise a broken pipe or a reset, and OpenSSL may raise its own
    error, all of them OSError. A closed or unwrapped TLS object (ValueError) or a
    missing one (AttributeError) is not caught, and fails the test.
    """
    try:
        received = read()
    except OSError:
        return True
    return received in (b"", 0)


def fails_at_the_socket(operation: Callable[[], object]) -> bool:
    """Whether ``operation`` fails with a socket error (a broken pipe, a reset, a TLS error, ...)."""
    try:
        operation()
    except OSError:
        return True
    return False


TLS_READS: dict[str, Callable[[ssl.SSLSocket], Callable[[], bytes | int]]] = {
    "recv": lambda secure: lambda: secure.recv(1),
    "recv_into": lambda secure: lambda: secure.recv_into(bytearray(1)),
    "read": lambda secure: lambda: secure.read(1),
}


@pytest.mark.parametrize("read", list(TLS_READS))
@pytest.mark.parametrize("handshake_first", [True, False])
def test_tls_through_an_aborted_socket_sees_the_end_of_the_connection(
    pair: tuple[socket.socket, socket.socket], read: str, handshake_first: bool
) -> None:
    left, _ = pair
    secure = client_tls_socket(left)
    try:
        _abort(watching(secure))
        if handshake_first:
            # A handshake must send data, which a shut-down socket refuses.
            assert fails_at_the_socket(secure.do_handshake)
        assert ends_the_connection(TLS_READS[read](secure))
        assert tls_state(secure) is not None
    finally:
        secure.close()


def test_the_end_of_the_connection_is_an_empty_read_or_a_socket_error() -> None:
    def fails(error: Exception) -> Callable[[], bytes]:
        def read() -> bytes:
            raise error

        return read

    assert ends_the_connection(lambda: b"")
    assert ends_the_connection(lambda: 0)
    assert ends_the_connection(fails(BrokenPipeError()))
    assert ends_the_connection(fails(ssl.SSLEOFError()))
    assert not ends_the_connection(lambda: b"x")
    assert fails_at_the_socket(fails(ConnectionResetError()))
    assert not fails_at_the_socket(lambda: b"")
    with pytest.raises(ValueError, match="closed"):
        ends_the_connection(fails(ValueError("closed")))


def test_abort_reaches_the_socket_beneath_an_ssl_transport(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    _abort(watching(tunnelled(left)))
    assert is_shut_down(right)


def test_abort_reaches_the_socket_beneath_tls_inside_a_tls_proxy_tunnel(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    left, right = pair
    proxy_tls = client_tls_socket(left)
    try:
        _abort(watching(tunnelled(proxy_tls)))
        assert tls_state(proxy_tls) is not None
        assert is_shut_down(right)
    finally:
        proxy_tls.close()


def test_the_raw_socket_lookup_stops_at_unknown_wrappers(pair: tuple[socket.socket, socket.socket]) -> None:
    left, _ = pair
    assert _raw_socket(None) is None
    assert _raw_socket(left) is left
    assert _raw_socket(tunnelled(left)) is left
    assert _raw_socket(Wrapper(Wrapper(Wrapper(left)))) is left
    # A deeper chain than urllib3 ever builds is not followed.
    assert _raw_socket(Wrapper(Wrapper(Wrapper(Wrapper(left))))) is None
    assert _raw_socket(Wrapper(None)) is None
    assert _raw_socket(SSLTransport.__new__(SSLTransport)) is None
    assert _raw_socket(object()) is None


def test_expiry_goes_on_past_a_connection_that_cannot_be_aborted(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, pair: tuple[socket.socket, socket.socket]
) -> None:
    left, right = pair
    broken = connection_on(None)
    healthy = connection_on(left)
    attempted: list[_Guarded] = []
    real_abort = deadline_module._abort

    def abort(connection: _Guarded) -> None:
        attempted.append(connection)
        if connection is broken:
            raise AttributeError("'Wrapper' object has no attribute 'shutdown'")
        real_abort(connection)

    monkeypatch.setattr(deadline_module, "_abort", abort)
    caplog.set_level(logging.DEBUG, logger="aempsconn")
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(broken)
        deadline.attach(healthy)
        deadline._expire()
        assert deadline.expired
    assert set(attempted) == {broken, healthy}
    assert is_shut_down(right)
    [record] = caplog.records
    assert record.levelno == logging.DEBUG
    assert record.getMessage() == "a connection could not be aborted at the total limit (AttributeError)"
    assert record.exc_info is None


def test_a_failing_abort_after_expiry_never_reaches_the_request(
    monkeypatch: pytest.MonkeyPatch, pair: tuple[socket.socket, socket.socket]
) -> None:
    def abort(connection: _Guarded) -> None:
        raise ValueError("broken wrapper")

    monkeypatch.setattr(deadline_module, "_abort", abort)
    with AttemptDeadline(time.monotonic() - 1, time.monotonic) as deadline:
        deadline._expire()
        connection = connection_on(pair[0])
        deadline.attach(connection)
        assert connection.deadline is deadline


def test_the_timer_thread_survives_a_failing_abort(
    monkeypatch: pytest.MonkeyPatch, pair: tuple[socket.socket, socket.socket]
) -> None:
    failures: list[threading.ExceptHookArgs] = []
    monkeypatch.setattr(threading, "excepthook", failures.append)

    def abort(connection: _Guarded) -> None:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(deadline_module, "_abort", abort)
    with AttemptDeadline(time.monotonic() + 0.01, time.monotonic) as deadline:
        deadline.attach(connection_on(pair[0]))
        timer = deadline._timer
        assert timer is not None
        timer.join(1.0)
        assert deadline.expired
    assert failures == []


def test_expiry_skips_a_connection_owned_by_another_attempt(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    first = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    second = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with second, first:
        connection = connection_on(left)
        first.attach(connection)
        # A stale entry: the connection now belongs to the second attempt.
        connection.deadline = second
        first._expire()
    right.setblocking(False)
    with pytest.raises(BlockingIOError):
        right.recv(1)


def test_attaching_takes_the_connection_over_from_its_previous_attempt(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    left, right = pair
    first = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    second = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with second, first:
        connection = connection_on(left)
        first.attach(connection)
        second.attach(connection)
        assert connection not in first._connections
        assert connection in second._connections
        assert connection.deadline is second
        first._expire()
        right.setblocking(False)
        with pytest.raises(BlockingIOError):
            right.recv(1)
        second._expire()
        assert is_shut_down(right)


def test_attaching_again_to_the_same_attempt_keeps_the_connection(pair: tuple[socket.socket, socket.socket]) -> None:
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        connection = connection_on(pair[0])
        deadline.attach(connection)
        deadline.attach(connection)
        assert deadline._connections == {connection}
        assert connection.deadline is deadline


def test_release_ignores_connections_without_an_attempt(pair: tuple[socket.socket, socket.socket]) -> None:
    _release(None)
    connection = connection_on(pair[0])
    _release(connection)
    assert connection.deadline is None
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection)
        _release(connection)
        assert connection not in deadline._connections
        assert connection.deadline is None


def test_close_connections_closes_only_the_connections_of_the_attempt(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    closed: list[str] = []
    owned, failing, stale = connection_on(None), connection_on(None), connection_on(None)

    def fail() -> None:
        raise OSError("already gone")

    monkeypatch.setattr(owned, "close", lambda: closed.append("owned"))
    monkeypatch.setattr(failing, "close", fail)
    monkeypatch.setattr(stale, "close", lambda: closed.append("stale"))
    caplog.set_level(logging.DEBUG, logger="aempsconn")
    other = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        for connection in (owned, failing, stale):
            deadline.attach(connection)
        stale.deadline = other
        deadline.close_connections()
    assert closed == ["owned"]
    [record] = caplog.records
    assert record.levelno == logging.DEBUG
    assert record.getMessage() == "a connection could not be closed after the total limit (OSError)"
    assert record.exc_info is None


# --- registration while the connection is set up ---------------------------------


def unregistered(connection: _Guarded) -> bool:
    """Whether ``connection`` belongs to no attempt and watches no socket."""
    return connection.deadline is None and connection.watched is None and connection.spare is None


@pytest.fixture
def opened_sockets(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[socket.socket, socket.socket]]]:
    """Make every new connection open one end of a fresh socket pair; the pairs are listed."""
    pairs: list[tuple[socket.socket, socket.socket]] = []

    def new_conn(self: object) -> socket.socket:
        pairs.append(socket.socketpair())
        return pairs[-1][0]

    monkeypatch.setattr(HTTPConnection, "_new_conn", new_conn)
    yield pairs
    for left, right in pairs:
        left.close()
        right.close()


@pytest.mark.parametrize("connection_class", [_Guarded, _GuardedHTTPS])
def test_a_new_connection_registers_as_soon_as_its_socket_is_open(
    opened_sockets: list[tuple[socket.socket, socket.socket]], connection_class: type[_Guarded]
) -> None:
    connection = connection_class("cima.aemps.es", 443)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        opened = connection._new_conn()
        [(left, _)] = opened_sockets
        assert opened is left
        assert connection in deadline._connections
        assert connection.deadline is deadline
        # Watched through a duplicate of its own: TLS detaches the opened socket object.
        spare = connection.spare
        assert spare is not None
        assert connection.watched is spare
        assert spare.fileno() not in (-1, left.fileno())
    assert unregistered(connection)
    assert spare.fileno() == -1


def test_a_new_connection_outside_an_attempt_registers_nowhere(
    opened_sockets: list[tuple[socket.socket, socket.socket]],
) -> None:
    connection = _Guarded("cima.aemps.es", 80)
    assert connection._new_conn() is opened_sockets[0][0]
    assert unregistered(connection)


def test_a_connection_being_set_up_is_aborted_beneath_tls(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    connection = connection_on(None)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection, left)
        # A TLS handshake (to a proxy or to CIMA) wraps the opened socket and detaches it.
        secure = client_tls_socket(left)
        try:
            assert left.fileno() == -1
            deadline._expire()
            assert is_shut_down(right)
            assert ends_the_connection(lambda: secure.recv(1))
        finally:
            secure.close()


def test_sending_the_request_switches_to_the_current_socket(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    connection = connection_on(left)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection, left)
        spare = connection.spare
        assert spare is not None
        connection.request("GET", "/cima/rest/medicamentos")
        assert connection.watched is left
        assert connection.spare is None
        assert spare.fileno() == -1
        assert connection in deadline._connections
    right.settimeout(1.0)
    assert right.recv(1024).startswith(b"GET /cima/rest/medicamentos HTTP/1.1\r\n")


def test_a_connection_released_while_being_set_up_closes_its_duplicate(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    left, right = pair
    connection = connection_on(None)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection, left)
        spare = connection.spare
        assert spare is not None
        deadline.release(connection)
        assert unregistered(connection)
        assert spare.fileno() == -1
        deadline._expire()
    right.setblocking(False)
    with pytest.raises(BlockingIOError):
        right.recv(1)


def test_a_connection_set_up_after_expiry_is_aborted_at_once(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    with AttemptDeadline(time.monotonic() - 1, time.monotonic) as deadline:
        deadline._expire()
        deadline.attach(connection_on(None), left)
        assert is_shut_down(right)


def test_a_connection_set_up_after_the_attempt_registers_nowhere(pair: tuple[socket.socket, socket.socket]) -> None:
    deadline = AttemptDeadline(time.monotonic() + 60, time.monotonic)
    with deadline:
        pass
    connection = connection_on(None)
    deadline.attach(connection, pair[0])
    assert unregistered(connection)


def test_without_a_duplicate_the_opened_socket_is_watched(pair: tuple[socket.socket, socket.socket]) -> None:
    left, right = pair
    closed = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    closed.close()
    assert _duplicate(closed) is None
    connection = connection_on(None)
    with AttemptDeadline(time.monotonic() + 60, time.monotonic) as deadline:
        deadline.attach(connection, left)
        spare = connection.spare
        assert spare is not None
        # Another connection set-up of the same attempt, with no file descriptor left.
        deadline.attach(connection, closed)
        assert spare.fileno() == -1
        assert (connection.watched, connection.spare) == (closed, None)
        connection.watched = left
        deadline._expire()
        assert is_shut_down(right)
