"""CPython tests for the HTTP server in sensor.py (hardware modules stubbed).

Run: python3 tests/test_sensor_http.py
"""
import errno
import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

# --- stub MicroPython-only modules -----------------------------------------
m = types.ModuleType("machine")
m.Pin = object
sys.modules.setdefault("machine", m)

import time  # noqa: E402
if not hasattr(time, "ticks_ms"):
    _t0 = time.monotonic()
    time.ticks_ms = lambda: int((time.monotonic() - _t0) * 1000)
    time.ticks_diff = lambda a, b: a - b
    time.ticks_add = lambda a, b: a + b

import sensor  # noqa: E402


class FakeSock:
    """Minimal non-blocking socket double."""

    def __init__(self, incoming=b"", recv_error=None, send_error=None):
        self.incoming = incoming
        self.recv_error = recv_error
        self.send_error = send_error
        self.sent = b""
        self.closed = False
        self.blocking = True

    def setblocking(self, flag):
        self.blocking = flag

    def recv(self, n):
        if self.recv_error:
            raise OSError(self.recv_error, "fake")
        chunk, self.incoming = self.incoming[:n], self.incoming[n:]
        return chunk

    def sendall(self, data):
        if self.send_error:
            raise OSError(self.send_error, "fake")
        self.sent += data

    def close(self):
        self.closed = True


class FakeListener(FakeSock):
    def __init__(self, clients):
        super().__init__()
        self.clients = list(clients)

    def accept(self):
        if not self.clients:
            raise OSError(errno.EAGAIN, "no connection")
        return self.clients.pop(0), ("192.168.1.5", 50000)


def split(resp):
    head, body = resp.split(b"\r\n\r\n", 1)
    return head.decode(), body


def serve(request, latest=None, **kw):
    """Run one client through http_poll and return what it received."""
    cl = FakeSock(request, **kw)
    sensor.http_srv = FakeListener([cl])
    sensor.http_client = None
    sensor.latest = latest
    for _ in range(10):
        sensor.http_poll()
        if sensor.http_client is None:
            break
    return cl


