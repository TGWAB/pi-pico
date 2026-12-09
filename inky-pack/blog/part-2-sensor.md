---
title: "E-Ink Pico Badge, Part 2: Building the Wireless Sensor"
description: "A Pico 2 W on a breadboard with a DHT22 reads temperature and humidity every 30 seconds and sends it as JSON over UDP. Part 2 of 5: the wiring, the code, and the breadboard mistakes that cost me an afternoon."
tags: [raspberry-pi, pico, dht22, micropython, breadboard, maker, how-to]
thumbnail-img: /assets/img/inky-badge-part-2-sensor.webp
---

> **DRAFT.** For review only. Not for publishing yet.

![Pico 2 W on a breadboard with red, black and yellow jumper wires running to a DHT22 module](images/inky-badge-part-2-sensor.webp)

# E-Ink Pico Badge, Part 2: Building the Wireless Sensor

In **Part 1** I built an e-ink clock and name badge on a Pico W with a Pimoroni Pico Inky Pack. Part 2 builds the thing that feeds it: a second Pico, a **Pico 2 W**, on a breadboard with a **DHT22** temperature and humidity sensor. Every 30 seconds it takes a reading and sends it over Wi-Fi as a small JSON packet.

There are no wires between the two Picos. They only share my IoT Wi-Fi.

## Parts

