# Wireless DHT22 temperature/humidity sensor node for the Inky Pack clock.
#
# Runs as main.py on a Pico 2 W (or Pico W) with Pimoroni MicroPython
# v1.29.0-2 (pico2_w-v1.29.0-2-pimoroni-micropython.uf2). It reads a DHT22 /
# AM2302 on GP15 every 30 s, keeps a short moving average, and broadcasts a
# compact JSON UDP packet that clock.py (on the display Pico) listens for:
#
#   {"id":"office","t_f":70.5,"t_c":21.4,"h":38.2,"seq":12}
#
# Wiring (HiLetgo DHT22 3-pin module; check the silkscreen on YOUR module):
#   +    -> 3V3(OUT)  physical pin 36
#   out  -> GP15      physical pin 20
#   -    -> GND       physical pin 38
#
# Wi-Fi comes from secrets.py (WIFI_SSID, WIFI_PASSWORD), same format as the
# clock. The on-board LED blinks once per packet sent.
#
# Optional: a tiny non-blocking HTTP server (HTTP_PORT, default 80) lets any
# computer on the network pull the latest averaged reading:
#   curl http://pi-sensor.mykk.foo/sensor   -> JSON incl. age_s and uptime_s
#   curl http://pi-sensor.mykk.foo/text     -> "73.0°F 55% (12s ago)"
# pi-sensor.mykk.foo is the example LAN name used in this project. The IP
# your router gives the sensor works too. Polled from the main loop; it
# never blocks the UDP sends.

import time

import machine
from machine import Pin

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SENSOR_ID = "office"        # letters/digits only; one per sensor Pico
DHT_PIN = 15                # GP15 = physical pin 20
SAMPLE_INTERVAL_S = 30      # DHT22 needs >= 2 s between reads
READ_RETRIES = 3            # attempts per sample if a read fails
READ_RETRY_DELAY_S = 2.5    # > 2 s, the DHT22 minimum
AVG_SAMPLES = 4             # moving average window (4 x 30 s = 2 min)

# Where to send. The default is the limited broadcast address: every device
# on the Wi-Fi network hears it. If your router/AP filters broadcasts or
# isolates clients, set SEND_TO in secrets.py to the badge's IP (the address
# clock.py prints as "wifi: connected ..."). An address in secrets_example.py
# is an example, not your badge.
BROADCAST = "255.255.255.255"
PORT = 5005                 # must match SENSOR_PORT in clock.py


def load_send_to():
    """Badge address from secrets.SEND_TO, or the broadcast address."""
    try:
        import secrets
        dest = getattr(secrets, "SEND_TO", None)
        if isinstance(dest, str) and dest.strip():
            return dest.strip()
    except ImportError:
        pass
    return BROADCAST


SEND_TO = load_send_to()

# Tiny HTTP server for pulling the latest reading (README section 10).
HTTP_ENABLED = True
HTTP_PORT = 80              # 80 = no ":port" needed in the URL
HTTP_MAX_REQUEST = 1024     # bytes of request to read before answering anyway
HTTP_CLIENT_TIMEOUT_MS = 3000  # drop a client that never sends a request
HTTP_RETRY_MS = 30000       # retry opening the HTTP port this often if it failed

WIFI_TIMEOUT_MS = 20000
WIFI_COUNTRY = "US"
# If nothing has been sent successfully for this long, reboot to self-heal.
WATCHDOG_RESET_MS = 10 * 60 * 1000

# Sanity limits for a DHT22 (datasheet: -40..80 C, 0..100 %RH).
T_MIN_C, T_MAX_C = -40.0, 80.0

# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def c_to_f(t_c):
    return t_c * 9.0 / 5.0 + 32.0


def valid_reading(t_c, h):
    return T_MIN_C <= t_c <= T_MAX_C and 0.0 <= h <= 100.0


def moving_average(values):
    return sum(values) / len(values)