class Parsing(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(sensor.parse_request(b"GET /sensor HTTP/1.1\r\nHost: x\r\n\r\n"), ("GET", "/sensor"))
        self.assertEqual(sensor.parse_request(b"GET / HTTP/1.1\r\n"), ("GET", "/"))
        self.assertEqual(sensor.parse_request(b"GET /text?x=1 HTTP/1.1\r\n"), ("GET", "/text"))
        self.assertEqual(sensor.parse_request(b"GET /sensor/ HTTP/1.1\r\n"), ("GET", "/sensor"))

    def test_incomplete(self):
        self.assertIsNone(sensor.parse_request(b""))
        self.assertIsNone(sensor.parse_request(b"GET /sen"))

    def test_garbage(self):
        self.assertEqual(sensor.parse_request(b"hello\r\n"), ("", ""))
        self.assertEqual(sensor.parse_request(b"\xff\xfe GET / x\n"), ("", ""))
        self.assertEqual(sensor.parse_request(b"A" * 2000), ("", ""))


class Bodies(unittest.TestCase):
    def test_json(self):
        j = json.loads(sensor.make_json("office", 22.8, 54.6, 12, 12, 3600))
        self.assertEqual(j, {"id": "office", "t_f": 73.0, "t_c": 22.8, "h": 54.6,
                             "seq": 12, "age_s": 12, "uptime_s": 3600})

    def test_json_no_reading(self):
        j = json.loads(sensor.make_json("office", None, None, 0, None, 5))
        self.assertIsNone(j["t_f"])
        self.assertIsNone(j["age_s"])
        self.assertEqual(j["uptime_s"], 5)

    def test_text(self):
        self.assertEqual(sensor.make_text(22.7778, 54.6, 12), "73.0°F 55% (12s ago)")
        self.assertEqual(sensor.make_text(None, None, None), "no reading yet")

    def test_udp_packet_unchanged(self):
        self.assertEqual(sensor.make_packet("office", 21.4, 38.24, 12),
                         b'{"id":"office","t_f":70.5,"t_c":21.4,"h":38.2,"seq":12}')


class Responses(unittest.TestCase):
    L = (22.8, 54.6, 12, None)

    def test_sensor_json(self):
        now = time.ticks_ms()
        cl = serve(b"GET /sensor HTTP/1.1\r\nHost: x\r\n\r\n", (22.8, 54.6, 12, now - 12000))
        head, body = split(cl.sent)
        self.assertTrue(head.startswith("HTTP/1.0 200 OK"))
        self.assertIn("Content-Type: application/json", head)
        j = json.loads(body)
        self.assertEqual((j["t_f"], j["h"], j["seq"]), (73.0, 54.6, 12))
        self.assertIn(j["age_s"], (12, 13))
        self.assertTrue(cl.closed)

    def test_root_is_json(self):
        cl = serve(b"GET / HTTP/1.1\r\n\r\n", (22.8, 54.6, 1, time.ticks_ms()))
        self.assertIn(b'"id":"office"', cl.sent)

    def test_text(self):
        cl = serve(b"GET /text HTTP/1.1\r\n\r\n", (22.8, 54.6, 1, time.ticks_ms()))
        head, body = split(cl.sent)
        self.assertIn("text/plain; charset=utf-8", head)
        self.assertEqual(body.decode(), "73.0°F 55% (0s ago)\n")

    def test_404_405_head(self):
        head, _ = split(serve(b"GET /nope HTTP/1.1\r\n\r\n").sent)
        self.assertTrue(head.startswith("HTTP/1.0 404"))
        head, _ = split(serve(b"POST /sensor HTTP/1.1\r\n\r\n").sent)
        self.assertTrue(head.startswith("HTTP/1.0 405"))
        resp = serve(b"HEAD /sensor HTTP/1.1\r\n\r\n").sent
        self.assertTrue(resp.endswith(b"\r\n\r\n"))
        self.assertEqual(resp.count(b"\r\n\r\n"), 1)

    def test_no_reading_yet(self):
        _, body = split(serve(b"GET /sensor HTTP/1.1\r\n\r\n", None).sent)
        self.assertIsNone(json.loads(body)["t_f"])

    def test_partial_request_waits(self):
        cl = FakeSock(b"GET /sen")
        sensor.http_srv = FakeListener([cl])
        sensor.http_client = None
        sensor.http_poll()
        self.assertEqual(cl.sent, b"")
        self.assertIsNotNone(sensor.http_client)
        cl.incoming = b"sor HTTP/1.1\r\n\r\n"
        sensor.http_poll()
        self.assertIn(b"200 OK", cl.sent)
        self.assertIsNone(sensor.http_client)

    def test_client_timeout(self):
        cl = FakeSock(b"", recv_error=errno.EAGAIN)  # connected, silent
        sensor.http_srv = FakeListener([cl])
        sensor.http_client = (cl, b"", time.ticks_ms() - 5000)
        sensor.http_poll()
        self.assertIn(b"400 Bad Request", cl.sent)
        self.assertTrue(cl.closed)

    def test_client_disconnect_and_reset(self):
        cl = serve(b"", recv_error=None)  # peer closed at once -> recv b""
        self.assertTrue(cl.closed)
        self.assertEqual(cl.sent, b"")
        cl = serve(b"", recv_error=errno.ECONNRESET)
        self.assertTrue(cl.closed)
        self.assertIsNone(sensor.http_client)

    def test_send_failure_is_safe(self):
        cl = serve(b"GET /sensor HTTP/1.1\r\n\r\n", send_error=errno.EPIPE)
        self.assertTrue(cl.closed)
        self.assertIsNone(sensor.http_client)

    def test_idle_listener_no_block(self):
        sensor.http_srv = FakeListener([])
        sensor.http_client = None
        t = time.monotonic()
        for _ in range(100):
            sensor.http_poll()
        self.assertLess(time.monotonic() - t, 0.5)

    def test_no_listener(self):
        sensor.http_srv = None
        sensor.http_poll()  # must be a no-op


if __name__ == "__main__":
    unittest.main(verbosity=2)
