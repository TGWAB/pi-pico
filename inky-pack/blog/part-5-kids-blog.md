---
title: "E-Ink Pico Badge, Part 5: A LAN-Only Blog for My Daughter on a Pinless Pico W"
description: "A spare Raspberry Pi Pico W with no header pins becomes a tiny blog server on my home network, so my 10-year-old can learn the write → draft → publish process without putting anything on the internet. Part 5 of the Pico series, including the empty board, the reset crash and the Wi-Fi status -2 that got in the way."
tags: [raspberry-pi, pico, micropython, blog, kids, home-network, maker, how-to]
thumbnail-img: /assets/img/inky-badge-part-5-kids-blog.webp
---

> **DRAFT.** Not for publishing yet. The thumbnail image doesn't exist yet.

# E-Ink Pico Badge, Part 5: A LAN-Only Blog for My Daughter on a Pinless Pico W

Parts 1 to 4 were about the e-ink badge:

1. **Part 1:** the clock and name badge on a Pico W with a Pimoroni Pico Inky Pack.
2. **Part 2:** a second Pico, a Pico 2 W on a breadboard with a DHT22, that reads temperature and humidity.
3. **Part 3:** the sensor's readings on the badge.
4. **Part 4:** reading the sensor from any computer on the network with one CLI command.
5. **Part 5 (this post):** a LAN-only blog for my daughter on a pinless Pico W.

Part 5 uses a spare board from the same drawer: a **Raspberry Pi Pico W with no header pins soldered on**. I wanted to give my 10-year-old daughter a place to write and post things, and to learn how blogging works: write something, save it as a **draft**, check it, then **publish** it. The catch is that she isn't ready to publish to the internet. So the blog had to stay **on our home network only**.

It works. On December 7, 2026 at 8:11 PM ET, the pinless Pico W booted the blog, joined my IoT Wi-Fi and served its home page:

```text
MPY: soft reboot
blog: 0 post(s) on flash, 764.0 KB free
wifi: connecting...
wifi: connected
blog: open http://192.168.1.235/ in a browser on the home network
blog: or try http://kidsblog.local/ (may not work on every device)
http: listening on port 80
clock: set from NTP, 2026-12-07 20:11 Eastern
http: GET /apple-touch-icon-precomposed.png -> 404
http: GET / -> 200
http: GET / -> 200
http: GET /favicon.ico -> 204
```

Getting there took a few detours, which are in **Obstacles & fixes** at the end.

## Why a Pico W, and why not LeafWiki

My first idea was **LeafWiki**, a self-hosted wiki/blog that usually runs in a Docker container. That doesn't work on a Pico. LeafWiki is a Go program that needs a real operating system (Linux, macOS or Windows) or Docker. A Pico W has an RP2040 chip with **264 KB of RAM** and no operating system. It runs MicroPython directly on the chip. LeafWiki could run on a Raspberry Pi Zero 2 W or newer with 64-bit Raspberry Pi OS, but I didn't want to use a bigger board for this.

So I wrote a small blog server from scratch in MicroPython. There's no outside project to go stale, and I know every line. It only uses modules built into MicroPython: `network`, `socket`, `json`, `os`, `binascii` and `gc`, plus `ntptime` for the clock.

No pins are needed. The board only uses USB (for power and for copying files) and Wi-Fi.

## Why it's LAN only

> **This blog must never be exposed to the internet.** No port forwarding on the router, no tunnels (Cloudflare Tunnel, ngrok, Tailscale Funnel and so on), no cloud service.

There are two reasons:

- The Pico serves **plain HTTP**. There's no HTTPS, so everything, including the editor password, travels unencrypted on the home network.
- The editor is protected by **HTTP Basic authentication** with one password. That's fine as a lock on a home network. It isn't real internet security.

On the home Wi-Fi, anyone can read published posts. Only someone with the editor password can write, edit or delete. That's exactly the audience I want for her first blog: family.

Every page has a footer that says so: *"This blog lives only on our home Wi-Fi. It is not on the internet."*

## Parts

| Part | Notes |
| --- | --- |
| Raspberry Pi Pico W, no header pins | Already had MicroPython on it (v1.23.0) |
| USB data cable | Power, and copying files from the Mac |
| MacBook with `mpremote` | mpremote 1.29.0 |
| Home Wi-Fi, 2.4 GHz | my IoT Wi-Fi. The Pico W doesn't do 5 GHz |

