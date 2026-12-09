# Pico Inky Pack clock + name badge for Pimoroni MicroPython v1.29.0-2.
#
# Written for a Pico 2 W with the Pico Inky Pack (296x128, UC8151).
# Firmware: pico2_w-v1.29.0-2-pimoroni-micropython.uf2
# (Other Pico / Pico W / Pico 2 builds of the same release also work;
#  NTP needs a W board plus secrets.py.)
#
# Copy this file to the Pico as main.py so it runs at boot.
#
# Normal mode:
#   A — clock page
#   C — name-badge page
#   B — enter clock-set mode (clock page only)
# Set mode (clock page):
#   B — next field (hour, minute, year, month, day, done)
#   A — +1    C — -1
#   On "done", press A or C to save (seconds are set to 0).
#
# Time source: NTP over Wi-Fi when secrets.py is present, converted to
# US Eastern with DST. Otherwise the on-board RTC, set by hand with B.
#
# Wireless sensor: Wi-Fi now stays connected (reconnects if it drops). A
# non-blocking UDP socket listens on SENSOR_PORT for the JSON broadcast sent
# by sensor.py (a DHT22 on another Pico) and the clock-page footer shows
# name/brand on the left and temperature (F) / humidity on the right.

import json
import time

import machine
from picographics import DISPLAY_INKY_PACK, PicoGraphics

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Badge text. Defaults are generic. To set your own without editing this
# file, put NAME, BRAND and SITE in secrets.py (see secrets_example.py).
# SITE "" hides the third badge line.
NAME = "Your Name"
BRAND = "Your Brand"
SITE = ""

# True: 12-hour time with AM/PM. False: 24-hour.
TWELVE_HOUR = True

# Wi-Fi connect timeout, then a silent fallback to the RTC.
WIFI_TIMEOUT_MS = 20000
# If the boot-time sync fails, retry after these delays (ms), then every 15 min.
NTP_RETRY_MS = (60000, 120000, 300000, 900000)
# Two-letter Wi-Fi country code (sets legal channels/power on the CYW43 radio).
WIFI_COUNTRY = "US"

# Re-sync NTP around this local time each day (Wi-Fi stays connected).
NTP_HOUR = 3
NTP_MINUTE = 5

# --- Wireless sensor (sensor.py on another Pico) ---------------------------
# UDP port the sensor broadcasts to; must match PORT in sensor.py.
SENSOR_PORT = 5005
# Only accept packets with this "id". None = accept any sensor (fine for one).
SENSOR_ID_FILTER = None
# No packet for this long -> footer shows "--deg F" and "--%".
SENSOR_STALE_MS = 5 * 60 * 1000
# Sensor-only changes redraw at most this often (e-ink protection). Minute
# changes always redraw.
SENSOR_REDRAW_MIN_MS = 60 * 1000
# Decimals shown for temperature: 1 -> "70.5deg F", 0 -> "70deg F".
TEMP_DECIMALS = 1
# While Wi-Fi is down, try to reconnect this often (non-blocking).
WIFI_RECONNECT_MS = 15000
DEGREE = "\u00b0"  # bitmap8 has a degree glyph (font8 extra char, 3 px wide)

# Used only if the RTC looks unset (year < 2022) and NTP is not available.
DEFAULT_DATE = (2026, 12, 7, 12, 0, 0)  # year, month, day, hour, minute, second

# Buttons are active-low on GP12 / GP13 / GP14.
PIN_A = 12
PIN_B = 13
PIN_C = 14
DEBOUNCE_MS = 200

# 1-bit Inky Pack pens: 0 black, 15 white.
BLACK = 0
WHITE = 15

# Update speeds from UC8151::update_time() in pimoroni-pico:
#   0 ~ 4.5 s (cleanest), 2 ~ 0.8 s, 3 ~ 0.25 s (more ghosting).
SPEED_CLEAN = 0
SPEED_NORMAL = 2
SPEED_FAST = 3

PAGE_CLOCK = 0
PAGE_BADGE = 1

# Fields stepped by B in set mode, matching the official clock example.
CURSORS = ("hour", "minute", "year", "month", "day", "finish")

MONTHS = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

