---
title: "E-Ink Pico Badge, Part 4: Reading the Sensor from Any Computer with a CLI"
description: "The sensor Pico from Part 2 gets a tiny HTTP server, so any computer on my network can pull the latest temperature and humidity with curl or a small Python command, pi-sensor. Part 4 of 5, including the obstacles and fixes along the way."
tags: [raspberry-pi, pico, micropython, cli, http, maker, how-to]
thumbnail-img: /assets/img/inky-badge-part-4-sensor-cli.webp
---

> **DRAFT.** Not for publishing yet. The thumbnail image doesn't exist yet. Obstacle 3 still needs its real terminal output (the `mpremote connect list` serials, shown as placeholders).

# E-Ink Pico Badge, Part 4: Reading the Sensor from Any Computer with a CLI

This is part 4 of a five-part build:

1. **Part 1:** the clock and name badge on a Pico W with a Pimoroni Pico Inky Pack.
2. **Part 2:** a second Pico, a Pico 2 W on a breadboard with a DHT22, that reads temperature and humidity.
3. **Part 3:** the sensor's readings on the badge.
4. **Part 4 (this post):** reading the sensor from any computer on the network with one CLI command.
5. **Part 5:** a LAN-only blog for my daughter on a pinless Pico W.

By the end of Part 3, the badge showed the room's temperature and humidity next to the clock. But to see the numbers I had to look at the badge. I wanted to type one command on my MacBook, or on any other computer on the network, and get the current reading back in the terminal. Something like this:

```text
19:16:21  [office] 74.5°F  59%  (23.6°C)  (1s ago)
```

This post is how I built that, and what went wrong on the way.

## The design: let the computer ask (pull)

Until now the sensor Pico **pushed** its readings. Every 30 seconds it read the DHT22, averaged the last few readings, and sent a small JSON packet over UDP to the display Pico:

```text
[Pico 2 W + DHT22, 192.168.1.234] --UDP--> [Pico W + Inky Pack, 192.168.1.222]
```

My first thought was to have the Mac listen for those packets too. That didn't work. My MacBook is on a different subnet (192.168.50.x) from the Picos (192.168.1.x), and my router passes normal traffic between the two but not UDP broadcasts. I could have had the sensor send a third copy straight to the Mac's IP, but then the sensor would need to know every computer that wants the data.

So I flipped it around. The sensor Pico now also runs a **tiny web server on port 80**. Any computer that wants the reading asks for it with a normal HTTP request, and the router passes that through like any other web traffic:

```text
[Mac / any computer] --HTTP GET--> [Pico 2 W + DHT22, pi-sensor.mykk.foo (192.168.1.234):80] --UDP--> [Pico W + Inky Pack, 192.168.1.222]
```

The UDP sends to the display didn't change. The web server only hands out the latest reading it already has.

| URL | Returns |
| --- | --- |
| `http://pi-sensor.mykk.foo/` | JSON (same as `/sensor`) |
| `http://pi-sensor.mykk.foo/sensor` | **JSON**, for scripts: `{"id":"office","t_f":74.6,"t_c":23.7,"h":52.0,"seq":12,"age_s":11,"uptime_s":3600}` |
| `http://pi-sensor.mykk.foo/text` | **Human-readable** plain text: `74.6°F 52% (11s ago)` |

The JSON has the same fields as the UDP packet, plus two more:

- `age_s`: seconds since the last good DHT22 reading. The same number appears as "11s ago" in `/text`. If it keeps climbing past 30–60 s, the sensor isn't answering.
- `uptime_s`: seconds since the sensor program started.

## Code: the HTTP server on the sensor Pico

The catch is that the sensor Pico has one job it must never stop doing: reading the DHT22 and sending to the display. A normal web server waits for a client to connect, then waits for its request. While it waits, nothing else runs. So this server is **non-blocking**. It never waits. The main loop checks it once every 0.5 s, handles whatever is ready, and moves on.

### Settings