## Firmware (optional)

The pinless Pico W already had MicroPython, so I didn't need to flash anything. If you have a fresh board, or want to match my other Picos, use **Pimoroni MicroPython v1.29.0-2 for Pico W**:

- `picow-v1.29.0-2-pimoroni-micropython.uf2`
- https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/picow-v1.29.0-2-pimoroni-micropython.uf2

To check what's on the board:

```bash
mpremote connect id:<PICO_SERIAL> exec "import sys; print(sys.version)"
```

To flash: hold **BOOTSEL**, plug the Pico into the Mac, release BOOTSEL, and copy the `.uf2` onto the **`RPI-RP2`** drive that appears.

## How the blog works

The code is two files:

- **`main.py`** handles the hardware: the LED, Wi-Fi (with reconnects), the clock and the network connections on port 80.
- **`blog.py`** is the blog: pages, the editor, the password check, the tiny markup and saving posts. Because it doesn't touch hardware, I could test it on a computer.

### Pages

| URL | Who can see it | What it shows |
| --- | --- | --- |
| `/` | anyone on the home network | Home page: published posts, newest first |
| `/post/3` | anyone if published; editor password if it's a draft | One post |
| `/editor` | editor password | All posts with Draft/Published badges, Edit / View / Delete, free space |
| `/editor/new` | editor password | New post: title, story, Draft or Published |
| `/editor/3/edit` | editor password | Edit a post, switch Draft ↔ Published |
| `/editor/3/delete` | editor password | "Do you really want to delete…?" then delete |

### The draft → publish flow

This is the teaching point. In the editor, every post has a **Save as…** choice:

- **Draft**: saved on the Pico, but hidden. It isn't on the home page, and its link returns "Page not found" to anyone without the editor password. She can still preview it from the editor, where it shows a "Draft preview" banner.
- **Published**: on the home page for everyone on our home Wi-Fi.

She can move a post back from Published to Draft too. After saving, the editor says what happened: "Saved as a draft. It is not on the home page yet." or "Published! Everyone on our home Wi-Fi can read it now."

### A tiny markup

She can format posts with a few simple rules:

| Type this | Get this |
| --- | --- |
| a blank line | a new paragraph |
| a single new line | a line break |
| `# My heading` | a heading |
| `*bold words*` | **bold words** |
| `[words](https://example.com)` | a link (only `http://` and `https://`) |

The important part is that **everything is HTML-escaped first**. If she types `<script>` or any HTML, it shows up as text. Here's the loop that turns her text into paragraphs and headings:

```python
def iter_markup(text):
    """Yield HTML pieces for a post body."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    para = []
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            if para:
                yield "<p>" + "<br>".join(para) + "</p>\n"
                para = []
            continue
        level, rest = _heading_level(line.lstrip())
        if level:
            if para:
                yield "<p>" + "<br>".join(para) + "</p>\n"
                para = []
            tag = "h{}".format(min(level + 1, 6))   # # -> h2 (page title is h1)
            yield "<{0}>{1}</{0}>\n".format(tag, render_inline(html_escape(rest)))
            continue
        para.append(render_inline(html_escape(line)))
    if para:
        yield "<p>" + "<br>".join(para) + "</p>\n"
```

It uses `yield`, so it hands back one paragraph at a time instead of building the whole page as one big string. That matters with 264 KB of RAM.

### Saving posts safely

Each post is a JSON file in `/posts` on the Pico's flash: `/posts/0001.json`, `/posts/0002.json`, and so on. There's also `/posts/index.json`, a small list of titles and statuses that the home page uses, so it doesn't have to open every post. Saves go to a temporary file first and are then renamed into place:

```python
def _write_json_atomic(path, obj):
    """Write to a temp file, then rename over the target (safe if power drops)."""
    f = open(TMP_FILE, "w")
    try:
        json.dump(obj, f)
    finally:
        f.close()
    try:
        os.rename(TMP_FILE, path)
    except OSError:
        # Filesystem that won't rename over an existing file.
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(TMP_FILE, path)
```

If the power is pulled mid-save, the old post is still intact. If `index.json` is ever lost or doesn't match the files, it's rebuilt from them at boot.

Limits: **8 KB per post** (several pages of writing) and **50 posts**. The editor shows how much flash is free. The boot log above says `764.0 KB free`, which is plenty.

### The editor password