# ---------------------------------------------------------------------------
# Layout (296x128, bitmap8). PicoGraphics bitmap fonts are top-left origin:
# y is the top of the glyph, height is 8 * scale. Hershey fonts ("sans",
# etc.) were removed in v1.29.0; set_font("sans") raises ValueError.
# text(text, x, y, wordwrap=INT32_MAX, scale=2, angle=0, spacing=1)
# measure_text(text, scale, spacing=1, fixed_width=False)
# Default scale is 2 if omitted. Bitmap scale is effectively an integer
# (float values are passed through max(1.0, s) and truncated to uint8).
# Letter spacing is 1 * scale between glyphs, not after the last one.
#
# Clock page:
#   TIME  bitmap8 scale 7 (56 px)  y=4    -> 4..60
#         AM/PM (12-hour only) scale 3 (24 px), vertically centred on the time
#   DATE  bitmap8 scale 2 (16 px)  y=68   -> 68..84    "MMM DD, YYYY"
#   NAME  bitmap8 scale 2 (16 px)  y=94   -> 94..110    x=FOOTER_MARGIN (left)
#   BRAND bitmap8 scale 2 (16 px)  y=112  -> 112..128   x=FOOTER_MARGIN (left)
#   TEMP  "70.5deg F" same row as NAME, right-aligned to WIDTH-FOOTER_MARGIN
#   HUM   "38%"    same row as BRAND, right-aligned to WIDTH-FOOTER_MARGIN
#   Scale 2 for both columns: widest case is 8 + 170 (brand) + gap + 60
#   ("100.0deg F") + 8 = 246+gap of 296 px. footer_layout() steps down to
#   scale 1 if a longer name/brand ever stops fitting.
#   Time underline at y=62, date underline at y=86 (2 px below the glyphs).
#   In set mode the footer is replaced by a left-side hint and "done"
#   at y=94 (scale 2); the done underline is at y=112.
#
# Badge page:
#   NAME  bitmap8 scale 4 (32 px), then BRAND scale 3 (24 px),
#   then SITE scale 2 (16 px). Vertically centred as a group.
#   Scales shrink if a string is wider than the screen minus 8 px.
# ---------------------------------------------------------------------------

TIME_SCALE = 7
TIME_Y = 4
AMPM_SCALE = 3
DATE_SCALE = 2
DATE_Y = 68
FOOTER_SCALE = 2
FOOTER_MARGIN = 6   # px from the left/right screen edge
FOOTER_MIN_GAP = 12  # px minimum between the left and right columns
NAME_Y = 94
BRAND_Y = 112
TIME_UL_Y = TIME_Y + 8 * TIME_SCALE + 2  # 62
DATE_UL_Y = DATE_Y + 8 * DATE_SCALE + 2  # 86

# ---------------------------------------------------------------------------
# Pure helpers (unit-tested in CPython)
# ---------------------------------------------------------------------------


