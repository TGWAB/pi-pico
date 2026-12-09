# Copy this file to secrets.py (gitignored), fill it in, and copy secrets.py
# onto each Pico. The clock and the sensor can share one file; each program
# only reads the settings it uses. Do not commit secrets.py.

# Wi-Fi for both boards. The Pico W / Pico 2 W only join 2.4 GHz networks.
WIFI_SSID = "your-wifi-name"
WIFI_PASSWORD = "your-wifi-password"

# Clock badge (display Pico). Optional. Leave these or set your own.
# SITE "" hides the third line.
NAME = "Your Name"
BRAND = "Your Brand"
SITE = ""

# Sensor Pico: where to send temperature readings (UDP port 5005).
# "255.255.255.255" broadcasts to the whole Wi-Fi network.
# If your access point drops broadcasts, replace it with the badge's IP
# (the address clock.py prints as "wifi: connected ...").
# Example only, if you need unicast: SEND_TO = "192.168.1.50"
SEND_TO = "255.255.255.255"