The editor uses HTTP Basic authentication. The browser shows a login box, and after that it sends the password with every editor request. Any user name works; only the password is checked, against `EDITOR_PASSWORD` in `secrets.py`. If no editor password is set, the editor stays locked.

### One request at a time

The server accepts one browser connection, reads the request, answers it in 512-byte pieces and closes it. A second visitor just waits a moment. For a family blog, that's fine. A client that connects and sends nothing is dropped after 8 seconds.

The main loop also keeps Wi-Fi up. If the connection drops, the LED goes off, the server socket is closed, and it tries again every 10 seconds.

## Setup

The project files are in `~/Grok/pi-projects/pico-kids-blog`: `main.py`, `blog.py`, `secrets_template.py` and a `README.md` with the full guide.

### 1. Pick the board by its serial number

```bash
mpremote connect list
```

Use `id:<PICO_SERIAL>` in every command. Port names like `/dev/cu.usbmodem11401` change depending on what's plugged in (see obstacle 1).

### 2. Copy the program

```bash
cd ~/Grok/pi-projects/pico-kids-blog
mpremote connect id:<PICO_SERIAL> cp main.py :main.py
mpremote connect id:<PICO_SERIAL> cp blog.py :blog.py
```

### 3. Fill in secrets.py on the Mac, then copy it

```bash
cp secrets_template.py secrets.py
# open secrets.py in any editor, fill in the three values, and SAVE

grep WIFI_SSID secrets.py        # must not say "your-wifi-name"
grep EDITOR_PASSWORD secrets.py  # must not say "change-me"

mpremote connect id:<PICO_SERIAL> cp secrets.py :secrets.py
```

The template looks like this (placeholders only):

```python
WIFI_SSID = "your-wifi-name"
WIFI_PASSWORD = "your-wifi-password"
EDITOR_PASSWORD = "change-me"
```

Edit and save **before** copying. Copying first and editing later is how the placeholder ended up on the Pico (obstacle 3).

### 4. Start it and watch it boot

```bash
mpremote connect id:<PICO_SERIAL> repl
```

In the REPL window, press **Ctrl-C**, then **Ctrl-D**. Ctrl-D soft-reboots the Pico from the normal REPL, which runs `main.py`. Don't use `reset + repl` (obstacle 2). The boot log at the top of this post is what I got. Press **Ctrl-]** to leave. The blog keeps running.

The LED blinks 3 times at boot and stays on while Wi-Fi is connected.

### 5. Give it a fixed address

The Pico got **192.168.1.235**. I'll make a **DHCP reservation** for that address in the router so it doesn't change.

I also use my own domain for names that only resolve inside my home network: `pi-sensor.mykk.foo` and `pi-badge.mykk.foo` from Part 4. I can add `blog.mykk.foo` → 192.168.1.235 the same way, so she can type a name instead of an IP. That's a local DNS entry on the router. It doesn't make the blog reachable from the internet.

The Pico also offers `kidsblog.local` through mDNS. That may or may not work, depending on the device. The IP always works.

## Her first post

1. Open `http://192.168.1.235/editor`. A login box appears. Type any user name and the editor password.
2. Tap **+ Write a new post**.
3. Write a **Title** and her story. She can try `# ` for a heading and `*bold*`.
4. Leave **Draft** selected and tap **Save**. The editor says it's saved but hidden.
5. In **My posts**, the post has a yellow **Draft** badge. Tap **View** to preview it.
6. When she's happy with it, tap **Edit**, choose **Published**, and **Save**.
7. Open **Home**. The post is there. Anyone at home can read it, and nobody on the internet can.
8. **Delete** always asks "Do you really want to delete…?" first.

## Backups

Her posts live only on the Pico's flash, so back them up to the Mac:

```bash
mkdir -p ~/Grok/pi-projects/pico-kids-blog/backup-$(date +%Y-%m-%d)
cd ~/Grok/pi-projects/pico-kids-blog/backup-$(date +%Y-%m-%d)
mpremote connect id:<PICO_SERIAL> cp -r :posts .
```

Talking to the Pico with mpremote stops `main.py`. To start the blog again, open `repl` and press Ctrl-C, then Ctrl-D.

## Limits

- **LAN only, plain HTTP.** No encryption.
- **One request at a time.**
- **264 KB of RAM**, so pages are streamed in small pieces, and posts are capped at 8 KB each and 50 in total.
- **Basic auth** is a simple lock for the home network, not real security.
- **Text only.** No images or uploads.
- **Dates** come from an NTP time server. That's an outgoing request, and it doesn't expose the blog. If it fails, posts just have no date. Set `NTP_ENABLED = False` to turn it off.