```python
# Tiny HTTP server for pulling the latest reading (README section 10).
HTTP_ENABLED = True
HTTP_PORT = 80              # 80 = no ":port" needed in the URL
HTTP_MAX_REQUEST = 1024     # bytes of request to read before answering anyway
HTTP_CLIENT_TIMEOUT_MS = 3000  # drop a client that never sends a request
HTTP_RETRY_MS = 30000       # retry opening the HTTP port this often if it failed
```

### Building the JSON and text replies

These are plain functions with no hardware in them, so I could test them on the Mac with normal Python.

```python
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
```

### Reading the request and picking a reply

`parse_request()` looks at the first line of the HTTP request, like `GET /sensor HTTP/1.1`, and returns the method and the path. If the line isn't finished yet it returns `None`, and the server checks again on the next loop pass.

```python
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
```

`build_response()` turns that into a full HTTP reply. Unknown paths get a `404`, a garbled request gets a `400`, and anything other than GET or HEAD gets a `405`.

```python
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
```

### Opening the listening socket

```python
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
```

`s.setblocking(False)` is the important line. After it, `accept()` and `recv()` raise an error instead of waiting when there's nothing to do, and the code treats that error as "try again next pass".

### The poll: one client per pass, never waiting

```python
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
```

It only keeps one client at a time, holds on to it across loop passes until its request line arrives, and drops it after 3 seconds if it never sends one. A client that disconnects early is closed and forgotten. The whole thing is wrapped in `try/except`, so a broken connection can't crash the sensor program.

### Hooking it into the main loop

The latest averaged reading is saved for the web server right after it's computed, next to the UDP send:

```python
                # Latest reading for the HTTP server. seq = last seq sent over
                # UDP (it doesn't advance while Wi-Fi is down).
                latest = (avg_t, avg_h, seq, time.ticks_ms())
```

At the bottom of the loop, after the watchdog check, the server gets its turn. If Wi-Fi is up but the web server isn't listening, it tries to open it again every 30 s:

```python
        if (HTTP_ENABLED and http_srv is None and wlan is not None
                and wlan.isconnected()):
            now = time.ticks_ms()
            if (last_http_open_ms is None or
                    time.ticks_diff(now, last_http_open_ms) >= HTTP_RETRY_MS):
                last_http_open_ms = now
                http_open()

        http_poll()
        time.sleep(0.5)
```

When Wi-Fi drops, the HTTP sockets are closed, and they're opened again once Wi-Fi reconnects.

### Testing without hardware

Before loading anything onto the Pico, I tested the request parsing and replies with normal Python on the Mac, with the Pico-only modules (`machine`, `network`, `dht`) replaced by stand-ins. A second test runs the real main loop for 20 seconds with a fake DHT22 and a fake Wi-Fi, while a real TCP connection on the same computer asks for `/sensor`. It checked that UDP sends kept going while a client sat connected without sending anything, and that the web server came back after a Wi-Fi drop.

```bash
python3 tests/test_sensor_http.py
python3 tests/test_sensor_loop.py
```

## Code: the `pi-sensor` command

On the computer side, `cli/pi-sensor` is a small Python 3 script that uses only the standard library, so it runs on macOS and Linux with nothing to install. By default it fetches the JSON from `/sensor` and prints a friendly line with the sensor name, °F, humidity, °C and the age of the reading. With `--text` it prints the Pico's own human-readable `/text` line unchanged.

```python
def fetch(host, port=80, path="/sensor", timeout=5.0):
    url = "http://{}:{}{}".format(host, port, path) if port != 80 \
        else "http://{}{}".format(host, path)
    req = urllib.request.Request(url, headers={"User-Agent": "pi-sensor"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def format_line(data):
    """Friendly one-line summary from the Pico's JSON dict."""
    t_f = data.get("t_f")
    h = data.get("h")
    age = data.get("age_s")
    sid = data.get("id", "?")
    if t_f is None or h is None:
        return "[{}] no reading yet (uptime {}s)".format(sid, data.get("uptime_s", "?"))
    parts = ["{:.1f}°F".format(float(t_f)), "{:.0f}%".format(float(h))]
    line = "[{}] {}  {}".format(sid, parts[0], parts[1])
    if data.get("t_c") is not None:
        line += "  ({:.1f}°C)".format(float(data["t_c"]))
    if age is not None:
        line += "  ({}s ago)".format(age)
        if age >= STALE_S:
            line += "  STALE: sensor hasn't read the DHT22 for {} min".format(age // 60)
    return line
```

