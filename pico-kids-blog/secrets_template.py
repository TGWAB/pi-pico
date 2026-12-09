# secrets_template.py — copy to secrets.py, fill it in, save, then copy it
# to the Pico:
#
#   cp secrets_template.py secrets.py
#   # edit secrets.py and save
#   grep WIFI_SSID secrets.py        # must not still say "your-wifi-name"
#   mpremote connect id:<PICO_SERIAL> cp secrets.py :secrets.py
#
# <PICO_SERIAL> is the board id from `mpremote connect list` (the second
# column). secrets.py stays on your computer and on the Pico. Never put it
# in a blog post, a screenshot, or a commit.

# 2.4 GHz Wi-Fi network the Pico W can join.
WIFI_SSID = "your-wifi-name"

WIFI_PASSWORD = "your-wifi-password"

# Password for the blog editor (new / edit / delete posts).
# Pick something the writer can type. Anyone on the home network who knows
# it can edit the blog. It travels in plain text (no HTTPS on a Pico), so
# it is not real internet security. Keep this blog on the home network only.
EDITOR_PASSWORD = "change-me"

# Shown in the header and the browser title. Leave this, or set your own.
BLOG_TITLE = "My Blog"
