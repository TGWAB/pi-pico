# Pico W kids' blog (LAN only)

A tiny blog web server that runs on a **Raspberry Pi Pico W** in MicroPython. It is a place for a 10-year-old to write posts, save them as **drafts**, and **publish** them, and so learn how blogging works. Anyone on the home network can read the published posts in a browser. Only someone with the editor password can write, edit or delete posts.

> **LAN ONLY. Never expose this to the internet.**
> Do **not** set up port forwarding on the router for the Pico, do **not** use a tunnel (Cloudflare Tunnel, ngrok, Tailscale Funnel, etc.), and do **not** put it behind a cloud service. The Pico speaks plain HTTP with no encryption, and the editor password is sent in plain text on the home network. It is fine for a family LAN and nothing more.

No pins, soldering or wiring are needed. The Pico W only needs USB power and Wi-Fi.

---

## 1. What's in this folder

| File | Goes on the Pico? | What it is |
| --- | --- | --- |
| `main.py` | yes, as `main.py` | Starts Wi-Fi, the LED and the web server on port 80. Runs automatically at boot. |
| `blog.py` | yes | The blog itself: pages, the editor, the tiny markup, the post storage, the password check and the themes (section 12). |
| `secrets_template.py` | yes, **renamed to `secrets.py`** | Template for the Wi-Fi name, Wi-Fi password, editor password and blog title. Copy it to `secrets.py`, fill it in, and copy that to the Pico. `secrets.py` is gitignored. |
| `tests/test_blog.py` | no | Tests that run on a computer (MicroPython Unix port or Python 3). |
| `README.md` | no | This guide. |
| `theme-previews/` | no | PNG previews of each theme, and `all-themes.png` with all of them side by side. |

On the Pico, posts are saved as JSON files in a `/posts` folder, one file per post (`/posts/0001.json`, `/posts/0002.json`, …), plus `/posts/index.json`, a small list of titles used for the home page.

The chosen theme is saved in `/settings.json` on the Pico. It is created the first time a theme is picked in the editor.

### Pages

| URL | Who can see it | What it shows |
| --- | --- | --- |
| `http://<pico-ip>/` | anyone on the home network | Home page: published posts, newest first |
| `http://<pico-ip>/post/3` | anyone (published); editor password needed for drafts | One post. A draft shows a "Draft preview" banner to the editor only |
| `http://<pico-ip>/editor` | editor password | All posts with Draft/Published badges, Edit / View / Delete, free space on the Pico |
| `http://<pico-ip>/editor/new` | editor password | New post: title, story, **Draft** or **Published** |
| `http://<pico-ip>/editor/3/edit` | editor password | Edit a post and change Draft ↔ Published |
| `http://<pico-ip>/editor/3/delete` | editor password | "Do you really want to delete…?" confirmation, then delete |