def make_packet(sensor_id, t_c, h, seq):
    """Compact JSON bytes: id, t_f, t_c, h (1 decimal) and a sequence number."""
    return (
        '{{"id":"{}","t_f":{:.1f},"t_c":{:.1f},"h":{:.1f},"seq":{}}}'.format(
            sensor_id, c_to_f(t_c), t_c, h, seq
        )
    ).encode()


def _num(x):
    return "null" if x is None else "{:.1f}".format(x)


def make_json(sensor_id, t_c, h, seq, age_s, uptime_s):
    """JSON for the HTTP API: the UDP fields plus age_s and uptime_s.
    t_f/t_c/h/age_s are null if there is no good reading yet."""
    t_f = None if t_c is None else c_to_f(t_c)
    age = "null" if age_s is None else str(age_s)
    return '{{"id":"{}","t_f":{},"t_c":{},"h":{},"seq":{},"age_s":{},"uptime_s":{}}}'.format(
        sensor_id, _num(t_f), _num(t_c), _num(h), seq, age, uptime_s
    )


def make_text(t_c, h, age_s):
    """Plain-text line, e.g. "73.0°F 55% (12s ago)"."""
    if t_c is None:
        return "no reading yet"
    return "{:.1f}°F {:.0f}% ({}s ago)".format(c_to_f(t_c), h, age_s)


def parse_request(data):
    """Parse the request line of an HTTP request.

    Returns (method, path), or None if the request is incomplete (no end of
    line yet and under HTTP_MAX_REQUEST bytes), or ("", "") if it is garbage.
    """
    end = data.find(b"\n")
    if end < 0:
        if len(data) < HTTP_MAX_REQUEST:
            return None
        end = len(data)
    try:
        line = data[:end].decode().strip()
    except Exception:
        return "", ""
    parts = line.split()
    if len(parts) < 2:
        return "", ""
    method = parts[0]
    path = parts[1].split("?", 1)[0]
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return method, path


def _response(status, ctype, body):
    if isinstance(body, str):
        body = body.encode()
    head = (
        "HTTP/1.0 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\n"
        "Cache-Control: no-store\r\nConnection: close\r\n\r\n"
    ).format(status, ctype, len(body))
    return head.encode() + body


def build_response(request, sensor_id, t_c, h, seq, age_s, uptime_s):
    """Full HTTP response bytes for a parsed (method, path)."""
    method, path = request
    if method == "":
        resp = _response("400 Bad Request", "text/plain", "bad request\n")
    elif method not in ("GET", "HEAD"):
        resp = _response("405 Method Not Allowed", "text/plain", "method not allowed\n")
    elif path in ("/", "/sensor"):
        resp = _response("200 OK", "application/json",
                         make_json(sensor_id, t_c, h, seq, age_s, uptime_s) + "\n")
    elif path == "/text":
        resp = _response("200 OK", "text/plain; charset=utf-8",
                         make_text(t_c, h, age_s) + "\n")
    else:
        resp = _response("404 Not Found", "text/plain",
                         "not found. try /sensor (json) or /text\n")
    if method == "HEAD":
        resp = resp.split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n"
    return resp


# ---------------------------------------------------------------------------
# Hardware
# ---------------------------------------------------------------------------

led = None
wlan = None
sock = None
http_srv = None
http_client = None      # (client_socket, buffer, accepted_at_ms)
latest = None           # (t_c, h, seq, measured_at_ms) of the latest average
boot_ms = time.ticks_ms() if hasattr(time, "ticks_ms") else 0  # CPython: tests only


def _blink(times=1):
    if led is None:
        return
    for _ in range(times):
        led.on()
        time.sleep(0.08)
        led.off()
        time.sleep(0.08)


def read_dht(sensor):
    """Return (t_c, h) or None after READ_RETRIES failed attempts."""
    for attempt in range(1, READ_RETRIES + 1):
        try:
            sensor.measure()
            t_c = sensor.temperature()
            h = sensor.humidity()
            if valid_reading(t_c, h):
                return t_c, h
            print("dht: out-of-range", t_c, h)
        except Exception as e:  # OSError on timeout / checksum error
            print("dht: read failed (attempt {}): {}".format(attempt, e))
        time.sleep(READ_RETRY_DELAY_S)
    return None