| Option | What it does |
| --- | --- |
| `pi-sensor [host]` | Friendly line. The host defaults to `pi-sensor.mykk.foo`. You can pass an IP or another hostname instead. |
| `--json` | Print the raw JSON from the Pico. |
| `--text` | Print the Pico's human-readable `/text` line as-is. |
| `--watch N` | Repeat every N seconds, with a timestamp, until Ctrl+C. |
| `--timeout S` | HTTP timeout in seconds (default 5). |
| `--port P` | HTTP port (default 80). |

## Using it

### Load the new sensor program

Plug the sensor Pico into the Mac, then:

```bash
cd ~/Grok/pi-projects/inky-pack
mpremote connect id:<SENSOR_SERIAL> cp sensor.py :main.py + reset
```

`id:<SENSOR_SERIAL>` picks the board by its USB serial number, so the file can't land on the wrong Pico. See obstacle 3.

Once it's up, the log shows:

```text
wifi: connected 192.168.1.234
http: listening on http://192.168.1.234:80/sensor
```

### curl

The JSON endpoint, for scripts:

```bash
curl http://pi-sensor.mykk.foo/sensor
```

```json
{"id":"office","t_f":74.6,"t_c":23.7,"h":52.0,"seq":12,"age_s":11,"uptime_s":3600}
```

The human-readable endpoint:

```bash
curl http://pi-sensor.mykk.foo/text
```

```text
74.6°F 52% (11s ago)
```

### `pi-sensor`

```bash
chmod +x cli/pi-sensor
```

```bash
./cli/pi-sensor                 # asks pi-sensor.mykk.foo -> [office] 74.5°F  59%  (23.6°C)  (1s ago)
./cli/pi-sensor 192.168.1.234   # the IP works too
./cli/pi-sensor --json          # raw JSON, same as /sensor
./cli/pi-sensor --text          # the Pico's human-readable /text line, e.g. 74.6°F 52% (11s ago)
./cli/pi-sensor --watch 10      # refresh every 10 s with a timestamp, Ctrl+C to stop
```

### Tip: use a real domain you own for LAN DNS

I set up two names on my own domain that only resolve inside my home network: `pi-sensor.mykk.foo` points to the sensor (192.168.1.234), and `pi-badge.mykk.foo` points to the display (192.168.1.222). From my Mac:

```bash
curl http://pi-sensor.mykk.foo/text
```

```text
74.0°F 53% (23s ago)
```

> **Tip:** for LAN DNS, use a real domain you own rather than `.local` or a made-up TLD. `.local` is reserved for mDNS, and made-up TLDs like `.lan` or `.home` can collide with names that get registered later. A subdomain of your own domain is yours, so nothing else can claim it.

The names are served by my router, so the Picos don't need mDNS in MicroPython for this. They keep their IPs, and the router maps the names to them. The sensor's UDP sends to the badge still go to the IP `192.168.1.222`, so the badge doesn't depend on DNS at all.

If a name ever stops resolving, `pi-sensor` tells you and suggests the IP:

```text
pi-sensor: can't look up the name 'pi-sensor.mykk.foo' (...). LAN DNS may be down or this computer may not use it. Try the IP instead: pi-sensor 192.168.1.234
```

### It works on hardware

On December 7, 2026 at 7:16 PM ET, I ran `./cli/pi-sensor --watch 10` on my MacBook and got this from the sensor Pico across the room:

```text
19:16:21  [office] 74.5°F  59%  (23.6°C)  (1s ago)
19:16:35  [office] 74.5°F  59%  (23.6°C)  (12s ago)
19:16:46  [office] 74.5°F  59%  (23.6°C)  (23s ago)
```

The temperature and humidity match what the badge shows. `age_s` counts up from 1 to 23 s because the sensor takes a new reading every 30 s. That's expected: the number tells you how fresh the reading is, not whether something is wrong. And my Mac is on the 192.168.50.x subnet, so this also confirmed that the pull approach gets through the router.

## Obstacles & fixes