**Formatting tricks** in a post (also shown under the editor's text box):

| Type this | Get this |
| --- | --- |
| a blank line | a new paragraph |
| a single new line | a line break |
| `# My heading` at the start of a line | a heading |
| `*bold words*` | **bold words** |
| `[words to show](https://example.com)` | a link (only `http://` and `https://` links) |

Anything that looks like HTML (for example `<b>`) is shown as plain text, so a post can't break the page or inject code.

---

## 2. Firmware

If the Pico W already has MicroPython on it, you can skip to section 3. One board used for this project reported `MicroPython v1.23.0 on 2024-06-02`.

Check the version (then restart the blog, because `mpremote exec` stops `main.py`):

```bash
mpremote connect id:<PICO_SERIAL> exec "import sys; print(sys.version)"
mpremote connect id:<PICO_SERIAL> reset
```

The blog only uses built-in MicroPython modules (`network`, `socket`, `json`, `os`, `binascii`, `gc`, and optionally `ntptime`), which have been in MicroPython for years, so v1.23.0 should run it. That hasn't been tested on the board itself, though.

**Optional: upgrade (or flash a fresh board) to Pimoroni MicroPython v1.29.0-2 for Pico W.** This is the same build family your other Picos run, so everything behaves the same:

- File: `picow-v1.29.0-2-pimoroni-micropython.uf2` (2,419,200 bytes, SHA-256 `9c06967de0cd60c8be9774b081d6e5a1abff60d4ad25e5167ddf0b19a0527715`)
- Download: https://github.com/pimoroni/pimoroni-pico/releases/download/v1.29.0-2/picow-v1.29.0-2-pimoroni-micropython.uf2 (checked: HTTP 200)

Why Pimoroni's build and not the standard micropython.org `RPI_PICO_W` build (currently `RPI_PICO_W-20260824-v1.29.0.uf2`)? Both are MicroPython v1.29.0. The Pimoroni build is the one already on your other boards, and it includes the frozen networking modules such as `ntptime`. Pick the file with **`picow`** in the name: `pico-…` is for the Pico without Wi-Fi, and `pico2…` is for Pico 2 boards.

### Flashing (optional)

Flashing the UF2 normally **keeps the files** already on the Pico. Still, if there is anything on this Pico you care about, back it up first: `mpremote connect id:<PICO_SERIAL> ls`.

1. Unplug the Pico W.
2. **Hold the BOOTSEL button** (the small white button on the board).
3. Plug the USB cable into the Mac while still holding BOOTSEL, then release it.

   *Why:* holding BOOTSEL at power-up starts the bootloader instead of MicroPython.
4. A drive named **`RPI-RP2`** appears in Finder (the Pico W has an RP2040 chip; Pico 2 boards show `RP2350` instead).
5. Copy the UF2 onto it:

   ```bash
   cp ~/Downloads/picow-v1.29.0-2-pimoroni-micropython.uf2 /Volumes/RPI-RP2/
   ```

   The Pico restarts by itself and the drive disappears. That is normal, and so is a Finder warning that the disk was not ejected properly.

---

## 3. Find the Pico

```bash
mpremote connect list
```

The second column of each line is that board's USB serial number. Use it as `<PICO_SERIAL>` in the commands below. Port names like `/dev/cu.usbmodem11401` change depending on what else is plugged in and in what order, which is why every command here uses `id:<PICO_SERIAL>` instead.

---

## 4. Copy the blog onto the Pico

```bash
# from this folder (pico-kids-blog)

# the program (runs at boot because it is called main.py)
mpremote connect id:<PICO_SERIAL> cp main.py :main.py
mpremote connect id:<PICO_SERIAL> cp blog.py :blog.py

```

*Why two files?* `main.py` handles the hardware (Wi-Fi, LED, network connections) and `blog.py` handles the blog. Keeping them separate also let the blog logic be tested on a computer.

Now make a local `secrets.py` on the Mac, fill it in, and copy it up. **Edit and save it before you copy it.** Copying it first and editing afterwards leaves the placeholders on the Pico, and the Pico then can't find your Wi-Fi (that's what happened to us; see "Obstacles & fixes" in blog post 5):

```bash
cp secrets_template.py secrets.py      # local copy on the Mac
# open secrets.py in any editor, fill in the four values, and SAVE the file

grep WIFI_SSID secrets.py              # your 2.4 GHz network, not "your-wifi-name"
grep EDITOR_PASSWORD secrets.py        # your editor password, not "change-me"
grep BLOG_TITLE secrets.py             # the header title, or "My Blog"

mpremote connect id:<PICO_SERIAL> cp secrets.py :secrets.py
```

*Why `grep`?* It shows what is actually saved in the file on disk. Some editors, and `open -e`, return to the terminal before you've saved, so the copy can grab the old contents.

In `secrets.py`:

```python
WIFI_SSID = "..."          # your 2.4 GHz Wi-Fi name
WIFI_PASSWORD = "..."      # its password
EDITOR_PASSWORD = "..."    # the password for the editor pages
BLOG_TITLE = "My Blog"     # header and browser title; change this
```

- The Pico W only joins **2.4 GHz** Wi-Fi.
- Choose an editor password a child can type. It keeps casual visitors on the home network out of the editor. It is **not** real security.
- `BLOG_TITLE` is the name in the header. The default in the template is `My Blog`. The Pico uses `secrets.BLOG_TITLE` when that string is non-empty, otherwise the default in `blog.py`.
- If you made a local `secrets.py`, keep it private. Never put it in a blog post or share it.
- If `EDITOR_PASSWORD` is left as `""`, the editor stays locked (the page says so).

Check what's on the Pico:

```bash
mpremote connect id:<PICO_SERIAL> ls
```

You should see `main.py`, `blog.py` and `secrets.py`.

---

## 5. Start it and find the IP

Open the serial monitor, then restart the program from inside it:

```bash
mpremote connect id:<PICO_SERIAL> repl
```

Then, in the REPL window:

1. Press **Ctrl-C**. This stops whatever is running and gives you the `>>>` prompt.
2. Press **Ctrl-D**. This soft-reboots the Pico, and a soft reboot started from the normal REPL runs `main.py`. You'll see `MPY: soft reboot` followed by the blog's boot log.

*Why not `mpremote reset + repl`?* `mpremote reset` is a **hard** reset. The Pico drops off USB and reconnects, so the serial port disappears for a moment and mpremote loses it. On the Mac that showed up as `OSError: [Errno 6] Device not configured`, even though the files had copied fine. Opening `repl` first keeps one connection open the whole time.

*Why does Ctrl-D work?* MicroPython skips `main.py` only when a soft reset comes from the **raw REPL**, which is what mpremote uses for `exec`, `run` and file copies. Ctrl-D in the normal REPL runs `main.py`.

Press **Ctrl-]** to leave the REPL. The blog keeps running.

A sample boot log (the address `192.168.1.52` is an **example**, not a reservation to copy):

```text
MPY: soft reboot
blog: 0 post(s) on flash, 764.0 KB free
wifi: connecting...
wifi: connected
blog: open http://192.168.1.52/ in a browser on the home network
blog: or try http://kidsblog.local/ (may not work on every device)
http: listening on port 80
clock: set from NTP, 2026-12-07 20:11 Eastern
http: GET /apple-touch-icon-precomposed.png -> 404
http: GET / -> 200
http: GET / -> 200
http: GET /favicon.ico -> 204
```

The last four lines are browser requests. The `apple-touch-icon-precomposed.png` 404 is just iOS/Safari asking for a home-screen icon. It's harmless (see the optional icon note below).

**LED:** it blinks 3 times at boot, then stays **on** while Wi-Fi is connected. If it goes off, Wi-Fi dropped, and the Pico keeps retrying every 10 seconds.

Open `http://<pico-ip>/` in a browser on the Mac, an iPad or a phone on the home network.

**Name instead of IP:** the Pico asks to be called `kidsblog`, and MicroPython also answers mDNS queries for `kidsblog.local`. That may or may not work on macOS, and often doesn't on Windows or Android. **The IP address always works.**

### Give it a fixed IP (recommended)

Make a **DHCP reservation** for the Pico in your router, so its IP never changes and it can be bookmarked. **192.168.1.52** in the sample log above is an **example** address, not one you should copy. Reserve whatever address your router actually gave this Pico. In the router's settings, look for "DHCP reservation", "Address reservation" or "Static lease", pick the Pico W from the client list, and reserve that address.

**Optional: a LAN DNS name.** This project's other boards use `pi-sensor.mykk.foo` and `pi-badge.mykk.foo`, names that only resolve inside one home network. You can add **`blog.mykk.foo`** (or a name on a domain you control) pointing at the Pico in the router's local DNS (sometimes called "DNS host override" or "local DNS record"). A reader can then open `http://blog.mykk.foo/` instead of remembering an IP. Use a subdomain of a domain you own rather than `.local` or a made-up ending like `.lan`: `.local` is reserved for mDNS, and made-up endings can collide with names registered later. This is a name on your home network only. It doesn't publish anything to the internet.

---

## 6. First post: a walkthrough for her

1. Open `http://<pico-ip>/editor` in a browser. A login box pops up. The **user name can be anything** (for example `editor`); type the **editor password**.
2. Tap **+ Write a new post**.
3. Give it a **Title**, and write the story in **Your story**. Try a heading with `# ` and some `*bold*`.
4. Under **Save as…**, leave **Draft** selected and tap **Save**.

   *Why draft first?* A draft is saved on the Pico but hidden. It is not on the home page, and someone opening its link without the password gets "Page not found". Real bloggers write drafts first and check them before publishing.
5. Back in **My posts**, the post has a yellow **Draft** badge. Tap **View** to preview it (it shows a "Draft preview" banner).
6. When it looks good, tap **Edit**, choose **Published**, and tap **Save**. The banner turns green: "Published! Everyone on our home Wi-Fi can read it now."
7. Open `http://<pico-ip>/` (Home). The post is there, newest first. Anyone at home on the Wi-Fi can read it. Nobody on the internet can.
8. To un-publish, edit the post and choose **Draft** again. To remove it, tap **Delete**. It asks "Do you really want to delete…?" first, so nothing is deleted by accident.

The editor also shows **free space on the Pico** and how many posts there are (up to 50). Each post can be up to 8 KB of text, which is several pages of writing.

