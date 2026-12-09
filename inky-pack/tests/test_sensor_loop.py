"""End-to-end CPython test: run sensor.py's real main() loop with stubbed
hardware (DHT22, Wi-Fi, UDP, TCP) and hit its HTTP server over a real
loopback TCP connection while the loop keeps sampling.

Run: python3 tests/test_sensor_loop.py
"""
import json
import os
import socket as real_socket
import sys
import threading
import time
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if not hasattr(time, "ticks_ms"):
    _t0 = time.monotonic()
    time.ticks_ms = lambda: int((time.monotonic() - _t0) * 1000)
    time.ticks_diff = lambda a, b: a - b
    time.ticks_add = lambda a, b: a + b

PORT = 18080
udp_sent = []
wifi = {"up": True}


class StopLoop(BaseException):
    pass


class Pin:
    OUT = 1

    def __init__(self, *a, **k):
        pass

    def on(self):
        pass

    off = on


machine = types.ModuleType("machine")
machine.Pin = Pin
machine.reset = lambda: (_ for _ in ()).throw(StopLoop())
sys.modules["machine"] = machine

dht = types.ModuleType("dht")


class DHT22:
    def __init__(self, pin):
        pass

    def measure(self):
        pass

    def temperature(self):
        return 22.8

    def humidity(self):
        return 54.6


dht.DHT22 = DHT22
sys.modules["dht"] = dht

fakenetwork = types.ModuleType("network")


class WLAN:
    STA_IF = 0
    PM_NONE = 0

    def __init__(self, *a):
        pass

    def active(self, *a):
        pass

    def config(self, **k):
        pass

    def isconnected(self):
        return wifi["up"]

    def connect(self, *a):
        wifi["up"] = True

    def status(self):
        return 3

    def ifconfig(self):
        # Example sensor address from the docs, not a specific network.
        return ("192.168.1.51", "255.255.255.0", "192.168.1.1", "192.168.1.1")


fakenetwork.WLAN = WLAN
fakenetwork.STA_IF = 0
sys.modules["network"] = fakenetwork

fakesecrets = types.ModuleType("secrets")
fakesecrets.WIFI_SSID = "x"
fakesecrets.WIFI_PASSWORD = "y"
# Example badge address. sensor.py reads this instead of a hardcoded IP.
fakesecrets.SEND_TO = "192.168.1.50"
sys.modules["secrets"] = fakesecrets

# socket module: real TCP sockets, but the listener is moved to PORT so the
# test doesn't need port 80; UDP is captured.
sockmod = types.ModuleType("socket")
for name in dir(real_socket):
    setattr(sockmod, name, getattr(real_socket, name))


class Sock(real_socket.socket):
    def bind(self, addr):
        if self.type == real_socket.SOCK_STREAM:
            addr = ("127.0.0.1", PORT)
        return super().bind(addr)

    def sendto(self, data, addr):
        udp_sent.append((data, addr))
        return len(data)


sockmod.socket = Sock
sys.modules["socket"] = sockmod

import sensor  # noqa: E402

sensor.SAMPLE_INTERVAL_S = 1
_real_ticks_ms = time.ticks_ms
_end = {"ms": None}


def _ticks_ms():
    now = _real_ticks_ms()
    if _end["ms"] is not None and now >= _end["ms"]:
        raise StopLoop()
    return now


time.ticks_ms = _ticks_ms


def get(path, timeout=3):
    s = real_socket.create_connection(("127.0.0.1", PORT), timeout=timeout)
    s.sendall("GET {} HTTP/1.1\r\nHost: x\r\n\r\n".format(path).encode())
    data = b""
    while True:
        c = s.recv(1024)
        if not c:
            break
        data += c
    s.close()
    return data


class Loop(unittest.TestCase):
    def test_loop_serves_http_and_keeps_udp(self):
        results = {}

        def client():
            time.sleep(2.5)  # let the loop take a first reading
            results["sensor"] = get("/sensor")
            results["text"] = get("/text")
            # silent client: connect and send nothing, must not stall the loop
            idle = real_socket.create_connection(("127.0.0.1", PORT), timeout=3)
            time.sleep(1)
            before = len(udp_sent)
            time.sleep(2.5)
            results["udp_during_idle"] = len(udp_sent) - before
            idle.close()
            # Wi-Fi drop and recovery: listener must come back
            wifi["up"] = False
            time.sleep(2)
            wifi["up"] = True
            time.sleep(3)
            try:
                results["after_reconnect"] = get("/sensor")
            except OSError as e:
                results["after_reconnect"] = repr(e).encode()

        t = threading.Thread(target=client, daemon=True)
        t.start()
        _end["ms"] = _real_ticks_ms() + 20000  # stop the loop after 20 s
        try:
            sensor.main()
        except StopLoop:
            pass
        t.join(10)

        head, body = results["sensor"].split(b"\r\n\r\n", 1)
        j = json.loads(body)
        self.assertEqual(j["id"], "office")
        self.assertEqual(j["t_f"], 73.0)
        self.assertGreaterEqual(j["seq"], 1)
        self.assertIn(b"73.0\xc2\xb0F 55%", results["text"])
        self.assertGreaterEqual(results["udp_during_idle"], 1,
                                "UDP sends must continue while an HTTP client idles")
        self.assertTrue(all(a == ("192.168.1.50", 5005) for _, a in udp_sent))
        self.assertIn(b"200 OK", results["after_reconnect"], results["after_reconnect"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
