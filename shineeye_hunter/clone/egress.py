"""A local egress guard for the scanner's browser: only public addresses get through.

A forwarded link can point at a public page that then redirects to, or loads
from, ``http://169.254.169.254/`` (cloud metadata), ``localhost`` or the
private network; DNS can also change between a check and the browser's own
lookup (DNS rebinding). Checking the first URL once is not enough.

So when a scan is ``public_only``, Chromium is started with this proxy as its
only way out. Every connection the page makes (the page itself, redirects,
scripts, images, fetch/XHR, WebSockets, the favicon) arrives here as a proxy
request. The proxy resolves the host itself, refuses the connection unless
*every* address is public, and then connects to the exact address it checked,
so there is no second lookup to rebind. Refusals get ``403`` and are recorded
(host and port only, never the path).

It is a plain HTTP proxy: ``CONNECT host:port`` for HTTPS and WebSockets, and
absolute-form requests for plain HTTP. TLS stays end to end between Chromium
and the site; the proxy never sees inside it.
"""

from __future__ import annotations

import ipaddress
import select
import socket
import threading
from typing import Callable
from urllib.parse import urlsplit

Resolve = Callable[..., list]
MAX_HEADER_BYTES = 64 * 1024
CONNECT_TIMEOUT = 10.0
IDLE_TIMEOUT = 30.0


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def one_shot(rest: bytes) -> bytes:
    """Headers (and any body bytes) with hop-by-hop proxy headers dropped and ``Connection: close``.

    One upstream connection serves one request, so a reused client connection can
    never carry a request for another host to the address checked for this one.
    """
    head, sep, body = rest.partition(b"\r\n\r\n")
    drop = (b"connection:", b"proxy-connection:", b"proxy-authorization:", b"keep-alive:")
    lines = [line for line in head.split(b"\r\n") if line and not line.lower().startswith(drop)]
    lines.append(b"Connection: close")
    return b"\r\n".join(lines) + b"\r\n\r\n" + body


class Refused(Exception):
    pass


class EgressGuard:
    """Threaded proxy on 127.0.0.1. Use as a context manager; ``url`` is the proxy address."""

    def __init__(self, resolve: Resolve = socket.getaddrinfo, allow: Callable[[str], bool] = is_public_ip,
                 connect_timeout: float = CONNECT_TIMEOUT, idle_timeout: float = IDLE_TIMEOUT) -> None:
        self.resolve = resolve
        self.allow = allow
        self.connect_timeout = connect_timeout
        self.idle_timeout = idle_timeout
        self.refused: list[str] = []  # "host:port (reason)"
        self._lock = threading.Lock()
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._closing = threading.Event()

    # --- lifecycle --------------------------------------------------------------------

    def __enter__(self) -> "EgressGuard":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    @property
    def url(self) -> str:
        assert self._server is not None, "EgressGuard is not running"
        return f"http://127.0.0.1:{self._server.getsockname()[1]}"

    def start(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(64)
        server.settimeout(0.2)
        self._server = server
        self._thread = threading.Thread(target=self._serve, name="egress-guard", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._closing.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self._server:
            self._server.close()

    def _serve(self) -> None:
        while not self._closing.is_set():
            try:
                client, _ = self._server.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    # --- the check ----------------------------------------------------------------------

    def _refuse(self, host: str, port: int, reason: str) -> None:
        with self._lock:
            self.refused.append(f"{host}:{port} ({reason})")
        raise Refused(reason)

    def checked_address(self, host: str, port: int) -> tuple:
        """The sockaddr to connect to, if every address of ``host`` is public."""
        host = host.strip("[]")
        try:
            infos = self.resolve(host, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            self._refuse(host, port, "does not resolve")
        infos = [info for info in infos if info[0] in (socket.AF_INET, socket.AF_INET6)]
        if not infos:
            self._refuse(host, port, "no address")
        for info in infos:
            if not self.allow(info[4][0]):
                self._refuse(host, port, f"non-public address {info[4][0]}")
        return infos[0][0], infos[0][4]

    def _open(self, host: str, port: int) -> socket.socket:
        family, sockaddr = self.checked_address(host, port)
        upstream = socket.socket(family, socket.SOCK_STREAM)
        upstream.settimeout(self.connect_timeout)
        try:
            upstream.connect(sockaddr)  # the exact address that was checked: nothing to rebind
        except OSError:
            upstream.close()
            raise
        return upstream

    # --- one client connection --------------------------------------------------------

    def _handle(self, client: socket.socket) -> None:
        upstream = None
        try:
            client.settimeout(self.idle_timeout)
            head = self._read_head(client)
            if head is None:
                return
            request_line, _, rest = head.partition(b"\r\n")
            try:
                method, target, version = request_line.decode("latin-1").split(" ", 2)
            except ValueError:
                return self._reply(client, 400)
            if method.upper() == "CONNECT":
                host, _, port = target.rpartition(":")
                if not host or not port.isdigit():
                    return self._reply(client, 400)
                upstream = self._open(host, int(port))
                client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                body = head.split(b"\r\n\r\n", 1)[1]
                if body:
                    upstream.sendall(body)
            else:
                parts = urlsplit(target)
                if parts.scheme != "http" or not parts.hostname:
                    return self._reply(client, 400)
                port = parts.port or 80
                upstream = self._open(parts.hostname, port)
                path = parts.path or "/"
                if parts.query:
                    path += "?" + parts.query
                upstream.sendall(f"{method} {path} {version}".encode("latin-1") + b"\r\n" + one_shot(rest))
            self._pipe(client, upstream)
        except Refused:
            self._reply(client, 403)
        except OSError:
            self._reply(client, 502)
        finally:
            for sock in (client, upstream):
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass

    def _read_head(self, client: socket.socket) -> bytes | None:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = client.recv(8192)
            if not chunk:
                return None
            data += chunk
            if len(data) > MAX_HEADER_BYTES:
                return None
        return data

    @staticmethod
    def _reply(client: socket.socket, status: int) -> None:
        reason = {400: "Bad Request", 403: "Forbidden", 502: "Bad Gateway"}[status]
        try:
            client.sendall(f"HTTP/1.1 {status} {reason}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
        except OSError:
            pass

    def _pipe(self, a: socket.socket, b: socket.socket) -> None:
        sockets = [a, b]
        while not self._closing.is_set():
            readable, _, broken = select.select(sockets, [], sockets, self.idle_timeout)
            if broken or not readable:
                return
            for sock in readable:
                data = sock.recv(65536)
                if not data:
                    return
                (b if sock is a else a).sendall(data)
