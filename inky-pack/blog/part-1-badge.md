---
title: "E-Ink Pico Badge, Part 1: Building the Clock and Name Badge"
description: "A Raspberry Pi Pico W and a Pimoroni Pico Inky Pack become a 12-hour clock that sets itself over Wi-Fi, plus a name badge, switched with three buttons. Part 1 of 5, including everything that went wrong on the way."
tags: [raspberry-pi, pico, e-ink, micropython, maker, how-to]
thumbnail-img: /assets/img/inky-badge-part-1-clock.webp
---

> **DRAFT.** For review only. Not for publishing yet.

![The Pico Inky Pack showing 07:31 AM, Dec 07, 2026, and Michal Ferber / TechGuyWithABeard on the clock page](images/inky-badge-part-1-clock.webp)

# E-Ink Pico Badge, Part 1: Building the Clock and Name Badge

I had a Pimoroni Pico Inky Pack in the parts drawer and a question: can a 2.9-inch black-and-white e-paper screen be a desk clock and a conference badge at the same time? It can. This is part 1 of a five-part build:

1. **Part 1 (this post):** the clock and name badge.
2. **Part 2:** a second Pico with a DHT22 temperature and humidity sensor.
3. **Part 3:** the sensor's readings on the badge.
4. **Part 4:** reading the sensor from any computer on the network with one CLI command.
5. **Part 5:** a LAN-only blog for my daughter on a pinless Pico W.

I built all of this from my MacBook over USB. No Raspberry Pi needed.

![The first clock version: 07:31 AM, the date, and my name and brand centered in the footer](images/clock-badge-no-sensor.webp)

## Parts

