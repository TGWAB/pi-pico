# main.py - LAN-only kids' blog server for a Raspberry Pi Pico W.
#
# Firmware: Pimoroni MicroPython v1.29.0-2 for Pico W
#   picow-v1.29.0-2-pimoroni-micropython.uf2
# Wi-Fi details and the editor password come from secrets.py on the Pico
# (copy secrets_template.py to secrets.py and fill it in).
#
# What it does:
#   * blinks the on-board LED on boot, joins Wi-Fi, keeps the LED on while
#     connected, and reconnects if Wi-Fi drops
#   * serves the blog from blog.py on http://<pico-ip>/ (port 80)
#   * sets the clock from NTP once (only for post dates; works without it)
#
# LAN ONLY: do not port-forward, tunnel or expose this to the internet.

import gc
import time

import blog

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

HTTP_PORT = 80
HOSTNAME = "kidsblog"            # try http://kidsblog.local/ (may not resolve on macOS)
WIFI_COUNTRY = "US"
WIFI_TIMEOUT_MS = 20000          # give up one connect attempt after 20 s
WIFI_RETRY_MS = 10000            # wait this long between reconnect attempts
WIFI_CHECK_MS = 5000             # how often to check the link while connected
CLIENT_TIMEOUT_MS = 8000         # drop a client that doesn't finish its request
NTP_ENABLED = True               # set clock from the internet for post dates
NTP_RESYNC_MS = 6 * 60 * 60 * 1000

wlan = None
srv = None
led = None


def sleep_ms(ms):
    try:
        time.sleep_ms(ms)
    except AttributeError:
        time.sleep(ms / 1000)


def ticks():
    return time.ticks_ms()


def elapsed(since):
    return time.ticks_diff(time.ticks_ms(), since)


# ---------------------------------------------------------------------------
# LED
# ---------------------------------------------------------------------------

def led_set(on):
    if led is not None:
        try:
            led.value(1 if on else 0)
        except Exception:
            pass


def led_boot_blink(n=3):
    for _ in range(n):
        led_set(True)
        sleep_ms(120)
        led_set(False)
        sleep_ms(120)


# ---------------------------------------------------------------------------
# Wi-Fi
# ---------------------------------------------------------------------------

def wifi_setup():
    global wlan
    import network
    try:
        import rp2
        rp2.country(WIFI_COUNTRY)
    except Exception:
        pass
    try:
        network.hostname(HOSTNAME)   # before the interface comes up
    except Exception as e:
        print("wifi: hostname not set:", e)
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        wlan.config(pm=network.WLAN.PM_NONE)   # no power-save: pages load faster
    except Exception as e:
        print("wifi: pm config failed:", e)


def wifi_connected():
    try:
        return wlan is not None and wlan.isconnected()
    except Exception:
        return False


def wifi_connect():
    """One connection attempt (blocks up to WIFI_TIMEOUT_MS)."""
    import secrets
    if wifi_connected():
        return True
    try:
        wlan.disconnect()
    except Exception:
        pass
    print("wifi: connecting...")
    led_set(False)
    try:
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
    except Exception as e:
        print("wifi: connect error:", e)
        return False
    start = ticks()
    while not wlan.isconnected():
        st = wlan.status()
        if st < 0:
            print("wifi: failed, status", st)
            return False
        if elapsed(start) >= WIFI_TIMEOUT_MS:
            print("wifi: timeout, status", st)
            return False
        sleep_ms(250)
    ip = wlan.ifconfig()[0]
    led_set(True)
    print("wifi: connected")
    print("blog: open http://{}/ in a browser on the home network".format(ip))
    print("blog: or try http://{}.local/ (may not work on every device)".format(HOSTNAME))
    return True


def sync_clock():
    if not NTP_ENABLED:
        return
    try:
        import ntptime
        ntptime.timeout = 3
        ntptime.settime()
        t = time.gmtime(time.time() + blog.eastern_offset_s(time.time()))
        print("clock: set from NTP, {:04d}-{:02d}-{:02d} {:02d}:{:02d} Eastern".format(
            t[0], t[1], t[2], t[3], t[4]))
    except Exception as e:
        print("clock: NTP failed ({}); posts will have no date until it works".format(e))


# ---------------------------------------------------------------------------
# HTTP listener (one client at a time)
# ---------------------------------------------------------------------------

def _close(s):
    if s is not None:
        try:
            s.close()
        except Exception:
            pass