### 1. UDP broadcasts don't cross from one subnet to another

- **What we saw:** the sensor's UDP broadcasts reached the display Pico on 192.168.1.x, but my MacBook is on 192.168.50.x.
- **Cause:** broadcasts stay inside their own subnet. The router doesn't forward them.
- **Fix:** switch to a pull model. The sensor Pico serves its latest reading over HTTP on port 80, and the computer asks for it. Normal TCP traffic between the subnets goes through the router.

### 2. curl said "Couldn't connect to server" right after the reset

- **What we saw:**
  ```text
  curl http://192.168.1.234/sensor
  curl: (7) Failed to connect to 192.168.1.234 port 80 after 20 ms: Couldn't connect to server
  ```
- **Cause:** the command ran right after `+ reset`. The Pico was still booting and joining Wi-Fi, which takes about 15 seconds, so nothing was listening yet.
- **Fix:** wait about 15–20 seconds after a reset, then try again. You can also run `mpremote connect id:<SENSOR_SERIAL> run sensor.py` to watch the log until `http: listening on …` appears.

### 3. The new code went to the wrong Pico

- **What we saw:** curl got Connection refused (Errno 61).
- **Cause:** a second Pico W with no headers soldered was plugged into the Mac, and it had taken the `/dev/cu.usbmodem11401` port name we were using for the sensor. `sensor.py` landed on that board, and the real sensor Pico never got it. `mpremote connect list` shows each board's USB serial number, which is how we spotted it. Port names follow the USB socket, not the board, so they can point to a different Pico from one day to the next.
- **Fix:**
  - Remove `main.py` from the wrong board.
  - Pick the board by serial number instead of by port: `mpremote connect id:<SENSOR_SERIAL> …`. The serial stays with the board.
  - Load it again onto the real sensor Pico.

### 4. The tests failed on the Mac but passed on Linux

- **What we saw:** the unit tests and the loop test passed on my Linux test machine, but on the Mac the test log showed:
  ```text
  http: listener error [Errno 35] Resource temporarily unavailable, reopening
  ```
- **Cause:** a non-blocking socket reports "nothing to read yet" with the error code EAGAIN, but that code isn't the same number everywhere. It's 11 on Linux and on the Pico's MicroPython, and 35 on macOS. The code only knew about 11, so on the Mac it treated "nothing yet" as a broken listener and kept closing and reopening it.
- **Fix:** accept both numbers, plus ETIMEDOUT.

```python
_WOULD_BLOCK = (11, 35, 110)  # EAGAIN/EWOULDBLOCK (11 Linux/Pico, 35 macOS), ETIMEDOUT


def _would_block(e):
    """True if an OSError just means 'no data yet' on a non-blocking socket."""
    return not e.args or e.args[0] in _WOULD_BLOCK
```

This was a test-only problem, because the Pico itself uses 11. It's still worth fixing: the tests run on the Mac too.

### 5. Port 80, and the fallback to 8080

- **What we saw:** nothing broke. This one was a design choice.
- **Cause:** on a normal computer, ports below 1024 need admin rights. MicroPython on the Pico doesn't have that restriction, so port 80 works, and it means no `:port` in the URL.
- **Fix (ready if needed):** if port 80 ever fails to open, the log says `http: cannot listen on port 80: …`, and it retries every 30 s. To move it, set `HTTP_PORT = 8080` in `sensor.py`, then use `curl http://pi-sensor.mykk.foo:8080/sensor` and `./cli/pi-sensor --port 8080`.

## Wrapping up the build so far

Four builds, two Picos, one breadboard and a DHT22:

1. A clock and name badge on an e-ink display.
2. A wireless temperature and humidity sensor.
3. The sensor's readings on the badge.
4. The same readings in a terminal on any computer on the network.

The sensor Pico now does two jobs at once without either getting in the other's way. It pushes readings to the badge over UDP, and it answers any computer that asks over HTTP.

## Next: a LAN-only blog for my daughter

The sensor Pico now answers any computer on the network. Next, a spare Pico W with no header pins gets a job of its own. **Part 5** turns it into a small blog server that stays on our home network, so my 10-year-old can write, save drafts and publish posts without putting anything on the internet.
