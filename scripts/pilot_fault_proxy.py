"""Local verification adapter that delays a committed sandbox response once."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from time import sleep

import httpx


def start_timeout_proxy(origin):
    lock = Lock()
    delayed = False

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            self.forward()

        def do_POST(self):
            self.forward()

        def forward(self):
            nonlocal delayed
            if len(self.path) > 160 or not (self.path == "/tickets" or self.path.startswith("/receipts/")):
                self.send_error(404)
                return
            length = min(int(self.headers.get("Content-Length", 0)), 8192)
            payload = self.rfile.read(length) if length else None
            headers = {name: self.headers[name] for name in ("Authorization", "Idempotency-Key", "Content-Type")
                       if name in self.headers}
            with httpx.Client(timeout=3, trust_env=False) as client:
                result = client.request(self.command, origin + self.path, headers=headers, content=payload)
            should_delay = False
            if self.command == "POST" and result.status_code == 200 and result.json()["outcome"] == "created":
                with lock:
                    should_delay = not delayed
                    delayed = True
            if should_delay:
                sleep(1.6)
            try:
                self.send_response(result.status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(result.content)))
                self.end_headers()
                self.wfile.write(result.content)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
