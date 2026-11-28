"""Hard total deadline of one request attempt.

The connect and read timeouts of a socket bound each single operation, so a
server that sends one byte just before every read timeout could keep an attempt
alive for a very long time, while the status line, the headers or the body are
still arriving. :class:`AttemptDeadline` closes that gap. While an attempt runs,
every connection it uses registers with it, and when the total limit is reached
a timer shuts the sockets of those connections down. That interrupts a read in
progress at once, whatever the phase of the attempt: a new connection registers
as soon as its socket is open, so the tunnel through a proxy (the ``CONNECT``
exchange) and the TLS handshakes are bounded too, and so is the response.

Only the operating-system socket is shut down, never the TLS layer above it:
the TLS state belongs to the thread that reads the response, and changing it
from the timer thread would race with that read. A read interrupted this way
sees the end of the connection. It fails as a broken read, or, where the TLS
layer reports an unexpected end of the connection as an empty read (Python
3.11), it ends early; the transport then reports the attempt as timed out from
the expired deadline.

A connection is released from the deadline before it returns to the pool, under
the same lock that the timer uses, so the timer never touches a connection that
another request may already be using. The pool and connection classes that do
the registration are installed by :class:`DeadlineAdapter`.
"""

from __future__ import annotations

import contextlib
import logging
import socket
import threading
from collections.abc import Callable
from types import TracebackType
from typing import TYPE_CHECKING, Any

from requests.adapters import DEFAULT_POOLBLOCK, HTTPAdapter
from urllib3 import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.poolmanager import PoolManager
from urllib3.util.ssltransport import SSLTransport

if TYPE_CHECKING:
    from urllib3._base_connection import BaseHTTPConnection

__all__ = ["AttemptDeadline", "DeadlineAdapter"]

logger = logging.getLogger("aempsconn")

_active = threading.local()

# A TLS connection tunnelled through an https proxy is an SSLTransport over the
# SSLSocket of the proxy connection. urllib3 nests no deeper; the bound only
# ends the search through wrappers it does not know.
_MAX_WRAPPERS = 4


def _current() -> AttemptDeadline | None:
    deadline: AttemptDeadline | None = getattr(_active, "deadline", None)
    return deadline


def _raw_socket(sock: object) -> socket.SocketType | None:
    """Return the operating-system socket beneath ``sock``, if any.

    :data:`socket.SocketType` is the built-in socket type that every socket
    object derives from, :class:`ssl.SSLSocket` included. urllib3's
    :class:`~urllib3.util.ssltransport.SSLTransport`, used for TLS inside the
    tunnel of an https proxy, keeps the socket it wraps in ``socket``.
    """
    for _ in range(_MAX_WRAPPERS):
        if isinstance(sock, socket.SocketType):
            return sock
        sock = getattr(sock, "socket", None)
    return None


def _duplicate(sock: socket.socket) -> socket.socket | None:
    """Return a new socket object for the connection of ``sock``, or ``None``.

    Wrapping a socket in TLS detaches the original object from its connection,
    before the handshake, so it can no longer shut the connection down. A
    duplicate keeps its own file descriptor and still can.
    """
    try:
        return sock.dup()
    except OSError:
        # No file descriptor is left; the original socket is watched instead.
        return None


def _close(sock: socket.socket | None) -> None:
    if sock is not None:
        with contextlib.suppress(OSError):
            sock.close()


def _unwatch(connection: _Guarded) -> None:
    """Forget the deadline of ``connection`` and close the duplicate it was watched through."""
    spare = connection.spare
    connection.deadline = None
    connection.watched = None
    connection.spare = None
    _close(spare)


def _abort(connection: _Guarded) -> None:
    """Shut the socket of ``connection`` down, waking up any blocked read."""
    raw = _raw_socket(connection.watched)
    if raw is None:
        return
    try:
        # The built-in method acts on the file descriptor only. SSLSocket's
        # own shutdown() also discards the TLS state, which the reading thread
        # may be using at this very moment.
        socket.SocketType.shutdown(raw, socket.SHUT_RDWR)
    except OSError:
        # The socket is already closed or disconnected: nothing is waiting on it.
        return


def _abort_safely(connection: _Guarded) -> None:
    """Abort ``connection``; a failure is logged and never stops the caller."""
    try:
        _abort(connection)
    except Exception as err:  # the timer thread must go on with the other connections
        logger.debug("a connection could not be aborted at the total limit (%s)", type(err).__name__)


