"""Small, bounded, same-origin loopback boundary. Static files or explicit JSON RPC."""

from __future__ import annotations
import json
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import secrets
import threading
from time import monotonic
from socketserver import ThreadingMixIn

MAX_BODY = 128 * 1024
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'none'; worker-src 'none'"
)
TTL = 1800


def strict(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def reject(_):
    raise ValueError("Invalid number")


def decode(raw):
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict, parse_constant=reject)
    if type(value) is not dict:
        raise ValueError("Expected an object")
    stack = [(value, 0)]
    count = 0
    while stack:
        item, depth = stack.pop()
        count += 1
        if count > 10000 or depth > 24:
            raise ValueError("Request too complex")
        if isinstance(item, dict):
            for key in item:
                key.encode()
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            stack.extend((v, depth + 1) for v in item)
        elif isinstance(item, float):
            import math

            if not math.isfinite(item):
                reject(item)
        elif isinstance(item, str):
            item.encode()
        elif type(item) is int and item.bit_length() > 64:
            raise ValueError("Integer too large")
    return value


@dataclass
class Lease:
    expires: float
    guard: object = field(default_factory=threading.RLock)


class Sessions:
    """Per-session serialization. Never hold the registry lock during user code."""

    def __init__(self, cleanup=None):
        self.cleanup = cleanup
        self.entries = {}
        self.lock = threading.Lock()

    def close(self, token, lease):
        if self.cleanup:
            with lease.guard:
                self.cleanup(token)

    def expire(self):
        with self.lock:
            stamp = monotonic()
            expired = [(k, v) for k, v in self.entries.items() if v.expires <= stamp]
            for k, v in expired:
                del self.entries[k]
        for k, v in expired:
            self.close(k, v)

    def open(self, token):
        self.expire()
        evicted = None
        with self.lock:
            # Expiry can occur after the sweep but before this lock acquisition.
            now = monotonic()
            if token in self.entries and self.entries[token].expires <= now:
                evicted = token, self.entries.pop(token)
                token = ""
            if token in self.entries:
                self.entries[token].expires = now + TTL
            else:
                if len(self.entries) >= 128:
                    key = min(self.entries, key=lambda k: self.entries[k].expires)
                    evicted = key, self.entries.pop(key)
                token = secrets.token_hex(24)
                self.entries[token] = Lease(now + TTL)
        if evicted:
            self.close(*evicted)
        return token

    def lookup(self, token):
        with self.lock:
            lease = self.entries.get(token)
            return lease if lease and lease.expires > monotonic() else None

    def revoke(self, token, lease):
        with self.lock:
            if self.entries.get(token) is not lease:
                return False
            del self.entries[token]
        self.close(token, lease)
        return True


def handler(port, dispatch, assets=None):
    root = (assets or Path(__file__).resolve().parent / "web").resolve()
    cookie = f"lab_{port}"
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    sessions = Sessions(getattr(dispatch, "end_session", None))

    class Handler(BaseHTTPRequestHandler):
        server_version = "Local"
        sys_version = ""

        def setup(self):
            self.request.settimeout(8)
            super().setup()

        def log_message(self, *args):
            pass  # do not persist client data

        def reply(self, code, data, mime="application/json", sid=None):
            if type(data) is not bytes:
                data = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Cache-Control", "no-store")
            if sid:
                self.send_header(
                    "Set-Cookie",
                    f"{cookie}={sid}; Path=/; SameSite=Strict; HttpOnly; Max-Age={TTL}",
                )
            self.end_headers()
            self.wfile.write(data)

        def deny(self, code):
            self.reply(code, {"error": "Local request rejected. Reload this page and try again."})

        def local(self):
            return (
                len(self.headers.get_all("Host", [])) == 1
                and self.headers["Host"] in hosts
                and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
                and self.path.startswith("/")
                and not self.path.startswith("//")
            )

        def token(self):
            return next(
                (
                    v.strip().split("=", 1)[1]
                    for v in self.headers.get("Cookie", "").split(";")
                    if v.strip().startswith(cookie + "=")
                ),
                "",
            )

        def do_GET(self):
            if not self.local():
                return self.deny(403)
            name = self.path.partition("?")[0][1:] or "index.html"
            if not re.fullmatch(r"[A-Za-z0-9_./-]{1,180}", name) or ".." in name:
                return self.deny(404)
            path = (root / name).resolve()
            if (
                root not in path.parents
                or path.suffix not in TYPES
                or not path.is_file()
                or path.stat().st_size > 4 * 1024**2
            ):
                return self.deny(404)
            self.reply(
                200,
                path.read_bytes(),
                TYPES[path.suffix],
                sessions.open(self.token()) if name == "index.html" else None,
            )

        def do_POST(self):
            if (
                not self.local()
                or self.headers.get_all("Origin") != ["http://" + self.headers["Host"]]
                or self.headers.get_all("X-Local") != ["1"]
                or not re.fullmatch(r"/api/[A-Za-z0-9_/-]{1,100}", self.path)
            ):
                return self.deny(403)
            sid = self.token()
            lease = sessions.lookup(sid)
            if lease is None:
                return self.deny(401)
            if (
                self.headers.get_content_type() != "application/json"
                or "Transfer-Encoding" in self.headers
            ):
                return self.deny(415)
            sizes = self.headers.get_all("Content-Length", [])
            if (
                len(sizes) != 1
                or not re.fullmatch("[0-9]{1,7}", sizes[0])
                or int(sizes[0]) > MAX_BODY
            ):
                return self.deny(413)
            size = int(sizes[0])
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    return self.deny(400)
                obj = decode(raw)
            except (UnicodeError, ValueError, RecursionError, OSError):
                return self.deny(400)
            try:
                # Expiry or revocation may happen during a slow read or queued call.
                with lease.guard:
                    authorized = sessions.lookup(sid) is lease
                    if authorized and self.path == "/api/revoke":
                        authorized = sessions.revoke(sid, lease)
                        result = {"revoked": True}
                    elif authorized:
                        result = dispatch(self.path, obj, sid)
                if not authorized:
                    return self.deny(401)
                self.reply(200, result)
            except (KeyError, TypeError, RecursionError, UnicodeError, json.JSONDecodeError):
                self.deny(400)
            except ValueError as exc:
                self.reply(400, {"error": str(exc)[:180]})
            except PermissionError:
                self.deny(403)
            except Exception:
                self.deny(500)

    Handler.sessions = sessions
    return Handler


class BoundedServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, *args):
        self.capacity = threading.BoundedSemaphore(8)
        super().__init__(*args)

    def service_actions(self):
        self.RequestHandlerClass.sessions.expire()

    def process_request(self, request, address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.capacity.release()
            raise

    def process_request_thread(self, *args):
        try:
            super().process_request_thread(*args)
        finally:
            self.capacity.release()


def serve(port, dispatch):
    with BoundedServer(("127.0.0.1", port), handler(port, dispatch)) as server:
        print(f"http://127.0.0.1:{port}/  ·  local only  ·  Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