Post dates are shown in US Eastern time. The Pico has no battery-backed clock, so it asks an internet time server (NTP) for the time after it joins Wi-Fi. If that fails (for example, if that Wi-Fi has no internet), posts simply have no date. To stop even that outgoing time request, set `NTP_ENABLED = False` in `main.py`.

---

## 7. Back up the posts to the Mac

```bash
mkdir -p backup-$(date +%Y-%m-%d)
cd backup-$(date +%Y-%m-%d)
mpremote connect id:<PICO_SERIAL> cp -r :posts .
mpremote connect id:<PICO_SERIAL> reset
```

This copies the Pico's `/posts` folder into a dated backup folder on the Mac. *Why a dated folder?* A plain `mpremote cp -r :posts .` puts a `posts` folder in whatever folder you're in, and the next backup would overwrite it. The last `reset` is needed because talking to the Pico with mpremote stops `main.py`. Don't add `+ repl` after it: the reset makes the Pico reconnect on USB, and mpremote can lose the port (`OSError: [Errno 6] Device not configured`). To watch it boot, use `repl` and then Ctrl-C, Ctrl-D.

To restore: `mpremote connect id:<PICO_SERIAL> cp -r posts :` then `mpremote connect id:<PICO_SERIAL> reset`.

---

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `mpremote connect list` doesn't show the Pico | Cable is charge-only, or the board is in BOOTSEL mode | Use a data USB cable; unplug and replug without holding BOOTSEL |
| Serial says `ERROR: secrets.py not found` and the LED keeps blinking | `secrets.py` wasn't copied | Redo the secrets step in section 4, then `reset` |
| Serial keeps repeating `wifi: connecting...` / `wifi: failed, status -2` | No network with that name was found. Often `secrets.py` still has the placeholder `WIFI_SSID = "your-wifi-name"` | Check the local file with `grep WIFI_SSID secrets.py`, fix and save it, copy it again, then `repl` → Ctrl-C → Ctrl-D. Also check the network is 2.4 GHz and in range. See the status-code table below |
| Serial says `wifi: failed` or `wifi: timeout` | Wrong Wi-Fi name or password, 5 GHz-only network, or out of range | Check `secrets.py` (case matters), use a 2.4 GHz network, move closer |
| LED is off after boot | Not connected to Wi-Fi | Watch the serial output for `wifi:` lines |
| The browser can't open the IP | Mac/phone is on a different network, or the Pico got a new IP | Join the same home network; read the IP again from the serial output (`mpremote connect id:<PICO_SERIAL> repl`, then Ctrl-C, Ctrl-D); reserve that address in the router |
| `mpremote ... reset + repl` fails with `OSError: [Errno 6] Device not configured` | The hard reset makes the Pico drop off USB and reconnect, so mpremote loses the port | Use `mpremote connect id:<PICO_SERIAL> repl`, then Ctrl-C and Ctrl-D |
| `http: GET /apple-touch-icon-precomposed.png -> 404` (or `/apple-touch-icon.png`) | iOS/Safari asks for a home-screen icon | Harmless, ignore it. Optionally add an icon (see below) |
| `kidsblog.local` doesn't open | mDNS isn't supported or is blocked on that device | Use the IP |
| The blog doesn't start after copying files | `main.py` was skipped by the soft reset | `mpremote connect id:<PICO_SERIAL> reset` |
| `mpremote exec ...` or `mpremote run ...` and then the blog stops | Those commands interrupt `main.py` | `mpremote connect id:<PICO_SERIAL> reset` afterwards |
| Editor says "Editor locked" | `EDITOR_PASSWORD` is empty | Set it in `secrets.py`, reset |
| Browser keeps logging in with an old password | The browser cached the old Basic-auth login | Close all browser windows (or use a private window) and try again |
| "This post is too big" | Title + story over 8 KB | Split it into two posts |
| "The blog is full (50 posts)" | Post limit reached | Back up, then delete old posts |
| No dates on posts | NTP time sync failed | Harmless. Check that the Wi-Fi network has internet, or ignore |
| Pages load slowly or not at all when two devices open it at once | The Pico handles **one request at a time** | Wait a second and reload |

### Wi-Fi status codes

When the log says `wifi: failed, status N` or `wifi: timeout, status N`, `N` is what `wlan.status()` returned. These are the values in the cyw43 Wi-Fi driver that MicroPython uses on the Pico W (`lib/cyw43-driver/src/cyw43.h`), with the matching `network.STAT_*` names from MicroPython:

