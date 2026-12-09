# Pico Inky Pack — getting started

A verified starter kit for the [Pimoroni Pico Inky Pack](https://shop.pimoroni.com/en-us/products/pico-inky-pack): a 2.9-inch 296×128 black-and-white e-paper display that plugs onto a Raspberry Pi Pico, with three buttons (A, B, C) and a reset button (Captain Resetti).

**Firmware this guide assumes:** Pimoroni MicroPython **v1.29.0-2**, published 31 August 2026 (UTC), from [pimoroni/pimoroni-pico](https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2). Built against MicroPython v1.29.0. Always re-check [the latest release](https://github.com/pimoroni/pimoroni-pico/releases/latest) before flashing — filenames follow the pattern `<board>-vX.Y.Z[-N]-pimoroni-micropython.uf2`.

**Researched:** 7 December 2026. Pin numbers, library calls, and UF2 names below were taken from the official sources listed at the end, not guessed.

> Shop note: as of this date the Pimoroni product page says they no longer stock Pico Inky Pack. The hardware, schematic, libraries, and examples are still current. The page officially lists compatibility with Pico / Pico W. Pico 2 and Pico 2 W use the same 40-pin header, and this firmware ships `DISPLAY_INKY_PACK` support in the Pico 2 builds, but Pimoroni has not listed Pico 2 on that product page.

---

## 1. Parts check

You need:

- **Pico Inky Pack** itself (fully assembled; it already has female socket headers).
- **A Raspberry Pi Pico with male header pins soldered on, pins pointing downwards**, so the Pico plugs into the pack's sockets. That means:
  - Pico H or Pico WH (RP2040, headers already soldered), or
  - Pico 2 / Pico 2 W with pre-soldered headers (Pico 2 H / Pico 2 WH if that's the variant you bought), or
  - A headerless Pico / Pico W / Pico 2 / Pico 2 W **plus a 2×20 male header** that you solder yourself, pins down.
- **A USB cable that carries data**, not a charge-only cable. Pico (non-W, non-H) uses micro-USB; Pico W/WH and Pico 2 / 2 W typically use micro-USB as well — match the connector on *your* board.
- A computer (this guide is written for macOS) with a USB port.

The pack is not included with a Pico. You do **not** solder the pack; you only need headers on the Pico. A Pico without headers will not mate with the sockets.

How they fit: Pimoroni "Packs" attach to the **back** of the Pico, like a backpack. The Pico's male pins go down into the pack. The three buttons and the reset button sit on the pack. The display is 296×128 pixels, 2.9", dot pitch 0.227 × 0.226 mm, board about 87 × 38.7 × 9.7 mm.

---

## 2. Pin map (verified)

Sources: official [inky_pack_schematic.pdf](https://cdn.shopify.com/s/files/1/0174/1800/files/inky_pack_schematic.pdf?v=1658312725) (linked as "Schematic" from the product page), plus the PicoGraphics `DISPLAY_INKY_PACK` constructor and the UC8151 driver defaults in pimoroni-pico `main` as of this release.

### Buttons

| Control | Net on schematic | GPIO | Pico physical pin |
| --- | --- | --- | --- |
| Button A | SWA | **GP12** | 16 |
| Button B | SWB | **GP13** | 17 |
| Button C | SWC | **GP14** | 19 |
| Captain Resetti | RESET → **RUN** | — (the Pico RUN pin, not a GPIO) | 30 |

Buttons are **active-low** with an internal pull-up. Official examples use either `from pimoroni import Button` then `Button(12)` / `Button(13)` / `Button(14)`, or `machine.Pin(12, machine.Pin.IN, pull=machine.Pin.PULL_UP)`. Both are current. The `Button` class defaults to `invert=True` (pressed = True when the pin is low). This starter uses `Button(..., repeat_time=0)` so a held button does not auto-repeat and hammer the e-ink panel.

### Display (UC8151, SPI)

PicoGraphics wires `DISPLAY_INKY_PACK` as SPI0 with these pins (you do **not** pass them yourself when using `DISPLAY_INKY_PACK`):

| Function | Net on schematic | GPIO | Pico physical pin | Constant in source |
| --- | --- | --- | --- | --- |
| Chip select | INKY_CS | **GP17** | 22 | `SPI_BG_FRONT_CS` |
| SPI clock | SCLK | **GP18** | 24 | `SPI_DEFAULT_SCK` |
| SPI MOSI | MOSI | **GP19** | 25 | `SPI_DEFAULT_MOSI` |
| Data/command | INKY_D/C | **GP20** | 26 | hard-coded `20` in the UC8151 / PicoGraphics bus |
| Display reset | INKY_RES | **GP21** | 27 | UC8151 constructor default `reset=21` |
| Busy (input) | INKY_BUSY | **GP26** | 31 | UC8151 constructor default `busy=26` |

The Pico header silk in the schematic also labels GP16 (physical pin 21) as MISO. The panel FPC net list does not include a MISO signal, and PicoGraphics sets the Inky Pack SPI `miso` field to `PIN_UNUSED`. Treat GP16 as unused by this display.

Leave those GPIOs alone if you add other hardware. GP4/GP5 (I2C) are free on this pack, which is useful for a sensor later.

---

## 3. Firmware: which .uf2 to download

Use **Pimoroni's batteries-included MicroPython**, not the stock UF2 from micropython.org. Stock MicroPython does not include `picographics` or `pimoroni.Button`.

- Release page (this guide): https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2
- Always-latest: https://github.com/pimoroni/pimoroni-pico/releases/latest
- Installer notes: [setting-up-micropython.md](https://github.com/pimoroni/pimoroni-pico/blob/main/setting-up-micropython.md)

v1.29.0-2 files for a standard Raspberry Pi Pico-family board:

| Your board | Download this file | Boot drive name |
| --- | --- | --- |
| Pico or Pico H (RP2040, no wireless) | `pico-v1.29.0-2-pimoroni-micropython.uf2` | `RPI-RP2` |
| Pico W or Pico WH (RP2040, wireless) | `picow-v1.29.0-2-pimoroni-micropython.uf2` | `RPI-RP2` |
| Pico 2 or Pico 2 H (RP2350, no wireless) | `pico2-v1.29.0-2-pimoroni-micropython.uf2` | `RP2350` |
| Pico 2 W or Pico 2 WH (RP2350, wireless) | `pico2_w-v1.29.0-2-pimoroni-micropython.uf2` | `RP2350` |

Direct links for v1.29.0-2:

- https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/pico-v1.29.0-2-pimoroni-micropython.uf2
- https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/picow-v1.29.0-2-pimoroni-micropython.uf2
- https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/pico2-v1.29.0-2-pimoroni-micropython.uf2
- https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/pico2_w-v1.29.0-2-pimoroni-micropython.uf2

Do **not** use `pico_usb-…` or `pico_ppp-…` unless you specifically need those builds — Pimoroni warns that switching to or from them **erases files** on the Pico.

The older [pimoroni-pico-rp2350](https://github.com/pimoroni/pimoroni-pico-rp2350) repo is **deprecated and archived**. Pico 2 / Pico 2 W firmware now ships from pimoroni-pico itself (this started with v1.29.0-1). Use the files above.

Filename pattern for future releases: `<board>-vX.Y.Z[-N]-pimoroni-micropython.uf2`, where `<board>` is `pico`, `picow`, `pico2`, or `pico2_w`.

---

## 4. Flashing on macOS (BOOTSEL)

Pimoroni and Raspberry Pi document the same idea: put the board into the UF2 bootloader, then copy the `.uf2` onto the mounted volume.

### Enter bootloader mode

The Inky Pack's **reset button** is wired to the Pico **RUN** pin, so you can flash without unplugging:

1. Plug the Pico (already on the pack) into the Mac with a data-capable USB cable.
2. **Hold BOOTSEL** on the Pico, **tap RESET** on the pack, then release BOOTSEL.

If that does not mount a drive, use the no-reset-button method from Pimoroni and [Raspberry Pi's MicroPython docs](https://www.raspberrypi.com/documentation/microcontrollers/micropython.html#drag-and-drop-micropython):

1. Unplug the USB cable.
2. Hold **BOOTSEL**.
3. Plug the cable back in, still holding BOOTSEL.
4. Release BOOTSEL when the volume appears.

The volume is named **`RPI-RP2`** on RP2040 (Pico / Pico W) or **`RP2350`** on Pico 2 / Pico 2 W. In Finder it shows up under `/Volumes/RPI-RP2` or `/Volumes/RP2350`.

### Copy the firmware

Drag the matching `.uf2` onto that volume and wait a few seconds. The board restarts by itself and the volume **disappears**. That is normal. Finder may complain that the disk was not ejected properly; that is also normal.

If drag-and-drop fails (this has happened on some macOS versions), copy from Terminal instead:

```bash
# RP2040 Pico / Pico W
cp ~/Downloads/pico-v1.29.0-2-pimoroni-micropython.uf2 /Volumes/RPI-RP2/

# Pico 2 / Pico 2 W — use the matching file and volume
cp ~/Downloads/pico2-v1.29.0-2-pimoroni-micropython.uf2 /Volumes/RP2350/
```

Adjust the filenames for `picow` / `pico2_w` if that is your board.

Once MicroPython is running, the Pico no longer appears as a drive. You talk to it over the USB serial REPL with Thonny or `mpremote`.

---

## 5. Talk to the board: Thonny and mpremote

### Thonny

1. Install [Thonny](https://thonny.org/) (Pimoroni's documented interpreter).
2. Plug the Pico in **without** holding BOOTSEL (normal MicroPython mode).
3. In Thonny: **Tools → Options → Interpreter**.
4. Choose **MicroPython (Raspberry Pi Pico)**. Leave the port on automatic, or pick the `cu.usbmodem*` device if you have more than one.
5. Click the Stop/Restart backend button if the REPL does not appear. You should get a `>>>` prompt.

To put a program on the Pico so it **runs at boot**, use **File → Save as…**, choose **Raspberry Pi Pico** as the destination, and name the file exactly `main.py`.

MicroPython's boot order (from the official [reset and boot docs](https://docs.micropython.org/en/latest/reference/reset_boot.html)) is `_boot.py` (firmware) → `boot.py` (if present) → **`main.py`** (if present) → REPL. `main.py` may contain an infinite loop. Ctrl-C in the REPL, or Thonny's Stop button, interrupts it.

### mpremote (command line)

Official install (from [mpremote docs](https://docs.micropython.org/en/latest/reference/mpremote.html)):

```bash
# recommended
pipx install mpremote

# or
python3 -m pip install --user mpremote
```

On a Mac you may need `brew install pipx` first if you do not already have pipx. Then:

```bash
# see the Pico. The second column is the USB serial; use it as <PICO_SERIAL>.
mpremote connect list

# copy the clock to the Pico as main.py so it runs at boot
mpremote connect id:<PICO_SERIAL> cp clock.py :main.py

# hard-reset so main.py actually starts
mpremote connect id:<PICO_SERIAL> reset
```

`mpremote cp clock.py :main.py` copies the local file to `main.py` on the device (`:` means the remote filesystem). Use `mpremote reset` (hardware reset) after copying. A soft reset started from raw REPL — which is how mpremote often talks to the board — **skips `main.py`**. Tapping Captain Resetti, unplugging and replugging, or `mpremote reset` all do a hard reset and will run `main.py`.

Useful extras:

```bash
mpremote connect id:<PICO_SERIAL> repl     # interactive REPL
mpremote connect id:<PICO_SERIAL> run clock.py  # run once, without saving it
mpremote connect id:<PICO_SERIAL> ls       # list files on the Pico
mpremote connect id:<PICO_SERIAL> rm :main.py   # delete main.py if a script is stuck looping
```

If a bad `main.py` keeps the board too busy, tap RESET, quickly connect, and remove the file, or re-flash the UF2 (that preserves the filesystem unless you switch to a `pico_usb` / `pico_ppp` build). Ctrl-C in the REPL is usually enough.

---

## 6. E-ink notes (`update_speed` and refreshes)

This panel only uses power while it is refreshing. The image stays when the Pico is off. That is the point of e-paper — and also why you should **not** refresh it like an LCD.

### `set_update_speed(0–3)`

Official Inky Pack examples call `display.set_update_speed(n)` with `n` from **0 (slowest / cleanest) to 3 (fastest)**. The method is part of PicoGraphics (`picographics.c` / the UC8151 driver). The UC8151 driver maps those values to LUTs and reports these approximate refresh times via `update_time()`:

| Speed | Driver LUT | Approx. refresh (from `UC8151::update_time()`) | When to use it |
| --- | --- | --- | --- |
| 0 | OTP / default (cleanest) | 4500 ms | "Set and leave" screens, name badges, least ghosting |
| 1 | medium | 2000 ms | A balance of quality and speed |
| 2 | fast | 800 ms | Official `button_test.py` default |
| 3 | turbo | 250 ms | Official `clock.py` (a ticking clock). More ghosting |

Times are what the driver returns, not measurements from this kit. Faster LUTs trade image quality for speed; you will often see more ghosting at 2 and 3. Occasional speed-0 full refreshes clear that up.

This starter uses speed **2**, matching `button_test.py`, and **only calls `display.update()` when the page actually changes**.

### Full vs partial updates

- `display.update()` — full refresh. This is what the official Inky Pack examples use.
- `display.partial_update(x, y, w, h)` — **is implemented** on this panel (PicoGraphics binds it to the UC8151 driver). The driver treats the region in pixels and divides `y` and `h` by 8 (it describes those as 8-pixel "banks"), so **`y` and `h` should be multiples of 8**. The PicoGraphics README does not document this call as thoroughly as `update()`, and the official Inky Pack examples do not use it. Prefer full updates until you have a reason not to; use partial updates sparingly and expect some ghosting.

Avoid tight loops that full-refresh several times a second. A clock at speed 3 once per second is the aggressive end of what Pimoroni demonstrates. A badge or dashboard should update on a button press, a schedule, or a data change — not continuously.

### Pens (black / white)

Inky Pack is 1-bit (`PEN_1BIT`, the default for `DISPLAY_INKY_PACK`). Do not create a pen with `create_pen()`. Call `set_pen()` with a shade:

- `0` = black
- `15` = white
- `1`–`14` = dithered grey (fine for fills; muddy for small text)

`set_font("bitmap8")` is what the official examples use. In v1.29.0, Hershey vector fonts were removed from the MicroPython firmware; `set_font("sans")` now raises `ValueError`. Use bitmap fonts, or PicoVector if you want outlines.

---

## 7. What's in this folder

| File | What it is |
| --- | --- |
| `clock.py` | Clock + name-badge app (see [§8](#8-clock)). Copy to the Pico as `main.py` to run at boot. |
| `sensor.py` | Wireless DHT22 temperature/humidity node for a second Pico (see [§9](#9-wireless-sensor)). Copy to that Pico as `main.py`. |
| `tests/test_clock_logic.py` | CPython unit tests for the clock's pure logic (formatting, staleness, footer width math using the real font8 widths). Run `python3 tests/test_clock_logic.py` on the Mac. |
| `cli/pi-sensor` | Mac/Linux command-line tool that reads the sensor Pico over HTTP (see [§10](#10-read-the-sensor-from-your-computer)). |
| `tests/test_sensor_http.py` | CPython unit tests for the HTTP request parsing and responses in `sensor.py`. Run `python3 tests/test_sensor_http.py`. |
| `tests/fake_sensor_server.py` | Runs `sensor.py`'s HTTP handler on your computer, to try the CLI without the Pico: `python3 tests/fake_sensor_server.py 8080`, then `./cli/pi-sensor 127.0.0.1 --port 8080`. |
| `secrets_example.py` | Template for Wi-Fi, badge text, and the sensor's destination address. Copy to `secrets.py` (gitignored), fill it in, and copy that to the Pico. |
| `cli/pi-sensor.host.example` | Optional default host for the `pi-sensor` command. Copy to `cli/pi-sensor.host` (gitignored). |
| `diagrams/` | Pinout and breadboard drawings, and the scripts that generate them. |

After a successful flash, this should work in the REPL:

```python
from picographics import PicoGraphics, DISPLAY_INKY_PACK
display = PicoGraphics(display=DISPLAY_INKY_PACK)
display.set_pen(15)
display.clear()
display.set_pen(0)
display.set_font("bitmap8")
display.text("Hello, Inky", 10, 40, 296, 3)
display.update()
```

Official Pimoroni examples, including `button_test.py` and `clock.py`, live at [micropython/examples/pico_inky](https://github.com/pimoroni/pimoroni-pico/tree/main/micropython/examples/pico_inky). Wireless examples need a Pico W / Pico 2 W, plus `WIFI_CONFIG.py` and `network_manager.py` from the repo's `common` examples folder.

---

## 8. Clock

A tidy clock and name-badge app in `clock.py`, based on Pimoroni's official Inky Pack clock example, with slower e-ink updates, a badge page, and NTP on a wireless Pico.

You can flash the firmware and copy the code **from your MacBook**. You do not need a Raspberry Pi. Use Thonny or `mpremote` over a data-capable USB cable, as in sections 3–5.

**Board and firmware:** this project is now aimed at a **Pico 2 W** with pre-soldered headers. Flash `pico2_w-v1.29.0-2-pimoroni-micropython.uf2` from the [v1.29.0-2 release](https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2). Hold BOOTSEL, plug in, and drag the UF2 onto the `RP2350` drive. Use Pimoroni's build, not stock MicroPython — only Pimoroni's includes the Inky Pack driver.

### Install

1. Flash the UF2 above (once).
2. Copy `clock.py` to the Pico **as `main.py`** so it starts on power-up:
   - Thonny: open `clock.py`, then File → Save as → Raspberry Pi Pico → `main.py`, or
   - `mpremote cp clock.py :main.py` then `mpremote reset`.
3. For automatic time (recommended on a Pico W or Pico 2 W): copy `secrets_example.py` to `secrets.py` on your computer, fill it in, and copy that file to the Pico. Do this on your computer so the real values stay out of git:
   - Set `WIFI_SSID` and `WIFI_PASSWORD`.
   - Set `NAME`, `BRAND`, and `SITE` for the badge. `SITE = ""` hides the third line. If you leave them out, the badge shows `Your Name` / `Your Brand`.
   - `mpremote connect id:<PICO_SERIAL> cp secrets.py :secrets.py`
   - Without `secrets.py`, the clock uses the on-board RTC. There is no battery backup, so the time resets when power is removed unless you add NTP later.

`TWELVE_HOUR` at the top of `clock.py` switches between 12-hour and 24-hour time. Badge text does not need an edit to `clock.py`.

### Buttons

**Normal mode**

| Button | Action |
| --- | --- |
| A | Clock page |
| C | Name-badge page |
| B | Enter clock-set mode (clock page only; ignored on the badge) |

**Set mode** (clock page)

| Button | Action |
| --- | --- |
| B | Next field: hour, minute, year, month, day, done |
| A | +1 |
| C | −1 |

The field being edited is underlined. On **done**, press A or C to save (seconds are set to 0). The date format is `MMM DD, YYYY`, for example `Dec 07, 2026`.

The badge (`NAME`, `BRAND`, and optionally `SITE`) is drawn once with a clean full refresh when you switch to it, and is not redrawn every minute.

### Time and Wi-Fi

On a Pico 2 W (or Pico W) with `secrets.py`, the clock connects to Wi-Fi at boot, sets the RTC from NTP, converts UTC to **US Eastern** with the current US DST rules (second Sunday in March, 02:00, through first Sunday in November, 02:00), and **stays connected** (it reconnects on its own if the link drops, and listens for the wireless sensor, see [§9](#9-wireless-sensor)). It repeats the NTP sync each day at about 03:05 local time. If Wi-Fi or NTP fails, it keeps the existing RTC time and does not show an error.

If the RTC looks unset at boot (year before 2022, which is typical after a power loss with no NTP), the clock writes a default of 12:00 on 7 December 2026 and shows **B: set clock** until NTP succeeds or you save a time with button B.

The display redraws when the minute changes (update speed 2), does a clean full refresh (speed 0) on the hour and when switching pages, and uses speed 3 while you are setting the clock. A change in the sensor text alone also redraws, but never more than once a minute.

### Footer layout

The name and brand (`NAME` / `BRAND` from `secrets.py`) sit at the far left (x=6) at y=94 and y=112, scale 2. Temperature (for example `70.5°F`) is right-aligned to x=290 on the first row and humidity (`38%`) on the second row. A long brand of about 170 px and a right-hand reading of about 60 px still fit at scale 2. In set mode, and while the clock still shows **B: set clock**, the footer hint replaces both columns. With no sensor packet for 5 minutes, the right side shows `--°F` and `--%`.

---

## 9. Wireless sensor

A second Pico sits on a breadboard with a DHT22, reads temperature and humidity every 30 s, and sends it over Wi-Fi (UDP, port 5005). The clock Pico listens and shows it at the right of the footer in °F. There are no wires between the boards.

By default the sensor broadcasts to `255.255.255.255`, so you do not set an address. If your access point drops broadcasts or isolates Wi-Fi clients, set `SEND_TO` in `secrets.py` to the badge's IP (the `wifi: connected` line on the badge) and copy `secrets.py` to the sensor Pico again. `192.168.1.50` in the comments of `secrets_example.py` is an **example** address.

```
[Pico 2 W + DHT22] --UDP {"id":"office","t_f":70.5,"t_c":21.4,"h":38.2,"seq":12}--> [Pico W + Inky Pack]
```

Both boards must be on the same Wi-Fi network (2.4 GHz). Assumes Pimoroni MicroPython v1.29.0-2 on both.

### Parts (from what you have)

| Part | Role |
| --- | --- |
| Pico 2 W with headers (spare) | Sensor node, runs `sensor.py` |
| HiLetgo DHT22 / AM2302 module (from the 2-pack) | Sensor, 3-pin breakout (these usually have the data pull-up resistor built in) |
| MB-102 breadboard + male-to-male jumper wires (3) | Wiring |
| Pico W + Pico Inky Pack | Display node, runs `clock.py` |
| Spare Pico W (bare headers) | Not needed. Keep as a second sensor node later. |
| USB data cable + power for each Pico | Mac for setup, then any 5 V USB charger |

### Wiring (Pico 2 W on the breadboard)

Place the Pico across the breadboard's centre gap with the USB connector at one end, so every pin has its own row. Use the standard Pico pinout (pin 1 is top left with USB at the top).

| DHT22 module pin | Pico pin name | Physical pin |
| --- | --- | --- |
| `+` (VCC) | 3V3(OUT) | **36** |
| `out` (DATA) | GP15 | **20** |
| `-` (GND) | GND | **38** |

**Check your module's silkscreen.** HiLetgo boards label the pins `+`, `out`, `-`, but the order along the edge can differ between boards. Wire by the printed labels, not by position. Use 3.3 V, not 5 V, so the data line is safe for the Pico's GPIO. Do not wire this while the Pico is powered.

### Flash the Pico 2 W

1. Download `pico2_w-v1.29.0-2-pimoroni-micropython.uf2` from the [v1.29.0-2 release](https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2).
2. Hold **BOOTSEL**, plug the Pico 2 W into the Mac, release. A drive named `RP2350` appears.
3. Drag the UF2 onto it. The drive disappears when it reboots.

### Find the port and test the DHT22

```bash
mpremote connect list
```

You will now see two MicroPython boards. Tell them apart by the USB serial in the second column (`mpremote connect id:<PICO_SERIAL>`), not by the `/dev/cu.usbmodem…` name, which follows the USB socket. Ignore other USB devices in the list.

```bash
mpremote connect id:<SENSOR_SERIAL> repl
```

At the `>>>` prompt (press Enter first) paste:

```python
import dht
from machine import Pin
d = dht.DHT22(Pin(15))
d.measure()
print(d.temperature(), d.humidity())
```

You should see something like `21.4 38.2` (Celsius, percent). If `import dht` fails with `ImportError`, the firmware is not Pimoroni's v1.29.0-2 build. `dht` is a built-in module of the RP2 port, and its `DHT22` class is in the picow and pico2_w UF2s. If `d.measure()` raises `OSError: [Errno 110] ETIMEDOUT`, re-check the three wires and the pin labels. Press Ctrl+X to leave the REPL.

### Load the sensor program

From this folder (`inky-pack`), with `secrets.py` already filled in (see [§8](#8-clock)). On the sensor Pico, `SEND_TO` in that file is the badge address when you cannot use broadcast:

```bash
mpremote connect id:<SENSOR_SERIAL> cp secrets.py :secrets.py + cp sensor.py :main.py + reset
```

To watch it live first (Ctrl+C to stop), run instead of the last step: `mpremote connect id:<SENSOR_SERIAL> run sensor.py`. You should see `wifi: connected …`, then every 30 s `dht: raw … avg …` and `udp: sent b'{"id":"office",…}'`. The onboard LED blinks once per packet. Edit `SENSOR_ID` at the top of `sensor.py` (for example `"garage"`) for each extra sensor Pico.

### Reload the clock on the display Pico

From this folder:

```bash
mpremote connect id:<DISPLAY_SERIAL> cp clock.py :main.py + reset
```

Or watch the logs: `mpremote connect id:<DISPLAY_SERIAL> run clock.py`. Expect `footer: {...}`, `wifi: connected …`, `ntp: UTC …`, `udp: listening on port 5005`, and within 30 s `sensor: ('office', 70.5, 38.2, 12) from <sensor-ip>`. The right side of the footer updates at the next minute redraw. Press Ctrl+C then run `mpremote connect id:<DISPLAY_SERIAL> reset` to leave it running normally.

### Troubleshooting

- **Footer shows `--°F` / `--%`:** no packet in the last 5 minutes. Check the sensor Pico's LED is blinking. If it blinks but the clock logs nothing, your router or access point may filter broadcasts or isolate Wi-Fi clients (common on IoT SSIDs). Set `SEND_TO` in `secrets.py` to the display Pico's IP (shown on its `wifi: connected` line), copy `secrets.py` to the sensor again, and reset it.
- **Readings seem a little high or jumpy:** the sensor reports a 2-minute moving average. Keep the DHT22 away from the Pico, which warms up.
- **Ghosting or flashing:** sensor-only changes redraw at most once per minute, and the hourly clean refresh still runs.
- **Settings:** `SENSOR_PORT`, `SENSOR_ID_FILTER`, `SENSOR_STALE_MS`, `TEMP_DECIMALS` (0 for whole degrees) in `clock.py`; `SENSOR_ID`, `PORT`, `SAMPLE_INTERVAL_S` in `sensor.py`. `SEND_TO` belongs in `secrets.py`, not in `sensor.py`.

---

## 10. Read the sensor from your computer

The sensor Pico 2 W also runs a **tiny HTTP server on port 80**. Your computer *pulls* the latest reading from it, so it still works when the computer is on a different subnet from the Picos and UDP broadcasts cannot cross between them. The UDP sends to the display Pico are unchanged.

```
[computer] --HTTP GET--> [Pico 2 W + DHT22, pi-sensor.mykk.foo:80] --UDP--> [Pico W + Inky Pack]
```

`pi-sensor.mykk.foo` is the default hostname for the `pi-sensor` command. It is a LAN-only name. Point it at your sensor in your router's local DNS, or override the host (below). `192.168.1.51` elsewhere in this guide is an **example** sensor address, not one to copy.

### Endpoints

| URL | Returns |
| --- | --- |
| `http://pi-sensor.mykk.foo/` | JSON (same as `/sensor`) |
| `http://pi-sensor.mykk.foo/sensor` | JSON: `{"id":"office","t_f":73.0,"t_c":22.8,"h":54.6,"seq":12,"age_s":13,"uptime_s":3600}` |
| `http://pi-sensor.mykk.foo/text` | Plain text: `73.0°F 55% (13s ago)` |

The same paths work with the sensor's IP, for example `curl http://192.168.1.51/text`. That address is an **example**. Use the address printed by the sensor as `wifi: connected`.

- `age_s`: seconds since the last good DHT22 reading. If it keeps growing past ~30–60 s, the DHT22 isn't answering (usually a loose contact).
- `uptime_s`: seconds since the sensor program started.
- `seq`: the sequence number of the last packet sent to the display over UDP.
- Before the first good reading, `t_f`, `t_c`, `h` and `age_s` are `null`, and `/text` says `no reading yet`.
- Other paths return `404`; methods other than GET/HEAD return `405`.

### Load it onto the sensor Pico

Plug the sensor Pico in and find its serial with `mpremote connect list`:

```bash
# from this folder (inky-pack)
mpremote connect id:<SENSOR_SERIAL> cp sensor.py :main.py + reset
```

To watch it boot (Ctrl+C to stop), use `... + run sensor.py` instead of `+ reset`. Look for a `wifi: connected <ip>` line and `http: listening on http://<ip>:80/sensor`. The address is whatever your router assigned. **192.168.1.51** is only an example of what that line can look like.

### Test with curl

```bash
curl http://pi-sensor.mykk.foo/sensor
curl http://pi-sensor.mykk.foo/text
```

### The `pi-sensor` command

`cli/pi-sensor` is a small Python 3 script (standard library only) that prints a friendly line:

From this folder:

```bash
chmod +x cli/pi-sensor

./cli/pi-sensor                 # default host pi-sensor.mykk.foo
./cli/pi-sensor --json          # {"id": "office", "t_f": 73.0, ...}
./cli/pi-sensor --text          # 73.0°F 55% (13s ago)   (the Pico's /text line)
./cli/pi-sensor --watch 10      # refresh every 10 s, Ctrl+C to stop
./cli/pi-sensor 192.168.1.51 --timeout 3   # example IP; use your sensor's address
```

The default host is `pi-sensor.mykk.foo`. To point the command at a different sensor without editing the script, either pass the host, set `PI_SENSOR_HOST`, or copy `cli/pi-sensor.host.example` to `cli/pi-sensor.host` (gitignored) and put the hostname or IP on the first line. A second line, or `PI_SENSOR_IP`, is an address the command can suggest when the name does not resolve. Without that, the error tells you to pass the sensor's IP and does not assume one.

```
pi-sensor: can't look up the name 'pi-sensor.mykk.foo' (...). LAN DNS may be down or this computer may not use it. Try the sensor's IP address instead.
```

To use it from any folder, add a symlink to `cli/pi-sensor` on your `PATH` (for example `~/.local/bin/pi-sensor`).

### How it works (and what it won't break)

- The listener and each client socket are **non-blocking**. The main loop calls `http_poll()` once per 0.5 s pass, serves at most one request per pass, and never waits on a client. A client that connects but sends nothing is dropped after 3 s (`HTTP_CLIENT_TIMEOUT_MS`).
- Reading the DHT22 blocks for a few hundred ms, and retries add 2.5 s each, same as before. A request that arrives then waits in the TCP queue and is answered on the next loop pass.
- When Wi-Fi drops, the HTTP sockets are closed and recreated after reconnecting. If opening port 80 fails, it retries every 30 s (`HTTP_RETRY_MS`).
- Settings at the top of `sensor.py`: `HTTP_ENABLED` (set `False` to turn it off), `HTTP_PORT` (use e.g. `8080` if port 80 is a problem, then use `curl http://pi-sensor.mykk.foo:8080/sensor` and `pi-sensor --port 8080`).
- It's a plain, read-only HTTP server with no authentication, meant for a trusted home network.
- The display keeps working either way: the watchdog and UDP logic are untouched.

---

## Sources

- Product page: https://shop.pimoroni.com/en-us/products/pico-inky-pack
- Official schematic: https://cdn.shopify.com/s/files/1/0174/1800/files/inky_pack_schematic.pdf?v=1658312725
- Firmware / setup: https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2 and [setting-up-micropython.md](https://github.com/pimoroni/pimoroni-pico/blob/main/setting-up-micropython.md)
- PicoGraphics (includes `DISPLAY_INKY_PACK`, 296×128, `PEN_1BIT`): https://github.com/pimoroni/pimoroni-pico/blob/main/micropython/modules/picographics/README.md
- Pin defaults in source: `common/pimoroni_common.hpp`, `drivers/uc8151/uc8151.hpp`, `micropython/modules/picographics/picographics.cpp`
- Official examples: https://github.com/pimoroni/pimoroni-pico/tree/main/micropython/examples/pico_inky
- `pimoroni.Button`: https://github.com/pimoroni/pimoroni-pico/blob/main/micropython/modules_py/pimoroni.py
- Raspberry Pi flashing: https://www.raspberrypi.com/documentation/microcontrollers/micropython.html#drag-and-drop-micropython
- MicroPython RP2 quick reference (DHT driver, Wi-Fi): https://docs.micropython.org/en/latest/rp2/quickref.html
- Font data (degree glyph): `libraries/bitmap_fonts/font8_data.cpp` and `common/unicode_sorta.hpp` in pimoroni-pico v1.29.0-2
- mpremote and boot files: https://docs.micropython.org/en/latest/reference/mpremote.html and https://docs.micropython.org/en/latest/reference/reset_boot.html

## Example addresses

These names are the ones this project uses as defaults. They only resolve if your LAN DNS has them. The IPs are **examples** of a DHCP reservation, not addresses to copy. Reserve whatever your router assigns, and put the badge's real address in `secrets.py` as `SEND_TO` when broadcast does not work.

| Pico | Role | Example IP | LAN name |
|---|---|---|---|
| Pico W + Inky Pack | Display (`clock.py` as `main.py`) | 192.168.1.50 | pi-badge.mykk.foo |
| Pico 2 W + DHT22 | Sensor (`sensor.py` as `main.py`) | 192.168.1.51 | pi-sensor.mykk.foo |

`mykk.foo` names are LAN-only DNS. Using a domain you control avoids collisions with `.local` (reserved for mDNS) and made-up endings.

The sensor sends UDP to `secrets.SEND_TO` on port 5005. If that setting is missing, it broadcasts to `255.255.255.255`. When you set a unicast address, update `secrets.py` and copy it to the sensor Pico again if the badge's IP changes.

The sensor also serves its latest reading over HTTP on port 80 (see [§10](#10-read-the-sensor-from-your-computer)): `curl http://pi-sensor.mykk.foo/sensor`.