def http_open():
    global srv
    import socket
    http_close()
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
        srv = s
        print("http: listening on port", HTTP_PORT)
    except Exception as e:
        print("http: cannot listen on port {}: {}".format(HTTP_PORT, e))
        _close(s)
        srv = None


def http_close():
    global srv
    _close(srv)
    srv = None


def _reply_error(cl, status, reason):
    try:
        blog.send_response(cl, blog.error_response(status, reason))
    except Exception:
        pass


def serve_one():
    """Accept and answer at most one client.

    Returns True if a client was handled, False if nothing was waiting.
    """
    if srv is None:
        return False
    try:
        cl, addr = srv.accept()
    except OSError as e:
        if e.args and e.args[0] in (11, 35, 110):   # nothing waiting
            return False
        print("http: accept error:", e)
        http_close()
        return False

    buf = bytearray()
    start = ticks()
    req = None
    try:
        cl.settimeout(0.2)
        while True:
            try:
                chunk = cl.recv(512)
                if chunk == b"":
                    break                   # client closed
                if chunk:
                    buf.extend(chunk)
            except OSError as e:
                if not (e.args and e.args[0] in (11, 35, 110)):
                    raise
            state, req, err = blog.parse_request(buf)
            if state == blog.COMPLETE:
                break
            if state == blog.BAD:
                _reply_error(cl, err[0], err[1])
                return True
            if elapsed(start) > CLIENT_TIMEOUT_MS:
                _reply_error(cl, 400, "Bad Request")
                return True
        if req is None:
            return True                     # closed before sending anything useful

        try:
            resp = blog.handle_request(req)
        except Exception as e:
            print("blog: error handling {} {}: {}".format(req.method, req.path, e))
            resp = blog.error_response(500, "Internal Server Error")
        print("http: {} {} -> {}".format(req.method, req.path, resp.status))
        buf = None
        gc.collect()
        try:
            cl.settimeout(5)                # blocking-with-timeout while sending
        except Exception:
            pass
        try:
            blog.send_response(cl, resp, head_only=(req.method == "HEAD"))
        except Exception as e:
            print("http: send failed:", e)
    except Exception as e:
        print("http: client error:", e)
    finally:
        _close(cl)
        buf = None
        req = None
        gc.collect()
    return True


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main():
    global led
    try:
        from machine import Pin
        led = Pin("LED", Pin.OUT)
    except Exception as e:
        print("led: unavailable:", e)
    led_boot_blink()

    try:
        import secrets  # check the file exists early
    except ImportError:
        print("ERROR: secrets.py not found. Copy secrets_template.py to the Pico as "
              "secrets.py and fill in WIFI_SSID, WIFI_PASSWORD, EDITOR_PASSWORD "
              "and BLOG_TITLE.")
        while True:
            led_boot_blink(1)
            sleep_ms(800)

    blog.ensure_posts_dir()
    blog.STORE.load_index()
    print("blog: {} post(s) on flash, {} free".format(
        blog.STORE.count(), blog.human_bytes(blog.flash_free_bytes("/"))))
    if not blog.editor_password():
        print("blog: WARNING: EDITOR_PASSWORD is empty in secrets.py; editor is locked")

    wifi_setup()
    last_attempt = None
    last_check = ticks()
    last_ntp = None
    was_connected = False

    while True:
        if wifi_connected():
            if not was_connected:
                was_connected = True
                led_set(True)
                http_open()
            if NTP_ENABLED and (last_ntp is None or elapsed(last_ntp) >= NTP_RESYNC_MS
                                or not blog.clock_is_set()):
                if last_ntp is None or elapsed(last_ntp) >= 60000:
                    last_ntp = ticks()
                    sync_clock()
            if srv is None:
                http_open()
            if not serve_one():
                sleep_ms(20)     # idle: don't spin the CPU
            if elapsed(last_check) >= WIFI_CHECK_MS:
                last_check = ticks()
                if not wifi_connected():
                    print("wifi: connection lost")
        else:
            if was_connected:
                was_connected = False
                http_close()
            led_set(False)
            if last_attempt is None or elapsed(last_attempt) >= WIFI_RETRY_MS:
                last_attempt = ticks()
                wifi_connect()
            else:
                sleep_ms(200)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("stopped (Ctrl-C). Reset the Pico to start the blog again.")
        http_close()
        led_set(False)
