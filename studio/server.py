"""Loopback Studio API. Only the operator configures projects and executable code."""
from contextlib import suppress
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from studio.history import ConsentRequired, History, InvalidReport

CHECKOUT = Path(__file__).resolve().parents[1]
_STATIC = Path(__file__).with_name("static")
_ASSETS = {
    "/": (_STATIC / "index.html", "text/html; charset=utf-8"),
    "/studio.css": (_STATIC / "studio.css", "text/css; charset=utf-8"),
    "/app.js": (_STATIC / "app.js", "text/javascript; charset=utf-8"),
    "/model.js": (_STATIC / "model.js", "text/javascript; charset=utf-8"),
    "/logo.png": (CHECKOUT / "assets" / "refract-v2-micro.png", "image/png"),
}
_REQUESTS = {
    "/api/catalog": {},
    "/api/history": {},
    "/api/open": {"id": str, "full_local": bool},
    "/api/run": {"key": str, "revision": str, "target": str, "projection": str, "full_local": bool},
}
_SELECTION_ERRORS = ("invalid_selection", "unknown_entry", "declaration_invalid", "declaration_changed")


class _Failure(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def _worker(fd):
    """Use a separate descriptor so even direct writes to stdout stay out of reports."""
    from studio.execution import execute, StudioError

    os.set_inheritable(fd, False)
    root, examples, adapter, projections, request = json.load(sys.stdin)
    try:
        reply = {"document": execute(Path(root), examples, adapter, tuple(projections), request)}
    except StudioError as exc:
        if not exc.args or exc.args[0] not in _SELECTION_ERRORS:
            return 1
        reply = {"selection_error": exc.args[0]}
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(reply, output, allow_nan=False)
    return 0


def _execute(config, request, timeout):
    root, examples, adapter, projections = config
    args = json.dumps([str(root), examples, adapter, projections, request]).encode()
    with tempfile.TemporaryFile() as result:
        fd = result.fileno()
        command = [sys.executable, "-B", "-m", "studio.server", str(fd)]
        with subprocess.Popen(command, cwd=CHECKOUT, start_new_session=True, pass_fds=(fd,),
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as proc:
            try:
                proc.communicate(args, timeout=timeout)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                raise _Failure(504, "execution_timeout") from None
            # Adapter exits can have any status, including zero. Only a complete
            # worker message on the private descriptor can reject a selection.
            if proc.returncode:
                raise _Failure(500, "execution_failed")
        result.seek(0)
        try:
            reply = json.load(result, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            raise _Failure(500, "execution_failed") from None
        if type(reply) is dict and set(reply) == {"selection_error"} and reply["selection_error"] in _SELECTION_ERRORS:
            raise _Failure(409, reply["selection_error"])
        if type(reply) is not dict or set(reply) != {"document"} or type(reply["document"]) is not dict:
            raise _Failure(500, "execution_failed")
        return reply["document"]


class Studio(ThreadingHTTPServer):
    # Graceful exit waits for bounded jobs to finish publishing.
    daemon_threads = False

    def __init__(self, config, store, port, timeout):
        self.config = config
        self.history = History(config[0], config[1], store)
        self.run_timeout = timeout
        self.capability = secrets.token_hex(32)
        self.running = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    def handle_error(self, request, client_address):
        # Do not log request data, credentials, disconnects or exception text.
        pass

    def dispatch(self, path, data):
        if path == "/api/catalog":
            from studio.execution import catalog
            try:
                entries = catalog(*self.config)
            except Exception:
                raise _Failure(500, "catalog_unavailable") from None
            return {"project": "Examples" if self.config[1] else self.config[0].name,
                    "entries": entries, "running": self.running.locked()}
        if path == "/api/history":
            try:
                return {"records": self.history.records()}
            except OSError:
                raise _Failure(500, "history_unavailable") from None
        if path == "/api/open":
            try:
                return self.history.open(data["id"], data["full_local"])
            except ConsentRequired:
                raise _Failure(403, "local_consent_required") from None
            except (OSError, ValueError, RecursionError):
                raise _Failure(404, "invalid_report") from None
        if path != "/api/run":
            raise _Failure(404, "not_found")
        if not self.running.acquire(blocking=False):
            raise _Failure(409, "run_busy")
        try:
            with self.history.reserve(data) as publish:
                return publish(_execute(self.config, data, self.run_timeout))
        except _Failure:
            raise
        except (InvalidReport, KeyError, TypeError):
            raise _Failure(500, "execution_failed") from None
        except Exception:
            raise _Failure(500, "history_write_failed") from None
        finally:
            self.running.release()


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def _send(self, status, data, mime="application/json"):
        payload = data if type(data) is bytes else json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self'; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def send_error(self, code, message=None, explain=None):
        self._send(code, {"error": "invalid_request"})

    def _header(self, name):
        values = self.headers.get_all(name, [])
        return values[0] if len(values) == 1 else ""

    def _valid_host(self):
        return self._header("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self._valid_host():
            return self.send_error(403)
        if self.path not in _ASSETS:
            return self.send_error(404)
        source, mime = _ASSETS[self.path]
        try:
            data = source.read_bytes()
        except OSError:
            return self.send_error(404)
        if self.path == "/":
            data = data.replace(b"STUDIO_CAPABILITY", self.server.capability.encode())
        self._send(200, data, mime)

    def do_POST(self):
        if (not self._valid_host() or self._header("Origin") != self.server.origin
                or not secrets.compare_digest(self._header("X-Studio-Token").encode(),
                                              self.server.capability.encode())):
            return self.send_error(403)
        if self.path not in _REQUESTS:
            return self.send_error(404)
        if (self._header("Content-Type").lower() != "application/json"
                or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers):
            return self.send_error(415)
        try:
            size = int(self._header("Content-Length"))
            if not 0 < size <= 16384:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size).decode(), object_pairs_hook=_unique)
            if type(data) is not dict or {k: type(v) for k, v in data.items()} != _REQUESTS[self.path]:
                return self.send_error(400)
        except (ValueError, RecursionError):
            return self.send_error(400)
        try:
            response = self.server.dispatch(self.path, data)
        except _Failure as exc:
            return self._send(exc.status, {"error": exc.code})
        except Exception:
            return self._send(500, {"error": "service_unavailable"})
        self._send(200, response)


def create_server(root, *, examples=False, adapter=None, projections=(), store=None,
                  port=0, timeout=120):
    project = CHECKOUT if examples else Path(root)
    if project.is_symlink() or not project.is_dir():
        raise ValueError("invalid project root")
    config = (project.resolve(strict=True), examples, adapter, tuple(projections))
    return Studio(config, store, port, timeout)


if __name__ == "__main__":
    raise SystemExit(_worker(int(sys.argv[1])))