class AttemptDeadline:
    """The total time limit of one attempt, enforced on its sockets.

    Use it as a context manager around the attempt, in the thread that sends
    the requests. Connections opened or reused inside the block register with
    it; the timer starts with the first registration, so an attempt that never
    reaches the network (for example a mocked adapter) starts no thread.

    Args:
        deadline: The moment the attempt must end, on the ``clock`` scale.
        clock: Returns the current time in seconds (monotonic).
    """

    def __init__(self, deadline: float, clock: Callable[[], float]) -> None:
        """Create the deadline; nothing runs until a connection registers."""
        self._deadline = deadline
        self._clock = clock
        self._lock = threading.Lock()
        self._connections: set[_Guarded] = set()
        self._timer: threading.Timer | None = None
        self._expired = False
        self._finished = False
        self._previous: AttemptDeadline | None = None

    @property
    def expired(self) -> bool:
        """Whether the limit was reached and the sockets were shut down."""
        return self._expired

    def __enter__(self) -> AttemptDeadline:
        """Make this deadline the one of the current thread."""
        self._previous = _current()
        _active.deadline = self
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop the timer and forget the connections of the attempt."""
        with self._lock:
            self._finished = True
            if self._timer is not None:
                self._timer.cancel()
            for connection in self._connections:
                if connection.deadline is self:
                    _unwatch(connection)
            self._connections.clear()
        _active.deadline = self._previous

    def attach(self, connection: _Guarded, opened: socket.socket | None = None) -> None:
        """Register a connection of the attempt.

        Args:
            connection: The connection.
            opened: The socket that ``connection`` has just opened, before any
                tunnel or TLS handshake; it is watched through a duplicate
                until the request is sent. ``None`` when the connection has
                just sent a request: its current socket is watched from then on.

        A connection still registered with another, unfinished attempt is
        released from it first, so that only its current attempt can abort it.
        """
        previous = connection.deadline
        if previous is not None and previous is not self:
            previous.release(connection)
        with self._lock:
            if self._finished:
                return
            self._connections.add(connection)
            connection.deadline = self
            spare = connection.spare
            if opened is None:
                connection.spare = None
                # http.client forgets the socket once a "Connection: close"
                # response starts, while the body is still read from it.
                connection.watched = connection.sock
            else:
                connection.spare = _duplicate(opened)
                connection.watched = connection.spare or opened
            _close(spare)
            if self._expired:
                _abort_safely(connection)
                return
            if self._timer is None:
                delay = max(0.0, self._deadline - self._clock())
                self._timer = threading.Timer(delay, self._expire)
                self._timer.name = "aempsconn-deadline"
                self._timer.daemon = True
                self._timer.start()

    def release(self, connection: _Guarded) -> None:
        """Unregister a connection that goes back to the pool."""
        with self._lock:
            self._connections.discard(connection)
            if connection.deadline is self:
                _unwatch(connection)

    def close_connections(self) -> None:
        """Close every connection of the attempt; an aborted connection cannot be reused.

        Call it from the thread of the attempt, after its read failed.
        """
        with self._lock:
            owned = [connection for connection in self._connections if connection.deadline is self]
        for connection in owned:
            try:
                connection.close()
            except Exception as err:  # closing is best effort; the attempt has already failed
                logger.debug("a connection could not be closed after the total limit (%s)", type(err).__name__)

    def _expire(self) -> None:
        with self._lock:
            if self._finished:
                return
            self._expired = True
            for connection in self._connections:
                if connection.deadline is self:
                    _abort_safely(connection)


class _Guarded(HTTPConnection):
    """Connection that registers with the deadline of the current attempt."""

    deadline: AttemptDeadline | None = None
    watched: socket.socket | SSLTransport | None = None
    spare: socket.socket | None = None

    def _new_conn(self) -> socket.socket:
        """Open the socket, then register with the deadline of the current attempt.

        Opening the socket is bounded by the connect timeout; from here on the
        deadline also bounds the tunnel through a proxy and the TLS handshakes.
        """
        sock = super()._new_conn()
        current = _current()
        if current is not None:
            current.attach(self, sock)
        return sock

    def request(self, *args: Any, **kwargs: Any) -> None:
        """Send the request, then register with the deadline of the current attempt.

        A reused connection registers here; a new one already registered when
        its socket was opened, and from here on is watched through its current
        socket while the response is read.
        """
        super().request(*args, **kwargs)
        current = _current()
        if current is not None:
            current.attach(self)


class _GuardedHTTPS(_Guarded, HTTPSConnection):
    """HTTPS connection that registers with the deadline of the current attempt."""


def _release(connection: BaseHTTPConnection | None) -> None:
    if isinstance(connection, _Guarded):
        owner = connection.deadline
        if owner is not None:
            owner.release(connection)


class _GuardedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _Guarded

    def _put_conn(self, conn: BaseHTTPConnection | None) -> None:
        _release(conn)
        super()._put_conn(conn)


class _GuardedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _GuardedHTTPS

    def _put_conn(self, conn: BaseHTTPConnection | None) -> None:
        _release(conn)
        super()._put_conn(conn)


def _install(manager: PoolManager) -> None:
    manager.pool_classes_by_scheme = {"http": _GuardedHTTPPool, "https": _GuardedHTTPSPool}


class DeadlineAdapter(HTTPAdapter):
    """Transport adapter whose connections honour :class:`AttemptDeadline`.

    Direct connections and http or https proxies are covered, from the
    ``CONNECT`` exchange of a tunnel to TLS tunnelled through an https proxy.
    SOCKS proxies keep the connection classes of their own pools; with them
    only the per-operation timeouts apply.
    """

    def init_poolmanager(
        self,
        connections: int,
        maxsize: int,
        block: bool = DEFAULT_POOLBLOCK,
        **pool_kwargs: Any,
    ) -> None:
        """Create the pool manager with the deadline-aware pool classes."""
        super().init_poolmanager(connections, maxsize, block, **pool_kwargs)
        _install(self.poolmanager)

    def proxy_manager_for(self, proxy: str, **proxy_kwargs: Any) -> PoolManager:
        """Return the proxy manager of ``proxy`` with the deadline-aware pool classes."""
        manager: PoolManager = super().proxy_manager_for(proxy, **proxy_kwargs)
        if not proxy.lower().startswith("socks"):
            _install(manager)
        return manager
