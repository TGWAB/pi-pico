"""Run sensor.py's HTTP handler on the box for testing the CLI (CPython).

Usage: python3 tests/fake_sensor_server.py [port]
"""
import os
import socketserver
import sys
import time
import types

m = types.ModuleType("machine")
m.Pin = object
sys.modules.setdefault("machine", m)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sensor  # noqa: E402

if not hasattr(time, "ticks_ms"):
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
    time.ticks_diff = lambda a, b: a - b

sensor.latest = (22.8, 54.6, 12, time.ticks_ms() - 12000)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(1)
        buf = b""
        start = time.time()
        while sensor.parse_request(buf) is None and time.time() - start < 3:
            try:
                chunk = self.request.recv(256)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
        req = sensor.parse_request(buf) or ("", "")
        t_c, h, seq, age_s, uptime_s = sensor._http_snapshot()
        self.request.sendall(sensor.build_response(req, sensor.SENSOR_ID, t_c, h, seq, age_s, uptime_s))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", port), Handler) as srv:
        srv.serve_forever()
