"""Lightweight local HTTP server for Phase 1-6 browser fixture site (incl. Phase 5 stateful order endpoint)."""

import functools
import http.server
import json
import pathlib
import socketserver
import threading
import time

SITE_DIR = pathlib.Path(__file__).parent


class FixtureHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/slow"):
            time.sleep(0.35)
            body = b"<html><body><h1>Slow Endpoint</h1><p id='slow-msg'>Slow Response OK</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/api/orders"):
            orders = getattr(self.server, "orders", [])
            body = json.dumps({"count": len(orders), "orders": orders}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass
            return
        super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/orders/reset"):
            length = int(self.headers.get("Content-Length", 0))
            if length:
                self.rfile.read(length)
            self.server.orders = []
            body = b'{"reset": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass
            return
        if self.path.startswith("/api/place_order"):
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            payload = json.loads(raw or "{}")
            orders = getattr(self.server, "orders", [])
            order_id = f"ORD-{len(orders) + 1}"
            orders.append({"order_id": order_id, "item": payload.get("item", "widget")})
            self.server.orders = orders
            if "timeout=1" in self.path:
                time.sleep(0.35)
            body = json.dumps({"order_id": order_id, "status": "recorded"}).encode(
                "utf-8"
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        pass


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    request_queue_size = 64
    daemon_threads = True


def start_fixture_server():
    handler = functools.partial(FixtureHandler, directory=str(SITE_DIR))
    server = ThreadedTCPServer(("127.0.0.1", 0), handler)
    server.orders = []
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"