def wifi_connect():
    """Block until connected (or timeout). Returns True if connected."""
    global wlan
    import network
    try:
        import rp2
        rp2.country(WIFI_COUNTRY)
    except Exception:
        pass
    import secrets
    if wlan is None:
        wlan = network.WLAN(network.STA_IF)
        wlan.active(True)
        try:
            wlan.config(pm=network.WLAN.PM_NONE)  # no power-save: steadier sends
        except Exception as e:
            print("wifi: pm config failed:", e)
    if wlan.isconnected():
        return True
    print("wifi: connecting to", secrets.WIFI_SSID)
    wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
    start = time.ticks_ms()
    while not wlan.isconnected():
        st = wlan.status()
        if st < 0:
            print("wifi: failed, status", st)
            return False
        if time.ticks_diff(time.ticks_ms(), start) >= WIFI_TIMEOUT_MS:
            print("wifi: timeout, status", st)
            return False
        time.sleep(0.25)
    print("wifi: connected", wlan.ifconfig()[0])
    return True


def open_socket():
    global sock
    import socket
    if sock is not None:
        try:
            sock.close()
        except Exception:
            pass
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    except Exception as e:
        print("udp: SO_BROADCAST not set:", e)


def send_packet(payload):
    try:
        sock.sendto(payload, (SEND_TO, PORT))
        return True
    except Exception as e:
        print("udp: send failed:", e)
        return False


# ---------------------------------------------------------------------------
# Tiny non-blocking HTTP server (pull model for computers on the network)
# ---------------------------------------------------------------------------


_WOULD_BLOCK = (11, 35, 110)  # EAGAIN/EWOULDBLOCK (11 Linux/Pico, 35 macOS), ETIMEDOUT


def _would_block(e):
    """True if an OSError just means 'no data yet' on a non-blocking socket."""
    return not e.args or e.args[0] in _WOULD_BLOCK


def _close(s):
    if s is not None:
        try:
            s.close()
        except Exception:
            pass


def http_open():
    """(Re)create the listening socket. Safe to call any time."""
    global http_srv
    import socket
    http_close()
    if not HTTP_ENABLED:
        return
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception:
            pass
        s.bind(socket.getaddrinfo("0.0.0.0", HTTP_PORT)[0][-1])
        s.listen(2)
        s.setblocking(False)
        http_srv = s
        ip = wlan.ifconfig()[0] if wlan is not None else "?"
        print("http: listening on http://{}:{}/sensor".format(ip, HTTP_PORT))
    except Exception as e:
        print("http: cannot listen on port {}: {}".format(HTTP_PORT, e))
        _close(s)
        http_srv = None


def http_close():
    global http_srv, http_client
    if http_client is not None:
        _close(http_client[0])
        http_client = None
    _close(http_srv)
    http_srv = None


def _http_snapshot():
    uptime_s = time.ticks_diff(time.ticks_ms(), boot_ms) // 1000
    if latest is None:
        return None, None, 0, None, uptime_s
    t_c, h, seq, at = latest
    age_s = time.ticks_diff(time.ticks_ms(), at) // 1000
    return t_c, h, seq, age_s, uptime_s