| Part | Notes |
| --- | --- |
| [Raspberry Pi Pico W](https://www.raspberrypi.com/products/raspberry-pi-pico/) (with headers soldered) | RP2040 with 2.4 GHz Wi-Fi. The headers need to point down so the Pico plugs into the pack. |
| [Pimoroni Pico Inky Pack (PIM634)](https://shop.pimoroni.com/en-us/products/pico-inky-pack) | 2.9" 296×128 mono e-paper, buttons A, B and C, plus a reset button. Pimoroni's page currently says they no longer stock it. |
| USB data cable | Charge-only cables won't show the Pico to the Mac. |
| MacBook | Flashing and loading code with [mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html). |

Software: **Pimoroni MicroPython v1.29.0-2**. Use Pimoroni's build, not stock MicroPython, because only Pimoroni's includes the `picographics` driver for the Inky Pack.

## Step 1: Flash the firmware

Download the UF2 that matches your board from the [v1.29.0-2 release](https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2):

| Board | File | Boot drive name |
| --- | --- | --- |
| Pico W / Pico WH (RP2040) | [`picow-v1.29.0-2-pimoroni-micropython.uf2`](https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/picow-v1.29.0-2-pimoroni-micropython.uf2) | `RPI-RP2` |
| Pico 2 W (RP2350) | [`pico2_w-v1.29.0-2-pimoroni-micropython.uf2`](https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/pico2_w-v1.29.0-2-pimoroni-micropython.uf2) | `RP2350` |

1. Plug the Pico into the back of the Inky Pack. The pack's sockets take the Pico's pins.
2. Hold **BOOTSEL** on the Pico, plug the USB cable into the Mac, and let go.
3. A drive appears in Finder. Drag the UF2 onto it. The drive disappears after a few seconds. That means it worked.

Install mpremote if you don't have it (`pipx install mpremote`), then check that the Pico is there:

```bash
mpremote connect list
```

Look for a `/dev/cu.usbmodem…` line that says **MicroPython Board**.

## Step 2: Give it your Wi-Fi details

The clock gets its time from NTP, so it needs Wi-Fi. Make a `secrets.py` from this template:

```python
# Copy this file to the Pico as secrets.py and fill in your Wi-Fi details.
WIFI_SSID = "your-ssid"
WIFI_PASSWORD = "your-password"
```

Copy it over (replace the port with yours):

```bash
mpremote connect /dev/cu.usbmodem11301 cp secrets.py :secrets.py
```

## Step 3: Load the clock

`clock.py` is saved on the Pico as `main.py`, so it starts every time the Pico powers up:

```bash
cd ~/Grok/pi-projects/inky-pack
mpremote connect /dev/cu.usbmodem11301 cp clock.py :main.py + reset
```

To watch the log while it runs, use `run` instead:

```bash
mpremote connect /dev/cu.usbmodem11301 run clock.py
```

A good start looks like this:

```text
footer: {'left_x': 6, 'right_edge': 290, 'scale': 2}
ntp: UTC (2026, 12, 7, 22, 50, 30)
wifi: up 192.168.1.222
```

Press Ctrl+C to stop watching, then run `mpremote connect /dev/cu.usbmodem11301 reset` so the clock starts again (more on why in Part 3).

## What it does

**Two pages, three buttons**

| Button | Normal mode |
| --- | --- |
| A | Clock page |
| C | Name badge page |
| B | Enter set mode (clock page only) |

In set mode, B moves to the next field (hour, minute, year, month, day, done), A adds 1, and C subtracts 1. The field you're editing is underlined. On **done**, press A or C to save.

**The clock page** shows a big 12-hour time with AM/PM, the date as `MMM DD, YYYY`, and a footer with my name and brand. The 12-hour format has no leading zero on the hour, so 6:12 PM shows as `6:12 PM`, not `06:12 PM`. (The first version in the photo above still had the leading zero.)

**The badge page** shows three centered lines: `Michal Ferber`, `TechGuyWithABeard` and `techguywithabeard.com`. It's drawn once with a clean, slow refresh, and it isn't redrawn every minute.

**Time** comes from NTP over Wi-Fi and is converted to US Eastern with daylight saving time. The clock re-syncs every day at about 03:05. If NTP isn't available, it falls back to the Pico's on-board RTC, which you can set by hand with B.

### Code: badge text and time format

```python
NAME = "Michal Ferber"
BRAND = "TechGuyWithABeard"
SITE = "techguywithabeard.com"  # set to "" to hide the third badge line

TWELVE_HOUR = True

# If the boot-time sync fails, retry after these delays (ms), then every 15 min.
NTP_RETRY_MS = (60000, 120000, 300000, 900000)
```

```python
def format_time(hour, minute, twelve_hour):
    """Return (time_string, ampm_or_None). Hours/minutes only, zero-padded."""
    if not twelve_hour:
        return "{:02d}:{:02d}".format(hour, minute), None
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12
    if display_hour == 0:
        display_hour = 12
    return "{:d}:{:02d}".format(display_hour, minute), suffix
```

### Code: drawing

PicoGraphics does the drawing. `bitmap8` is the font the official Pimoroni examples use. Pens are `0` for black and `15` for white on this 1-bit panel.

```python
display = PicoGraphics(display=DISPLAY_INKY_PACK)
display.set_font("bitmap8")
display.set_pen(15)
display.clear()
display.set_pen(0)
display.text("Hello, Inky", 10, 40, 296, 3)
display.update()
```

The clock redraws once a minute at update speed 2. On the hour, and whenever you switch pages, it does a clean full refresh at speed 0 to clear ghosting. E-paper only uses power while it refreshes, so there's no reason to redraw more often.

## Obstacles & fixes

### 1. The firmware download links returned AccessDenied

- **What we saw:** the first firmware download links, hosted on CloudFront, returned an `AccessDenied` error instead of the UF2.
- **Cause:** those CDN links weren't serving the file.
- **Fix:** download the UF2 from the GitHub release page instead: [pimoroni-pico v1.29.0-2](https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2). The direct links there work.

### 2. The board was a Pico W, not a Pico 2 W

- **What we saw:** the plan assumed a Pico 2 W, but the board on the Inky Pack was a Pico W. A Pico 2 W was in the parts box, but it wasn't the one on the display.
- **Cause:** the Pico W (RP2040) and Pico 2 W (RP2350) look alike, and each needs its own firmware build.
- **Fix:** flash the Pico W build, `picow-v1.29.0-2-pimoroni-micropython.uf2`. Its boot drive is named `RPI-RP2`. The Pico 2 W build is `pico2_w-v1.29.0-2-pimoroni-micropython.uf2`, and its boot drive is `RP2350`. Check the drive name as you flash: it tells you which chip you have.

### 3. The drive disappeared after flashing

- **What we saw:** after copying the UF2, the boot drive vanished from Finder.
- **Cause:** nothing went wrong. Once the copy finishes, the Pico reboots into MicroPython, and MicroPython doesn't show up as a drive.
- **Fix:** none needed. Confirm it's running with `mpremote connect list`, which should list a `MicroPython Board`. If the boot drive comes back when you hold BOOTSEL and plug in, the flash didn't take, so copy the UF2 again.

### 4. Shell commands typed at the `>>>` prompt

- **What we saw:** commands like `mpremote connect list` were typed into the MicroPython REPL, the `>>>` prompt, and failed, because the REPL speaks Python, not shell.
- **Cause:** `mpremote repl` opens a Python prompt on the Pico. It looks a lot like a Terminal prompt, but it isn't one.
- **Fix:** run `mpremote` and other shell commands in Terminal, at the shell prompt. Only paste Python at `>>>`. To leave the REPL, press Ctrl+X (or Ctrl+]).

### 5. The clock was stuck at 12:00 PM

- **What we saw:** the clock showed 12:00 PM and didn't move to the real time. That's the fallback time the code writes when the RTC looks unset and NTP hasn't worked.
- **Cause:** the NTP sync at boot failed, and nothing tried again.
- **Fix:** a set of changes to the Wi-Fi and NTP code:
  - Retry NTP until it works, after 1, 2, 5 and 15 minutes, then every 15 minutes: `NTP_RETRY_MS = (60000, 120000, 300000, 900000)`.
  - Set an NTP timeout: `ntptime.timeout = 5`, with up to 3 attempts per sync.
  - Check the Wi-Fi status while connecting, so a wrong password or missing network fails fast instead of waiting out the timeout.
  - Set the Wi-Fi country with `rp2.country("US")` so the radio uses the right channels.

```python
try:
    import rp2
    rp2.country(WIFI_COUNTRY)
except Exception:
    pass
```

```python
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
```

### 6. 12-hour time with no leading zero

- **What we saw:** the first clock showed a leading zero on the hour (`07:31 AM`). I wanted it to read like a normal 12-hour clock.
- **Cause:** zero-padding the hour is the default for `{:02d}`.
- **Fix:** `TWELVE_HOUR = True`, and format the 12-hour value with `{:d}` so the leading zero is dropped. Minutes stay zero-padded.

## Next: the sensor

The badge tells the time. Next I wanted it to tell me how warm the room is. **Part 2** builds a second Pico, a Pico 2 W on a breadboard with a DHT22 sensor, that reads temperature and humidity and sends them over Wi-Fi.