## Obstacles & fixes

### 1. The pinless Pico was empty

- **What we saw:** the pinless Pico W had no files on it.
- **Cause:** earlier, `sensor.py` was copied to this board by mistake, because port numbers like `/dev/cu.usbmodem11401` shift when two boards are plugged in. I then removed that file with `mpremote rm :main.py`, which left the board empty. Part 4, obstacle 3, is the same mix-up from the sensor's side.
- **Fix:** pick the board by its USB serial number, `mpremote connect id:<PICO_SERIAL> …`. The serial stays with the board, whatever port name it gets. An empty board was fine for this project, since the blog starts with no posts.

### 2. `reset + repl` crashed

- **What we saw:**
  ```text
  OSError: [Errno 6] Device not configured
  ```
  This happened with `mpremote connect id:<PICO_SERIAL> reset + repl`, even though the files had copied fine. A second copy run said `Up to date: main.py`.
- **Cause:** `mpremote reset` is a hard reset. The Pico drops off USB and reconnects, so the serial port disappears for a moment, and the `repl` that follows can't find it.
- **Fix:** open the REPL first and restart the program from inside it:
  ```bash
  mpremote connect id:<PICO_SERIAL> repl
  ```
  Then press **Ctrl-C** and **Ctrl-D**. The log starts with `MPY: soft reboot`, and `main.py` runs, because MicroPython only skips `main.py` when the soft reset comes from the raw REPL.

### 3. Wi-Fi failed with status -2

- **What we saw:** the log kept repeating:
  ```text
  wifi: connecting...
  wifi: failed, status -2
  ```
- **Cause:** status **-2** means no network with that name was found (`CYW43_LINK_NONET`, or `STAT_NO_AP_FOUND` in MicroPython). It isn't a wrong password; that's **-3**. `secrets.py` on the Pico still had the placeholder `WIFI_SSID = "your-wifi-name"`. I had opened the local file with `open -e secrets.py`, which returns to the terminal right away, and copied the file to the Pico before editing and saving it.
- **Fix:** edit and **save** `secrets.py` first, check it, then copy it:
  ```bash
  grep WIFI_SSID secrets.py
  mpremote connect id:<PICO_SERIAL> cp secrets.py :secrets.py
  ```
  Then `repl`, Ctrl-C, Ctrl-D. After that the log showed `wifi: connected`.

  The Wi-Fi status codes, from the cyw43 driver source (`lib/cyw43-driver/src/cyw43.h`):

  | Status | Meaning |
  | --- | --- |
  | 0 | Idle, no connection |
  | 1 | Joining |
  | 2 | Joined, but no IP address yet |
  | 3 | Connected, with an IP address |
  | -1 | Connection failed |
  | -2 | No network with that name found |
  | -3 | Wrong password |

### 4. A 404 for apple-touch-icon

- **What we saw:**
  ```text
  http: GET /apple-touch-icon-precomposed.png -> 404
  http: GET / -> 200
  ```
- **Cause:** iOS and Safari ask for an icon to use if you add the page to the home screen. The blog doesn't have one.
- **Fix:** nothing needed. It's harmless. The blog already answers `/favicon.ico` with `204 No Content`, and the same trick could be used for the Apple icon paths if the 404 ever bothers anyone.

### 5. Testing on Linux, running on a Mac

- **What we saw:** while building it, I tested the code on a Linux machine with the MicroPython Unix port and with Python 3, and a few small differences showed up. MicroPython has no `os.path` and no `str.isalnum()`. The MicroPython Unix port on my Linux test machine used the machine's local time zone for `mktime()`, not UTC. And the "nothing to read yet" socket error is number 11 on Linux and the Pico, but 35 on macOS (Part 4, obstacle 4).
- **Cause:** MicroPython leaves out some Python features to save space, and each operating system has its own defaults.
- **Fix:** the blog avoids those functions. It works out dates with its own calendar math, including US daylight saving time, and it treats 11, 35 and the timeout code 110 as "nothing yet". The tests pass on both MicroPython 1.29.0 and Python 3.

## Wrapping up

The Pico series now has a fifth board doing something different: a small, private blog on our home network. My daughter gets to write, save drafts, check them and publish them, and learn the rhythm of blogging, without anything leaving the house.

Next, she writes her first post.