def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(month, year):
    if month == 2 and is_leap(year):
        return 29
    return (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def weekday_mon0(year, month, day):
    """Weekday for a Gregorian date: 0=Monday ... 6=Sunday (Python / RTC)."""
    # 1 Jan 0001 is a Monday in the proleptic Gregorian calendar.
    y = year - 1
    days = y * 365 + y // 4 - y // 100 + y // 400
    mdays = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    days += mdays[month - 1]
    if month > 2 and is_leap(year):
        days += 1
    days += day
    return (days - 1) % 7


def nth_weekday(year, month, weekday, n):
    """Day-of-month of the n-th weekday (0=Mon ... 6=Sun) in a month."""
    first = weekday_mon0(year, month, 1)
    return 1 + (weekday - first) % 7 + (n - 1) * 7


def second_sunday_in_march(year):
    return nth_weekday(year, 3, 6, 2)


def first_sunday_in_november(year):
    return nth_weekday(year, 11, 6, 1)


def eastern_offset_hours(year, month, day, hour, minute, second=0):
    """UTC offset for US Eastern at this UTC instant: -4 (EDT) or -5 (EST).

    DST starts at 02:00 EST (07:00 UTC) on the second Sunday in March,
    and ends at 02:00 EDT (06:00 UTC) on the first Sunday in November.
    """
    start = (year, 3, second_sunday_in_march(year), 7, 0, 0)
    end = (year, 11, first_sunday_in_november(year), 6, 0, 0)
    now = (year, month, day, hour, minute, second)
    if start <= now < end:
        return -4
    return -5


def apply_hours(year, month, day, hour, minute, second, hours):
    """Shift a civil datetime by a whole number of hours (may be negative)."""
    hour += hours
    while hour < 0:
        hour += 24
        day -= 1
        if day < 1:
            month -= 1
            if month < 1:
                month = 12
                year -= 1
            day = days_in_month(month, year)
    while hour >= 24:
        hour -= 24
        day += 1
        dim = days_in_month(month, year)
        if day > dim:
            day = 1
            month += 1
            if month > 12:
                month = 1
                year += 1
    return year, month, day, hour, minute, second


def utc_to_eastern(year, month, day, hour, minute, second=0):
    offset = eastern_offset_hours(year, month, day, hour, minute, second)
    return apply_hours(year, month, day, hour, minute, second, offset)


def unix_to_civil(unix_ts):
    """UTC civil datetime from seconds since 1970-01-01 00:00:00 UTC."""
    days, rem = divmod(int(unix_ts), 86400)
    hour, rem = divmod(rem, 3600)
    minute, second = divmod(rem, 60)
    year = 1970
    while True:
        diy = 366 if is_leap(year) else 365
        if days < diy:
            break
        days -= diy
        year += 1
    month = 1
    while True:
        dim = days_in_month(month, year)
        if days < dim:
            break
        days -= dim
        month += 1
    return year, month, days + 1, hour, minute, second


def format_date(year, month, day):
    """Return a date like 'Dec 07, 2026'."""
    return "{:s} {:02d}, {:04d}".format(MONTHS[month - 1], day, year)


def format_time(hour, minute, twelve_hour):
    """Return (time_string, ampm_or_None). Hours/minutes only, zero-padded."""
    if not twelve_hour:
        return "{:02d}:{:02d}".format(hour, minute), None
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12
    if display_hour == 0:
        display_hour = 12
    return "{:d}:{:02d}".format(display_hour, minute), suffix


def rtc_looks_unset(year, month, day):
    # MicroPython RP2 RTC often powers up as 2021-01-01 (or another pre-2022 date).
    return year < 2022


# --- Sensor reading helpers (pure; unit-tested in CPython) -------------------


def parse_reading(data, accept_id=None):
    """Parse a sensor.py UDP payload (bytes/str).

    Returns (sensor_id, temp_f, humidity, seq) or None if it is not a valid
    reading (bad JSON, missing/out-of-range values, or a different id).
    """
    try:
        if isinstance(data, (bytes, bytearray)):
            data = bytes(data).decode()
        obj = json.loads(data)
        t_f = float(obj["t_f"])
        h = float(obj["h"])
        sid = obj.get("id", "")
        seq = obj.get("seq", 0)
    except Exception:
        return None
    if accept_id is not None and sid != accept_id:
        return None
    if not (-40.0 <= t_f <= 176.0) or not (0.0 <= h <= 100.0):
        return None
    return sid, t_f, h, seq


def format_temp(t_f, decimals=1):
    """'70.5 deg F' style text: 1 decimal by default, whole degrees if
    decimals=0; '--degF' when t_f is None. (deg = DEGREE glyph.)"""
    if t_f is None:
        return "--" + DEGREE + "F"
    if decimals <= 0:
        text = "{:d}".format(int(round(t_f)))
    else:
        text = "{:.1f}".format(t_f)  # only 0 or 1 decimals are supported
    if text.startswith("-") and text.strip("-0.") == "":
        text = text[1:]  # avoid "-0.0"
    return text + DEGREE + "F"


def format_hum(h):
    """'38%'; '--%' when h is None."""
    if h is None:
        return "--%"
    return "{:d}%".format(int(round(h)))


def reading_is_stale(age_ms, stale_ms):
    """age_ms is ticks_diff(now, received). A negative age means the tick
    counter wrapped, so treat it as stale too."""
    return age_ms < 0 or age_ms >= stale_ms


def should_redraw(minute_changed, text_changed, ms_since_draw, min_interval_ms):
    """Redraw on a minute change, or on a sensor-text change at most once per
    min_interval_ms (e-ink protection)."""
    if minute_changed:
        return True
    return text_changed and ms_since_draw >= min_interval_ms


def footer_layout(measure, width, margin, gap, name, brand, temp, hum, max_scale=2):
    """Pick the footer scale and x positions.

    measure(text, scale) -> pixel width. temp/hum should be the WIDEST strings
    that can occur (e.g. '-99.9degF', '100%') so the scale never flips between
    readings. Returns a dict: scale, left_x (x of the left column) and
    right_edge (x where right-aligned text must end). Steps down from
    max_scale to 1 until both columns fit with margins and gap; if even
    scale 1 does not fit it still returns scale 1.
    """
    scale = max_scale
    while scale > 1:
        left_w = max(measure(name, scale), measure(brand, scale))
        right_w = max(measure(temp, scale), measure(hum, scale))
        if margin + left_w + gap + right_w + margin <= width:
            break
        scale -= 1
    return {"scale": scale, "left_x": margin, "right_edge": width - margin}


# ---------------------------------------------------------------------------
# Hardware and UI (only used when this file is run as the main script)
# ---------------------------------------------------------------------------

# Pending button index set from the IRQ (0=A, 1=B, 2=C). The handler only
# records the press; drawing and RTC writes happen in the main loop.
_pending_button = None
_last_irq_ms = 0

display = None
rtc = None
button_pins = None
WIDTH = 296
HEIGHT = 128

page = PAGE_CLOCK
set_clock = False
cursor = 0
year = 2026
month = 12
day = 7
hour = 12
minute = 0
# last drawn clock minute; None forces a first draw
last_drawn = None
needs_set_hint = False
last_ntp_day = None
clock_synced = False

# Footer / sensor state
footer_cfg = None         # dict from footer_layout(), set in setup()
last_draw_ms = 0          # ticks_ms of the last clock-page draw
last_drawn_texts = None   # (temp_text, hum_text) shown by the last draw
reading = None            # (sensor_id, temp_f, humidity, seq) or None
reading_ms = 0            # ticks_ms when `reading` arrived

# Wi-Fi / UDP state
wlan = None
wifi_creds = None         # (ssid, password) or None if no secrets.py
_wifi_was_up = False
_wifi_last_try_ms = 0
udp_sock = None


def _on_button(pin):
    """IRQ handler: record which button was pressed, with 200 ms debounce."""
    global _pending_button, _last_irq_ms
    now = time.ticks_ms()
    if time.ticks_diff(now, _last_irq_ms) < DEBOUNCE_MS:
        return
    _last_irq_ms = now
    # Identify the pin without allocating; do not draw here.
    if pin is button_pins[0]:
        _pending_button = 0
    elif pin is button_pins[1]:
        _pending_button = 1
    elif pin is button_pins[2]:
        _pending_button = 2


def _take_press():
    global _pending_button
    btn = _pending_button
    _pending_button = None
    return btn


def _centred_x(text, scale, fixed_width=False):
    width = display.measure_text(text, scale, 1, fixed_width)
    return int((WIDTH - width) / 2), width


def _fit_scale(text, max_scale, max_width):
    scale = max_scale
    while scale > 1 and display.measure_text(text, scale) > max_width:
        scale -= 1
    return scale


def _draw_text(text, x, y, scale, fixed_width=False):
    display.text(text, x, y, scale=scale, fixed_width=fixed_width)


def _underline(x, width, y):
    if width > 0:
        display.line(x, y, x + width, y)


def _read_rtc():
    global year, month, day, hour, minute
    y, mo, d, _wd, h, mi, _s, _ss = rtc.datetime()
    year, month, day, hour, minute = y, mo, d, h, mi


def _write_rtc(second=0):
    wd = weekday_mon0(year, month, day)
    rtc.datetime((year, month, day, wd, hour, minute, second, 0))


def _draw_time_and_date():
    """Draw centred time (HH:MM, optional AM/PM) and the date. Return geometry
    used to underline the field being edited.
    """
    display.set_font("bitmap8")
    display.set_pen(BLACK)

    time_str, ampm = format_time(hour, minute, TWELVE_HOUR)
    hh, mm = time_str.split(":")

    # Digits are fixed-width so "1" does not shift the time as the hour changes.
    # The colon stays at its natural (narrow) width so it does not look padded.
    hh_w = display.measure_text(hh, TIME_SCALE, 1, True)
    colon_w = display.measure_text(":", TIME_SCALE)
    mm_w = display.measure_text(mm, TIME_SCALE, 1, True)
    gap = TIME_SCALE
    group_w = hh_w + gap + colon_w + gap + mm_w
    ampm_w = 0
    if ampm:
        ampm_w = display.measure_text(ampm, AMPM_SCALE)
        group_w = group_w + gap + ampm_w
    x = int((WIDTH - group_w) / 2)
    hh_x = x
    colon_x = hh_x + hh_w + gap
    mm_x = colon_x + colon_w + gap
    _draw_text(hh, hh_x, TIME_Y, TIME_SCALE, fixed_width=True)
    _draw_text(":", colon_x, TIME_Y, TIME_SCALE)
    _draw_text(mm, mm_x, TIME_Y, TIME_SCALE, fixed_width=True)
    if ampm:
        ampm_x = mm_x + mm_w + gap
        ampm_y = TIME_Y + (8 * TIME_SCALE - 8 * AMPM_SCALE) // 2
        _draw_text(ampm, ampm_x, ampm_y, AMPM_SCALE)

    date = format_date(year, month, day)
    date_x, date_w = _centred_x(date, DATE_SCALE)
    _draw_text(date, date_x, DATE_Y, DATE_SCALE)

    # Prefix widths of "MMM", "MMM DD", "MMM DD, " for field underlines.
    mon_w = display.measure_text(date[0:3], DATE_SCALE)
    day_w = display.measure_text(date[4:6], DATE_SCALE)
    day_off = display.measure_text(date[0:4], DATE_SCALE)
    year_w = display.measure_text(date[8:12], DATE_SCALE)
    year_off = display.measure_text(date[0:8], DATE_SCALE)

    return {
        "hh_x": hh_x,
        "hh_w": hh_w,
        "mm_x": mm_x,
        "mm_w": mm_w,
        "date_x": date_x,
        "mon_w": mon_w,
        "day_w": day_w,
        "day_off": day_off,
        "year_w": year_w,
        "year_off": year_off,
    }


def _draw_clock_footer(geom):
    display.set_font("bitmap8")
    display.set_pen(BLACK)
    if set_clock:
        # Hint on the left, "done" on the right at NAME_Y so the underline
        # (2 px below the 16 px glyph) stays on-screen at y=112.
        hint = "A +1   C -1   B next"
        _draw_text(hint, 8, NAME_Y + 4, 1)
        done_w = display.measure_text("done", FOOTER_SCALE)
        done_x = WIDTH - done_w - 8
        done_y = NAME_Y
        _draw_text("done", done_x, done_y, FOOTER_SCALE)
        field = CURSORS[cursor]
        if field == "hour":
            _underline(geom["hh_x"], geom["hh_w"], TIME_UL_Y)
        elif field == "minute":
            _underline(geom["mm_x"], geom["mm_w"], TIME_UL_Y)
        elif field == "year":
            _underline(geom["date_x"] + geom["year_off"], geom["year_w"], DATE_UL_Y)
        elif field == "month":
            _underline(geom["date_x"], geom["mon_w"], DATE_UL_Y)
        elif field == "day":
            _underline(geom["date_x"] + geom["day_off"], geom["day_w"], DATE_UL_Y)
        elif field == "finish":
            _underline(done_x, done_w, done_y + 8 * FOOTER_SCALE + 2)
        return

    if needs_set_hint and not clock_synced:
        hint = "B: set clock"
        hx, _ = _centred_x(hint, FOOTER_SCALE)
        _draw_text(hint, hx, NAME_Y, FOOTER_SCALE)
        return

    # Left column: name and brand. Right column: temperature and humidity,
    # each right-aligned to the same edge, on the same two rows.
    scale = footer_cfg["scale"]
    left_x = footer_cfg["left_x"]
    right_edge = footer_cfg["right_edge"]
    temp_text, hum_text = _footer_texts()
    _draw_text(NAME, left_x, NAME_Y, scale)
    _draw_text(BRAND, left_x, BRAND_Y, scale)
    temp_w = display.measure_text(temp_text, scale)
    hum_w = display.measure_text(hum_text, scale)
    _draw_text(temp_text, right_edge - temp_w, NAME_Y, scale)
    _draw_text(hum_text, right_edge - hum_w, BRAND_Y, scale)


def draw_clock(speed):
    display.set_pen(WHITE)
    display.clear()
    geom = _draw_time_and_date()
    _draw_clock_footer(geom)
    display.set_update_speed(speed)
    display.update()


def draw_badge():
    """Name badge, drawn once on entry with a clean full refresh."""
    display.set_font("bitmap8")
    display.set_pen(WHITE)
    display.clear()
    display.set_pen(BLACK)

    max_w = WIDTH - 8
    name_scale = _fit_scale(NAME, 4, max_w)
    brand_scale = _fit_scale(BRAND, 3, max_w)
    site_scale = _fit_scale(SITE, 2, max_w) if SITE else 0

    name_h = 8 * name_scale
    brand_h = 8 * brand_scale
    site_h = 8 * site_scale if SITE else 0
    gap = 10
    group_h = name_h + gap + brand_h
    if SITE:
        group_h += gap + site_h
    y = int((HEIGHT - group_h) / 2)

    nx, _ = _centred_x(NAME, name_scale)
    _draw_text(NAME, nx, y, name_scale)
    y += name_h + gap
    bx, _ = _centred_x(BRAND, brand_scale)
    _draw_text(BRAND, bx, y, brand_scale)
    if SITE:
        y += brand_h + gap
        sx, _ = _centred_x(SITE, site_scale)
        _draw_text(SITE, sx, y, site_scale)

    display.set_update_speed(SPEED_CLEAN)
    display.update()


def _footer_texts():
    """(temp_text, hum_text) for the current reading; '--' placeholders when
    there is none (or it is stale)."""
    if reading is None:
        return format_temp(None), format_hum(None)
    return format_temp(reading[1], TEMP_DECIMALS), format_hum(reading[2])


def _show_clock(speed=None):
    global last_drawn, last_draw_ms, last_drawn_texts
    if speed is None:
        if set_clock:
            speed = SPEED_FAST
        elif minute == 0:
            speed = SPEED_CLEAN
        else:
            speed = SPEED_NORMAL
    draw_clock(speed)
    last_drawn = (year, month, day, hour, minute)
    last_draw_ms = time.ticks_ms()
    last_drawn_texts = _footer_texts()


def _ntp_via_socket():
    """Minimal NTP client used if the ntptime module is missing."""
    import socket
    import struct

    addr = socket.getaddrinfo("pool.ntp.org", 123)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(5)
        query = b"\x1b" + b"\x00" * 47
        sock.sendto(query, addr)
        msg = sock.recv(48)
    finally:
        sock.close()
    # NTP timestamp is seconds since 1900-01-01; Unix epoch is 70 years later.
    ntp = struct.unpack("!I", msg[40:44])[0]
    unix = ntp - 2208988800
    return unix_to_civil(unix)


def _apply_badge_text():
    """Override NAME, BRAND and SITE from secrets.py when those are strings."""
    global NAME, BRAND, SITE
    try:
        import secrets
    except ImportError:
        return
    for key in ("NAME", "BRAND", "SITE"):
        val = getattr(secrets, key, None)
        if isinstance(val, str):
            globals()[key] = val


def _load_wifi_creds():
    """Return (ssid, password) from secrets.py, or None if unavailable."""
    try:
        import secrets
        ssid = secrets.WIFI_SSID
        password = secrets.WIFI_PASSWORD
    except (ImportError, AttributeError):
        return None
    if not ssid:
        return None
    return ssid, password


def _wifi_init():
    """Create the WLAN interface (once). Return it, or None without Wi-Fi."""
    global wlan
    if wlan is not None:
        return wlan
    try:
        import network
    except ImportError:
        return None
    try:
        import rp2
        rp2.country(WIFI_COUNTRY)
    except Exception:
        pass
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        # No power-save: otherwise the radio can miss the sensor's broadcasts.
        wlan.config(pm=network.WLAN.PM_NONE)
    except Exception as e:
        print("wifi: pm config failed:", e)
    return wlan


def wifi_connect_blocking():
    """Connect (if needed) and wait up to WIFI_TIMEOUT_MS. True if connected.
    Wi-Fi is left ON afterwards."""
    global _wifi_last_try_ms
    if wifi_creds is None or _wifi_init() is None:
        return False
    if wlan.isconnected():
        return True
    ssid, password = wifi_creds
    print("wifi: connecting to", ssid)
    wlan.connect(ssid, password)
    _wifi_last_try_ms = time.ticks_ms()
    start = time.ticks_ms()
    while not wlan.isconnected():
        st = wlan.status()
        # Negative status = hard failure (wrong password, no AP, etc.)
        if st < 0:
            print("wifi: failed, status", st)
            return False
        if time.ticks_diff(time.ticks_ms(), start) >= WIFI_TIMEOUT_MS:
            print("wifi: timeout, status", st)
            return False
        time.sleep(0.25)
    print("wifi: connected", wlan.ifconfig()[0])
    return True


def _open_udp():
    """(Re)create the non-blocking UDP listener on SENSOR_PORT."""
    global udp_sock
    import socket
    if udp_sock is not None:
        try:
            udp_sock.close()
        except Exception:
            pass
        udp_sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", SENSOR_PORT))
        sock.setblocking(False)
        udp_sock = sock
        print("udp: listening on port", SENSOR_PORT)
    except Exception as e:
        print("udp: open failed:", e)


def wifi_poll():
    """Call every loop. Keeps Wi-Fi up without blocking (a reconnect is just
    wlan.connect(), checked again on later loops) and reopens the UDP socket
    after a drop."""
    global _wifi_was_up, _wifi_last_try_ms
    if wifi_creds is None or wlan is None:
        return
    up = wlan.isconnected()
    if up:
        if not _wifi_was_up:
            print("wifi: up", wlan.ifconfig()[0])
            _open_udp()
        elif udp_sock is None:
            _open_udp()
        _wifi_was_up = True
        return
    if _wifi_was_up:
        print("wifi: dropped")
        _wifi_was_up = False
    now = time.ticks_ms()
    if time.ticks_diff(now, _wifi_last_try_ms) < WIFI_RECONNECT_MS:
        return
    st = wlan.status()
    if st in (1, 2):  # STAT_CONNECTING / link joined, waiting for an IP
        return
    _wifi_last_try_ms = now
    print("wifi: reconnecting, status", st)
    try:
        wlan.connect(wifi_creds[0], wifi_creds[1])
    except Exception as e:
        print("wifi: reconnect error:", e)


def poll_sensor():
    """Drain the UDP socket (non-blocking) and drop a stale reading."""
    global reading, reading_ms
    if udp_sock is not None:
        for _ in range(8):  # at most a few packets per loop
            try:
                data, addr = udp_sock.recvfrom(256)
            except OSError:
                break  # EAGAIN: nothing waiting
            parsed = parse_reading(data, SENSOR_ID_FILTER)
            if parsed is None:
                print("sensor: ignored packet from", addr[0], data[:40])
                continue
            reading = parsed
            reading_ms = time.ticks_ms()
            print("sensor:", parsed, "from", addr[0])
    if reading is not None:
        age = time.ticks_diff(time.ticks_ms(), reading_ms)
        if reading_is_stale(age, SENSOR_STALE_MS):
            print("sensor: stale, clearing reading")
            reading = None


def sync_ntp():
    """Set the RTC to US Eastern from NTP. Return True on success.

    Joins Wi-Fi if needed and LEAVES it connected (the UDP listener needs it).
    Any failure (no network module, no secrets.py, timeout, DNS, etc.)
    is swallowed so the clock can fall back to the manual RTC.
    """
    try:
        if not wifi_connect_blocking():
            return False

        civil = None
        try:
            import ntptime
            try:
                ntptime.timeout = 5
            except Exception:
                pass
            for attempt in range(3):
                try:
                    ntptime.settime()  # writes UTC into the RTC
                    y, mo, d, _wd, h, mi, s, _ss = rtc.datetime()
                    civil = (y, mo, d, h, mi, s)
                    break
                except OSError as e:
                    print("ntp: attempt", attempt + 1, "failed:", e)
                    time.sleep(1)
        except ImportError:
            civil = _ntp_via_socket()
        if civil is None:
            return False
        print("ntp: UTC", civil)

        ey, emo, ed, eh, emi, es = utc_to_eastern(*civil)
        wd = weekday_mon0(ey, emo, ed)
        rtc.datetime((ey, emo, ed, wd, eh, emi, es, 0))
        return True
    except Exception as e:
        print("sync_ntp error:", e)
        return False


_retry_index = 0
_last_retry_ms = 0


def _maybe_retry_ntp():
    """Keep retrying NTP until the first successful sync (or a manual set)."""
    global _retry_index, _last_retry_ms, clock_synced, needs_set_hint, last_ntp_day
    if clock_synced or set_clock or page != PAGE_CLOCK:
        return
    delay = NTP_RETRY_MS[min(_retry_index, len(NTP_RETRY_MS) - 1)]
    if time.ticks_diff(time.ticks_ms(), _last_retry_ms) < delay:
        return
    _retry_index += 1
    ok = sync_ntp()
    _last_retry_ms = time.ticks_ms()
    if ok:
        clock_synced = True
        needs_set_hint = False
        _read_rtc()
        last_ntp_day = (year, month, day)
        _show_clock(SPEED_CLEAN)


def _maybe_daily_ntp():
    global last_ntp_day, clock_synced, needs_set_hint
    if set_clock or page != PAGE_CLOCK:
        return
    if hour != NTP_HOUR or minute < NTP_MINUTE:
        return
    if last_ntp_day == (year, month, day):
        return
    # Mark the day first so a failure does not retry every loop this minute.
    last_ntp_day = (year, month, day)
    if sync_ntp():
        clock_synced = True
        needs_set_hint = False
        _read_rtc()
        _show_clock(SPEED_CLEAN)


def _adjust_field(adjust):
    global year, month, day, hour, minute, set_clock, needs_set_hint, clock_synced
    field = CURSORS[cursor]
    if field == "finish":
        if adjust != 0:
            set_clock = False
            needs_set_hint = False
            clock_synced = True  # user confirmed the time
            _write_rtc(second=0)
        return
    if field == "year":
        year += adjust
        year = max(year, 2022)
        day = min(day, days_in_month(month, year))
    elif field == "month":
        month += adjust
        month = min(max(month, 1), 12)
        day = min(day, days_in_month(month, year))
    elif field == "day":
        day += adjust
        day = min(max(day, 1), days_in_month(month, year))
    elif field == "hour":
        hour = (hour + adjust) % 24
    elif field == "minute":
        minute = (minute + adjust) % 60


def handle_button(btn):
    """btn: 0=A, 1=B, 2=C. Called from the main loop, never from the IRQ."""
    global page, set_clock, cursor

    if set_clock:
        if btn == 1:  # B: next field
            cursor = (cursor + 1) % len(CURSORS)
            _show_clock(SPEED_FAST)
            return
        if btn == 0:  # A: +1
            _adjust_field(1)
            _show_clock(SPEED_FAST)
            return
        if btn == 2:  # C: -1
            _adjust_field(-1)
            _show_clock(SPEED_FAST)
            return

    if btn == 0:  # A: clock page
        if page != PAGE_CLOCK:
            page = PAGE_CLOCK
            _read_rtc()
            _show_clock(SPEED_CLEAN)
        return
    if btn == 2:  # C: badge page
        if page != PAGE_BADGE:
            page = PAGE_BADGE
            draw_badge()
        return
    if btn == 1:  # B: set clock, only from the clock page
        if page == PAGE_CLOCK:
            _read_rtc()
            cursor = 0
            set_clock = True
            _show_clock(SPEED_FAST)


def setup():
    global display, rtc, button_pins, WIDTH, HEIGHT
    global needs_set_hint, clock_synced, last_ntp_day, _last_retry_ms
    global footer_cfg, wifi_creds

    _apply_badge_text()
    display = PicoGraphics(display=DISPLAY_INKY_PACK)
    WIDTH, HEIGHT = display.get_bounds()
    display.set_font("bitmap8")

    # Footer scale from the WIDEST strings that can appear, so it is fixed.
    footer_cfg = footer_layout(
        lambda text, scale: display.measure_text(text, scale),
        WIDTH, FOOTER_MARGIN, FOOTER_MIN_GAP,
        NAME, BRAND, "-99.9" + DEGREE + "F", "100%", FOOTER_SCALE,
    )
    print("footer:", footer_cfg)
    wifi_creds = _load_wifi_creds()

    rtc = machine.RTC()

    button_pins = (
        machine.Pin(PIN_A, machine.Pin.IN, pull=machine.Pin.PULL_UP),
        machine.Pin(PIN_B, machine.Pin.IN, pull=machine.Pin.PULL_UP),
        machine.Pin(PIN_C, machine.Pin.IN, pull=machine.Pin.PULL_UP),
    )
    for p in button_pins:
        p.irq(trigger=machine.Pin.IRQ_FALLING, handler=_on_button)

    _read_rtc()
    if rtc_looks_unset(year, month, day):
        y, mo, d, h, mi, s = DEFAULT_DATE
        wd = weekday_mon0(y, mo, d)
        rtc.datetime((y, mo, d, wd, h, mi, s, 0))
        _read_rtc()
        needs_set_hint = True

    # NTP is the primary time source on a Pico W / Pico 2 W with secrets.py.
    if sync_ntp():
        clock_synced = True
        needs_set_hint = False
        _read_rtc()
        last_ntp_day = (year, month, day)
    else:
        needs_set_hint = True  # show "B: set clock" until a retry succeeds
    _last_retry_ms = time.ticks_ms()

    _show_clock(SPEED_CLEAN)


def main():
    setup()
    while True:
        btn = _take_press()
        if btn is not None:
            handle_button(btn)

        # Always keep Wi-Fi up and the UDP queue drained, whatever the page.
        wifi_poll()
        poll_sensor()

        if page == PAGE_CLOCK and not set_clock:
            _read_rtc()
            current = (year, month, day, hour, minute)
            minute_changed = current != last_drawn
            text_changed = _footer_texts() != last_drawn_texts
            ms_since = time.ticks_diff(time.ticks_ms(), last_draw_ms)
            if should_redraw(minute_changed, text_changed, ms_since,
                             SENSOR_REDRAW_MIN_MS):
                if not minute_changed:
                    print("draw: sensor text changed", _footer_texts())
                _show_clock()
            _maybe_daily_ntp()
            _maybe_retry_ntp()

        time.sleep(0.05)


if __name__ == "__main__":
    main()
