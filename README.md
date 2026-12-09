# pi-pico

Two Raspberry Pi Pico projects in MicroPython, by Michal Ferber ([TechGuyWithABeard](https://github.com/TGWAB)).

| Folder | What it is |
| --- | --- |
| [`inky-pack/`](inky-pack/README.md) | A clock and name badge on a Pimoroni Pico Inky Pack, a Pico 2 W temperature and humidity sensor that feeds it, and the `pi-sensor` command. Draft posts for a blog series are in `inky-pack/blog/`. |
| [`pico-kids-blog/`](pico-kids-blog/README.md) | A small blog server a child can write in from a phone, with an editor password and six themes. It is for a home network only. |

## Hardware

- Raspberry Pi Pico W, for the Inky Pack clock and for the blog (the blog needs no header pins)
- Raspberry Pi Pico 2 W, for the DHT22 sensor
- [Pimoroni Pico Inky Pack](https://shop.pimoroni.com/en-us/products/pico-inky-pack), a 2.9 inch 296×128 black-and-white e-paper display with three buttons
- DHT22 / AM2302 temperature and humidity module, a breadboard, and three jumper wires
- A USB cable that carries data, for each board

Pinout and wiring drawings are in [`inky-pack/diagrams/`](inky-pack/diagrams/).

The `.uf2` firmware is not in this repo. Each project README links the Pimoroni MicroPython release it was tested with (v1.29.0-2).

## Configuration

Wi-Fi credentials and anything that depends on your network stay out of the code. Copy the example file, fill it in, and do not commit the copy.

- **inky-pack:** copy [`inky-pack/secrets_example.py`](inky-pack/secrets_example.py) to `secrets.py`. Both boards use `WIFI_SSID` and `WIFI_PASSWORD`. The badge reads `NAME`, `BRAND`, and `SITE`. The sensor reads `SEND_TO` (the badge's IP) when your network does not deliver UDP broadcasts; otherwise it broadcasts. Copy `secrets.py` onto each Pico.
- **pi-sensor command:** the default host is `pi-sensor.mykk.foo`. Pass another host, set `PI_SENSOR_HOST`, or copy [`inky-pack/cli/pi-sensor.host.example`](inky-pack/cli/pi-sensor.host.example) to `inky-pack/cli/pi-sensor.host`. `pi-badge.mykk.foo` is the matching name for the badge. Both names are LAN-only.
- **pico-kids-blog:** copy [`pico-kids-blog/secrets_template.py`](pico-kids-blog/secrets_template.py) to `secrets.py`. Set `WIFI_SSID`, `WIFI_PASSWORD`, `EDITOR_PASSWORD`, and `BLOG_TITLE` (the default title is `My Blog`).

`secrets.py` and `pi-sensor.host` are listed in [`.gitignore`](.gitignore). Each project README has the exact `mpremote` copy steps. Find a board with `mpremote connect list` and use `id:<PICO_SERIAL>` from that list. This repo does not include USB serial numbers.

## License

MIT. Copyright (c) 2026 Michal Ferber (TechGuyWithABeard). See [LICENSE](LICENSE).