| Status | cyw43 name | MicroPython constant | Meaning |
| --- | --- | --- | --- |
| 0 | `CYW43_LINK_DOWN` | `STAT_IDLE` | No connection and no activity |
| 1 | `CYW43_LINK_JOIN` | `STAT_CONNECTING` | Connected to Wi-Fi, still joining |
| 2 | `CYW43_LINK_NOIP` | (none) | Connected to Wi-Fi, but no IP address yet |
| 3 | `CYW43_LINK_UP` | `STAT_GOT_IP` | Connected, with an IP address |
| -1 | `CYW43_LINK_FAIL` | `STAT_CONNECT_FAIL` | Connection failed for another reason |
| -2 | `CYW43_LINK_NONET` | `STAT_NO_AP_FOUND` | No matching network name found (could be out of range, down, 5 GHz only, or a wrong/placeholder name in `secrets.py`) |
| -3 | `CYW43_LINK_BADAUTH` | `STAT_WRONG_PASSWORD` | Authentication failure (wrong password) |

The blog treats any negative status as a failed attempt, waits 10 seconds, and tries again.

### Optional: an icon for browser tabs and home screens

Browsers ask for `/favicon.ico`, and the blog answers `204 No Content`, so there's no error. iOS and Safari also ask for `/apple-touch-icon-precomposed.png` or `/apple-touch-icon.png`, which currently get a `404`. That's harmless. If the 404 bothers you, you could add a route in `blog.py` that returns 204 for those paths too, the same way `/favicon.ico` is handled.

## 9. How it works (short)

- **Wi-Fi:** on boot it joins Wi-Fi (up to 20 s per try) and retries every 10 s if it drops. While connected it checks the link every 5 s. The LED shows the state.
- **Web server:** a single listening socket on port 80. It accepts one client, reads the request (headers up to 4 KB, form data up to 28 KB), answers, closes, and waits for the next. A client that connects and sends nothing is dropped after 8 s.
- **Streaming:** pages are written to the network in 512-byte pieces instead of building one giant string, to save RAM (the RP2040 has 264 KB).
- **Saving posts safely:** each save writes a temporary file and then renames it into place, so a power cut mid-save can't leave a half-written post. If `index.json` is lost or doesn't match the post files, it is rebuilt from them at boot. Deleted post numbers are not reused.
- **Password:** HTTP Basic authentication. The browser asks once and then sends the password with every editor request.

## 10. Known limits

- **LAN only, plain HTTP.** No HTTPS, no encryption. Never port-forward or tunnel it.
- **One request at a time.** Fine for a family; a second visitor waits a moment.
- **RAM:** about 264 KB on the RP2040. Pages are streamed, and posts are capped at 8 KB each and 50 posts total.
- **Basic-auth password** is a simple lock, not real security. Anyone on the home Wi-Fi who knows it can edit.
- **Dates** need the NTP time sync (outgoing request to an internet time server).
- **No images or file uploads.** Text only.
- **Flash wear:** saves write to flash. That's fine for normal blogging, but don't script thousands of saves.

## 11. Tests run on a computer

`tests/test_blog.py` covers the request parser, form decoding (including UTF-8, `+` and broken `%` escapes), the markup, HTML escaping, post storage (create/read/update/delete, index rebuild, id reuse), editor password rejection and the routes, the US Eastern daylight-saving rules, plus themes (loading, saving, falling back to Sunny for a missing or damaged `settings.json` or an unknown theme, and sending only the active theme), the theme picker password check, and the escaping of an apostrophe in the blog title.

```bash
# from this folder (pico-kids-blog)
python3 tests/test_blog.py
```

The real Wi-Fi chip, the LED, mDNS, NTP and the flash filesystem on the Pico can only be checked on the board itself.

## 12. Themes

The default title is **My Blog** (`BLOG_TITLE` in `secrets.py` overrides it). There are six color themes. The theme is the same for every page, public and editor.

| Theme | Look |
| --- | --- |
| **Sunny** (default) | The original warm cream background with a pink main button. |
| **Ocean** | Pale blue background, teal and blue buttons and badges. |
| **Forest** | Pale green background with green buttons. |
| **Galaxy** | Dark purple background with light text and a gold main button. |
| **Candy** | Pastel pink background with mint accents. |
| **Rainbow** | White-pink background with a soft rainbow gradient in the header. |

Every theme keeps body text and button text at a contrast of at least 4.5:1 (WCAG AA). Only the active theme's color variables are sent with each page, so the extra themes barely add to the page size.

