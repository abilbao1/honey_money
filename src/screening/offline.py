"""Offline guard: blocks network access while FAST runs against local snapshots."""

import socket
from typing import Optional


class OfflineIsolationError(RuntimeError):
    """Raised when an unauthorized live network call is attempted during offline analytical runtime."""
    pass


class OfflineNetworkGuard:
    """Context manager enforcing strict offline network isolation.

    Intercepts socket.socket.connect, socket.create_connection,
    urllib.request.urlopen, and requests.sessions.Session.request,
    raising OfflineIsolationError if live network access is attempted.
    """

    DEFAULT_MESSAGE = (
        "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Live network access is prohibited during offline analytical runtime."
    )

    def __init__(self, message: Optional[str] = None, allow_loopback: bool = True):
        self.message = message or self.DEFAULT_MESSAGE
        self.allow_loopback = allow_loopback
        self._orig_socket_connect = None
        self._orig_create_connection = None
        self._orig_urlopen = None
        self._orig_requests_request = None

    def __enter__(self):
        import socket
        import urllib.request

        self._orig_socket_connect = socket.socket.connect
        orig_conn = self._orig_socket_connect
        allow_loop = self.allow_loopback

        def _blocked_connect(sock_self, address, *args, **kwargs):
            if allow_loop and isinstance(address, tuple) and len(address) >= 2:
                host = address[0]
                if host in ("127.0.0.1", "::1", "localhost"):
                    return orig_conn(sock_self, address, *args, **kwargs)
            raise OfflineIsolationError(self.message)

        socket.socket.connect = _blocked_connect

        if hasattr(socket, "create_connection"):
            self._orig_create_connection = socket.create_connection

            def _blocked_create_connection(address, *args, **kwargs):
                if allow_loop and isinstance(address, tuple) and len(address) >= 2:
                    host = address[0]
                    if host in ("127.0.0.1", "::1", "localhost"):
                        return self._orig_create_connection(address, *args, **kwargs)
                raise OfflineIsolationError(self.message)

            socket.create_connection = _blocked_create_connection

        self._orig_urlopen = urllib.request.urlopen

        def _blocked_urlopen(*args, **kwargs):
            raise OfflineIsolationError(self.message)

        urllib.request.urlopen = _blocked_urlopen

        try:
            import requests.sessions
            self._orig_requests_request = requests.sessions.Session.request

            def _blocked_request(*args, **kwargs):
                raise OfflineIsolationError(self.message)

            requests.sessions.Session.request = _blocked_request
        except ImportError:
            pass

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        import socket
        import urllib.request

        if self._orig_socket_connect is not None:
            socket.socket.connect = self._orig_socket_connect
        if self._orig_create_connection is not None:
            socket.create_connection = self._orig_create_connection
        if self._orig_urlopen is not None:
            urllib.request.urlopen = self._orig_urlopen

        try:
            import requests.sessions
            if self._orig_requests_request is not None:
                requests.sessions.Session.request = self._orig_requests_request
        except ImportError:
            pass

        return False