def http_poll():
    """Serve at most one pending request. Never blocks."""
    global http_client
    if http_srv is None:
        return
    try:
        if http_client is None:
            try:
                cl, addr = http_srv.accept()
            except OSError as e:
                if _would_block(e):
                    return  # no pending connection (EAGAIN)
                print("http: listener error {}, reopening".format(e))
                http_close()  # reopened by the retry in main()
                return
            try:
                cl.setblocking(False)
            except Exception:
                pass
            http_client = (cl, b"", time.ticks_ms())

        cl, buf, accepted = http_client
        try:
            chunk = cl.recv(256)
            if chunk:
                buf += chunk
            elif chunk == b"":
                # Peer closed before sending a full request line.
                _close(cl)
                http_client = None
                return
        except OSError as e:
            if not _would_block(e):
                _close(cl)  # connection reset etc.
                http_client = None
                return

        req = parse_request(buf)
        timed_out = time.ticks_diff(time.ticks_ms(), accepted) >= HTTP_CLIENT_TIMEOUT_MS
        if req is None and not timed_out:
            http_client = (cl, buf, accepted)
            return
        if req is None:
            req = ("", "")  # gave up waiting: answer 400 and close

        t_c, h, seq, age_s, uptime_s = _http_snapshot()
        resp = build_response(req, SENSOR_ID, t_c, h, seq, age_s, uptime_s)
        try:
            cl.sendall(resp)
        except Exception as e:
            print("http: send failed:", e)
        _close(cl)
        http_client = None
    except Exception as e:
        print("http: error:", e)
        if http_client is not None:
            _close(http_client[0])
            http_client = None


def main():
    global led, latest
    try:
        led = Pin("LED", Pin.OUT)
    except Exception as e:
        print("led: unavailable:", e)

    import dht
    sensor = dht.DHT22(Pin(DHT_PIN))

    time.sleep(2)  # let the DHT22 settle after power-up
    wifi_ok = wifi_connect()
    if wifi_ok:
        open_socket()
        http_open()

    samples_t = []
    samples_h = []
    seq = 0
    last_http_open_ms = None
    last_ok_ms = time.ticks_ms()
    next_at = time.ticks_ms()

    while True:
        now = time.ticks_ms()
        if time.ticks_diff(now, next_at) >= 0:
            next_at = time.ticks_add(now, SAMPLE_INTERVAL_S * 1000)

            # Keep Wi-Fi up every cycle, even if the DHT22 is failing.
            if not (wlan is not None and wlan.isconnected()):
                print("wifi: down, reconnecting")
                http_close()
                if wifi_connect():
                    open_socket()
                    http_open()

            result = read_dht(sensor)
            if result is None:
                print("dht: no valid reading this cycle")
            else:
                t_c, h = result
                samples_t.append(t_c)
                samples_h.append(h)
                if len(samples_t) > AVG_SAMPLES:
                    samples_t.pop(0)
                    samples_h.pop(0)
                avg_t = moving_average(samples_t)
                avg_h = moving_average(samples_h)
                print("dht: raw {:.1f}C {:.1f}%  avg {:.1f}C {:.1f}F {:.1f}%".format(
                    t_c, h, avg_t, c_to_f(avg_t), avg_h))

                # Reconnect Wi-Fi if it dropped, then (re)open the socket.
                if not (wlan is not None and wlan.isconnected()):
                    print("wifi: down, reconnecting")
                    http_close()
                    if wifi_connect():
                        open_socket()
                        http_open()
                if wlan is not None and wlan.isconnected():
                    seq += 1
                    payload = make_packet(SENSOR_ID, avg_t, avg_h, seq)
                    if send_packet(payload):
                        print("udp: sent", payload)
                        last_ok_ms = time.ticks_ms()
                        _blink(1)
                # Latest reading for the HTTP server. seq = last seq sent over
                # UDP (it doesn't advance while Wi-Fi is down).
                latest = (avg_t, avg_h, seq, time.ticks_ms())

        if time.ticks_diff(time.ticks_ms(), last_ok_ms) >= WATCHDOG_RESET_MS:
            print("watchdog: nothing sent for 10 min, resetting")
            time.sleep(0.2)
            machine.reset()

        if (HTTP_ENABLED and http_srv is None and wlan is not None
                and wlan.isconnected()):
            now = time.ticks_ms()
            if (last_http_open_ms is None or
                    time.ticks_diff(now, last_http_open_ms) >= HTTP_RETRY_MS):
                last_http_open_ms = now
                http_open()

        http_poll()
        time.sleep(0.5)


if __name__ == "__main__":
    main()