### Pick a theme in the editor (no code)

1. Open the blog and go to **My posts** (or add `/editor` to the address). The browser asks for the editor password.
2. Tap the **Theme: …** button under "Write a new post", or **Theme** in the top menu.
3. On **Pick a theme**, tap the swatch card of the theme you want. The current theme has a thick border and a ✓.
4. The page reloads with the new colors. Every visitor sees it until someone picks another one.

The choice is saved in `/settings.json` on the Pico's flash, so it stays after a restart or power cut. It is written safely (a temporary file, then renamed), like the posts. If that file is missing, damaged, or names a theme that doesn't exist, the blog uses **Sunny**. Copying a new `blog.py` does not remove the saved theme or the posts.

### Add or tweak a theme in blog.py

Themes are in `blog.py`, in the section that starts with `# Themes`. Each theme is one entry in `THEMES`:

```python
("ocean", "Ocean",
 ":root{--bg:#e8f6fb;--ink:#0b3d66;--muted:#4a6275;--accent:#0f6f8c;...}",
 ("#e8f6fb", "#0f6f8c", "#0b6e74")),
```

- **key**: the name saved in `/settings.json`. Short, lowercase, no spaces. Don't rename a key later, or the saved choice falls back to Sunny.
- **display name**: what the picker shows.
- **CSS overrides**: a `:root{...}` block with only the variables that differ from Sunny. Leave it `""` for no overrides.
- **swatch colors**: three colors for the picker card. The first is the card's preview background (a CSS gradient works too, as in Rainbow); the other two are the dots.

Color variables:

| Variable | Used for |
| --- | --- |
| `--bg` | Page background |
| `--card` | Post and box backgrounds (white by default) |
| `--ink` | Main text |
| `--muted` | Smaller, lighter text (dates, footer) |
| `--accent` | Main buttons, brand name |
| `--btn-ink` | Text on the main buttons |
| `--accent2` | Links in the top menu and in posts |
| `--draft`, `--pub`, `--badge-ink` | Draft and Published badges and their text |
| `--header-bg` | Header background (a gradient is allowed) |
| `--line` | Line under the header, borders around posts |
| `--alt` | Secondary (`.alt`) buttons |
| `--field`, `--field-line` | Text boxes and their borders |
| `--code` | `code` background |
| `--note`, `--note-ink`, `--ok`, `--ok-ink`, `--err`, `--err-ink` | Yellow note, green success and red error boxes |
| `--danger`, `--danger-ink` | Delete button |

To add a theme, copy an existing entry, give it a new key and name, and change the colors. It shows up in the picker automatically. To change the default (used when nothing is saved), set `DEFAULT_THEME` to another key.

When picking colors, check contrast with a tool such as https://webaim.org/resources/contrastchecker/: aim for at least 4.5:1 for text against its background (main text on `--bg` and `--card`, `--btn-ink` on `--accent`, badge text on `--draft`/`--pub`).

### Push theme changes to the Pico

Plug the Pico into the Mac (posts and `/settings.json` stay on the Pico):

```bash
# from this folder (pico-kids-blog)
mpremote connect id:<PICO_SERIAL> cp blog.py :blog.py
mpremote connect id:<PICO_SERIAL> repl
```

Then press **Ctrl-C**, then **Ctrl-D**. The blog restarts and prints its IP address. Don't use `mpremote reset + repl`: the hard reset makes the Pico reconnect on USB and mpremote can lose the port (see section 8). `main.py` did not change for themes, so it doesn't need copying.

## Sources

- Pimoroni MicroPython releases: https://github.com/pimoroni/pimoroni-pico/releases/tag/v1.29.0-2
- Standard MicroPython Pico W downloads: https://micropython.org/download/RPI_PICO_W/
- mpremote (`connect id:<serial>`, `cp -r`, `edit`, `reset`): https://docs.micropython.org/en/latest/reference/mpremote.html
- Raspberry Pi: getting started with MicroPython: https://www.raspberrypi.com/documentation/microcontrollers/micropython.html
- Wi-Fi link status codes: `lib/cyw43-driver/src/cyw43.h` in MicroPython (https://github.com/micropython/micropython/blob/master/lib/cyw43-driver/src/cyw43.h) and `network.STAT_*` in https://docs.micropython.org/en/latest/library/network.WLAN.html
- Soft reset and `main.py` (Ctrl-D in the REPL vs raw REPL): https://docs.micropython.org/en/latest/reference/reset_boot.html