| Part | Notes |
| --- | --- |
| [Raspberry Pi Pico 2 W](https://www.raspberrypi.com/products/raspberry-pi-pico-2/) (with headers) | RP2350 with 2.4 GHz Wi-Fi. This is the sensor node. |
| [HiLetgo DHT22 / AM2302 module](https://www.amazon.com/HiLetgo-Temperature-Humidity-Electronic-Practice/dp/B0795F19W6) (2-pack) | 3-pin breakout labeled `+`, `out`, `−`. It has the data pull-up resistor (5.1 kΩ) built in, so you don't add one. |
| [Full-size breadboard, 830 tie points](https://www.adafruit.com/product/239) | Mine is an MB-102, the same size. |
| 3 male-to-male jumper wires | Red, yellow, black. |
| USB data cable, then any 5 V USB charger | Mac for setup, wall charger after that. |

Software: **Pimoroni MicroPython v1.29.0-2**, the same release as Part 1, using the Pico 2 W build.

## Wiring

The DHT22 module has three pins, and each one goes to a specific Pico pin:

| DHT22 module pin | Pico pin | Physical pin number |
| --- | --- | --- |
| `+` (power) | 3V3(OUT) | **36** |
| `out` (data) | GP15 | **20** |
| `−` (ground) | GND | **38** |

![Pico 2 W pinout with the three sensor pins highlighted: pin 20 GP15, pin 36 3V3(OUT), pin 38 GND](images/pico2w-pinout.webp)

![Breadboard wiring diagram: Pico 2 W across the centre gap, DHT22 module at the right, red, yellow and black jumpers](images/sensor-breadboard-wiring.webp)

![The real build on the breadboard: Pico 2 W at the left, DHT22 at the right, red, black and yellow jumpers between them](images/sensor-breadboard.webp)

Step by step, with the power off:

1. Put the Pico across the breadboard's centre gap with the USB connector at the left. The side with GP0–GP15 is at the top, and the side with pins 40–21 is at the bottom. Each Pico pin gets its own numbered column.
2. Put the DHT22 module at the other end of the breadboard. Its pins go into columns 30 (`+`), 31 (`out`) and 32 (`−`).
3. **Red:** DHT22 `+` to Pico **3V3(OUT)**, pin 36.
4. **Yellow:** DHT22 `out` to Pico **GP15**, pin 20.
5. **Black:** DHT22 `−` to Pico **GND**, pin 38.

Two things to check before you power it:

- **Read the labels on your module.** HiLetgo boards print `+`, `out`, `−`, but the order along the edge can vary. Wire by the printed labels, not by position.
- **Use 3.3 V, not 5 V.** That keeps the data line safe for the Pico's GPIO.

A breadboard tip: the five holes in one column on the same side of the centre gap are connected. The centre gap separates the two halves.

## Step 1: Flash the Pico 2 W

Don't connect the display Pico for this step.

1. Download [`pico2_w-v1.29.0-2-pimoroni-micropython.uf2`](https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/pico2_w-v1.29.0-2-pimoroni-micropython.uf2).
2. Hold **BOOTSEL**, plug the Pico 2 W into the Mac, and let go. A drive named **RP2350** appears in Finder.
3. Drag the UF2 onto it. The drive disappears by itself after a few seconds.

## Step 2: Test the DHT22

Find the Pico's port:

```bash
mpremote connect list
```

Run a single reading in Fahrenheit:

```bash
mpremote connect /dev/cu.usbmodem11401 exec "import dht, time; from machine import Pin; s=dht.DHT22(Pin(15)); time.sleep(2); s.measure(); print(s.temperature()*9/5+32, 'F', s.humidity(), '%')"
```

My first good reading:

```text
75.56 F 56.9 %
```

If you get `OSError: [Errno 110] ETIMEDOUT` instead, the sensor didn't answer. See Obstacles below.

## Step 3: Load the sensor program

`sensor.py` needs the same `secrets.py` Wi-Fi file from Part 1. Copy both, save the program as `main.py`, and restart:

```bash
cd ~/Grok/pi-projects/inky-pack
mpremote connect /dev/cu.usbmodem11401 cp secrets.py :secrets.py + cp sensor.py :main.py + reset
```

To watch it live first, run:

```bash
mpremote connect /dev/cu.usbmodem11401 run sensor.py
```

```text
wifi: connecting to <my IoT Wi-Fi>
wifi: connected 192.168.1.234
dht: raw 24.2C 52.3%  avg 24.2C 75.6F 52.3%
udp: sent b'{"id":"office","t_f":75.6,"t_c":24.2,"h":52.3,"seq":1}'
dht: raw 24.1C 52.2%  avg 24.2C 75.5F 52.3%
udp: sent b'{"id":"office","t_f":75.5,"t_c":24.2,"h":52.3,"seq":2}'
```

Once it works, unplug it from the Mac and power it from a USB charger. It starts sending again on its own.

## What the code does

The settings at the top of `sensor.py`:

```python
SENSOR_ID = "office"        # letters/digits only; one per sensor Pico
DHT_PIN = 15                # GP15 = physical pin 20
SAMPLE_INTERVAL_S = 30      # DHT22 needs >= 2 s between reads
READ_RETRIES = 3            # attempts per sample if a read fails
READ_RETRY_DELAY_S = 2.5    # > 2 s, the DHT22 minimum
AVG_SAMPLES = 4             # moving average window (4 x 30 s = 2 min)

SEND_TO = "192.168.1.222"   # the display Pico (Part 3 explains why)
PORT = 5005                 # must match SENSOR_PORT in clock.py
```

Every 30 seconds it reads the DHT22, retries up to 3 times if a read fails, and keeps a moving average of the last 4 readings (2 minutes). Then it builds a compact JSON packet:

```python
def make_packet(sensor_id, t_c, h, seq):
    """Compact JSON bytes: id, t_f, t_c, h (1 decimal) and a sequence number."""
    return (
        '{{"id":"{}","t_f":{:.1f},"t_c":{:.1f},"h":{:.1f},"seq":{}}}'.format(
            sensor_id, c_to_f(t_c), t_c, h, seq
        )
    ).encode()
```

The packet goes out over UDP on port 5005:

```python
sock.sendto(payload, (SEND_TO, PORT))
```

The on-board LED gives one short blink for every packet sent. That's the only status light you get once it's on a wall charger.

If nothing has been sent for 10 minutes, the Pico reboots itself to recover.

## Obstacles & fixes

### 1. The Pico went on the breadboard upside down

- **What we saw:** in the photos, the "Raspberry Pi Pico 2 W" text on the board was upside down, so the pin numbers ran in the opposite direction from the wiring diagram.
- **Cause:** the Pico fits on a breadboard either way around. Rotate it 180°, and physical pin 1 (GP0) ends up where pin 40 (VBUS) should be.
- **Fix:** orient the Pico so the USB connector is at the left and the GP0–GP15 pins are on the top side, matching the diagram. The tiny pin numbers printed next to the breadboard holes ("1", "2" …) tell you which column is which.

### 2. Rows and columns got mixed up

- **What we saw:** I described wire positions one way, and the photos showed the breadboard turned the other way, so "rows" and "columns" meant different things depending on who was looking.
- **Cause:** a breadboard labels its short strips with letters (a–j) and its long direction with numbers (1–63). Which one is a "row" depends on how the board is turned.
- **Fix:** we settled on breadboard coordinates: **letters a–j** for the strips across the width, **numbers 1–63** printed along the length. So `A20` means strip a, column 20. Write down each wire's two ends in that format. Mine ended up as:

```text
black is A3 to D32
yellow is A20 to D31
red is J20 to D30
```

### 3. The row letters on my breadboard were mirrored

- **What we saw:** the diagram put row **a** at the top, but on my breadboard row **a** was the side nearest me.
- **Cause:** breadboards aren't all printed the same way, and the board was turned around from the diagram. My diagram assumed one orientation, and the real board had the other.
- **Fix:** ignore top and bottom, and match the printed letters. On my board, strips a–e are on the GP0 side of the Pico (pins 1–20) and strips f–j are on the other side (pins 40–21).

### 4. Wires in the wrong holes: GP2 and GP16 instead of 3V3 and GP15

- **What we saw:** the first wiring attempts put the red wire on GP2 or GP3, and later on GP16 (pin 21), and the yellow wire on GP16 as well at one point. The sensor got no power, or its data line went to the wrong GPIO.
- **Cause:** the mirrored letters and the upside-down Pico from above. Red was meant for 3V3(OUT) on pin 36, on the f–j side, and ended up on the other side or one column over.
- **Fix:** move the wires to these holes:

| Wire | Sensor end | Pico end | Connection |
| --- | --- | --- | --- |
| Red | D30 (`+`) | **J5** | `+` to 3V3(OUT), pin 36 |
| Yellow | D31 (`out`) | **A20** | `out` to GP15, pin 20 |
| Black | D32 (`−`) | **A3** | `−` to GND, pin 38 |

Nothing was damaged. A DHT22 data line on the wrong GPIO just means no readings.

### 5. The Pico 2 W didn't show up in mpremote after flashing

- **What we saw:** after copying the UF2, the drive ejected, and `mpremote connect list` showed no Pico:

```text
❯ mpremote connect list
/dev/cu.Bluetooth-Incoming-Port None 0000:0000 None None
/dev/cu.debug-console None 0000:0000 None None
/dev/cu.usbmodemHA0F456015295 HA0F45601529 291a:3367 Anker Innovations Limited AnkerWork C310 Webcam
```

- **Cause:** the drive ejecting is normal, because the Pico reboots into MicroPython. It just hadn't re-enumerated on USB as a serial port yet.
- **Fix:** unplug the Pico, wait about 5 seconds, and plug it back in **without** holding BOOTSEL. The next list showed it:

```text
/dev/cu.usbmodem11301 4f8373d531a666c8 2e8a:0005 MicroPython Board in FS mode
```

If it still doesn't appear, hold BOOTSEL and plug in. If the `RP2350` drive comes back, the flash didn't take, so copy the UF2 again. If you're on a hub or dock, try a USB port on the Mac itself.

### 6. DHT22 `ETIMEDOUT`: loose contacts and a stuck sensor

- **What we saw:** the sensor read fine once, then failed:

```text
dht: read failed (attempt 1): [Errno 110] ETIMEDOUT
dht: read failed (attempt 2): [Errno 110] ETIMEDOUT
dht: read failed (attempt 3): [Errno 110] ETIMEDOUT
dht: no valid reading this cycle
```

Later it worked again: "oh it started working."

- **Cause:** two things, and they look the same from the outside. The module's bent pins were only partly pushed into the breadboard, so contact came and went as things were moved. And a DHT22 can get stuck and stop answering until its power is cut.
- **Fix:**
  1. Push the module straight down until its pins are fully seated, and press the three jumper ends in firmly.
  2. Unplug the Pico, wait 5 seconds, and plug it back in to power-cycle the sensor.
  3. Run a 10-reading test, and gently wiggle the module and wires while it runs to find a loose spot:

```bash
mpremote connect /dev/cu.usbmodem11401 exec $'import dht, time\nfrom machine import Pin\ns = dht.DHT22(Pin(15))\ntime.sleep(2)\nfor i in range(10):\n    try:\n        s.measure(); print(i, "OK", s.temperature()*9/5+32, s.humidity())\n    except Exception as e:\n        print(i, "FAIL", e)\n    time.sleep(3)'
```

All 10 came back OK:

```text
0 OK 74.119992 54.8
1 OK 74.3 54.100004
...
9 OK 74.48 53.100004
```

For a permanent fix, solder the DHT22 to a small perfboard, or use female jumper wires straight onto its pins.

## Next: onto the badge

The sensor is reading and sending. **Part 3** makes the display Pico listen for those packets and puts the temperature and humidity in the footer of the clock page.
