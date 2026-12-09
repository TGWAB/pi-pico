#!/usr/bin/env python3
"""Raspberry Pi Pico 2 W pinout diagram (USB at top), drawn with Pillow.
Pin names/numbers per official Raspberry Pi Pico 2 W pinout (RP-008305-DS-1)."""
from PIL import Image, ImageDraw, ImageFont

S = 2  # supersampling
W, H = 1800, 1800

REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def font(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, int(size * S))

img = Image.new("RGB", (W * S, H * S), "white")
d = ImageDraw.Draw(img)

def sc(*v):
    return tuple(x * S for x in v)

def rect(x0, y0, x1, y1, **kw):
    d.rectangle(sc(x0, y0, x1, y1), **kw)

def rrect(x0, y0, x1, y1, r, **kw):
    d.rounded_rectangle(sc(x0, y0, x1, y1), radius=r * S, **kw)

def ellipse(x0, y0, x1, y1, **kw):
    d.ellipse(sc(x0, y0, x1, y1), **kw)

def line(pts, **kw):
    d.line([sc(x, y) for x, y in pts], **{k: (v * S if k == "width" else v) for k, v in kw.items()})

def text(x, y, s, f, fill="black", anchor="mm"):
    d.text(sc(x, y), s, font=f, fill=fill, anchor=anchor)

def textw(s, f):
    return d.textlength(s, font=f) / S

# ---------- colours (close to the official Raspberry Pi pinout) ----------
C_POWER = "#E5342B"
C_POWER_TXT = "white"
C_GND = "#3A3A3A"
C_GPIO = "#79B943"
C_ADC = "#3E8E41"
C_SYS = "#F2A7B8"
C_DBG = "#F08A24"
C_VREF = "#CFE5B4"
PCB = "#0B6B33"
PCB_EDGE = "#064D24"
GOLD = "#E9C64A"
GOLD_EDGE = "#A98A1E"
HILITE = "#FFD400"
HILITE_EDGE = "#C98A00"

# ---------- pin data ----------
# left side, top (USB end) -> bottom : pins 1..20
LEFT = [
    (1, "GP0", "gpio"), (2, "GP1", "gpio"), (3, "GND", "gnd"), (4, "GP2", "gpio"),
    (5, "GP3", "gpio"), (6, "GP4", "gpio"), (7, "GP5", "gpio"), (8, "GND", "gnd"),
    (9, "GP6", "gpio"), (10, "GP7", "gpio"), (11, "GP8", "gpio"), (12, "GP9", "gpio"),
    (13, "GND", "gnd"), (14, "GP10", "gpio"), (15, "GP11", "gpio"), (16, "GP12", "gpio"),
    (17, "GP13", "gpio"), (18, "GND", "gnd"), (19, "GP14", "gpio"), (20, "GP15", "gpio"),
]
# right side, top (USB end) -> bottom : pins 40..21
RIGHT = [
    (40, "VBUS", "power"), (39, "VSYS", "power"), (38, "GND", "gnd"), (37, "3V3_EN", "sys"),
    (36, "3V3(OUT)", "power"), (35, "ADC_VREF", "vref"), (34, "GP28", "gpio"), (33, "GND", "gnd"),
    (32, "GP27", "gpio"), (31, "GP26", "gpio"), (30, "RUN", "sys"), (29, "GP22", "gpio"),
    (28, "GND", "gnd"), (27, "GP21", "gpio"), (26, "GP20", "gpio"), (25, "GP19", "gpio"),
    (24, "GP18", "gpio"), (23, "GND", "gnd"), (22, "GP17", "gpio"), (21, "GP16", "gpio"),
]
ADC_NOTE = {34: "ADC2", 33: "AGND", 32: "ADC1", 31: "ADC0"}
USED = {36: ("DHT22  +", C_POWER), 38: ("DHT22  −", "#111111"), 20: ("DHT22  out", "#E0B000")}

STYLE = {
    "power": (C_POWER, "white"),
    "gnd": (C_GND, "white"),
    "gpio": (C_GPIO, "black"),
    "sys": (C_SYS, "black"),
    "vref": (C_VREF, "black"),
}

# ---------- geometry ----------
BX0, BX1 = 680, 1120           # board left/right
BY0, BY1 = 190, 1500          # board top/bottom
PITCH = 60
Y_FIRST = 260                 # y of pin 1 / pin 40
ys = [Y_FIRST + i * PITCH for i in range(20)]

# ---------- title ----------
text(W / 2, 50, "Raspberry Pi Pico 2 W  –  Pinout", font(58), "#111111")
text(BX0 - 70, 140, "Top view,\ncomponents up,\nUSB at the top", font(30, False), "#444444", anchor="rm")
text(BX1 + 70, 140, "Same 40-pin layout\nas the Pico W", font(30, False), "#444444", anchor="lm")

# ---------- USB plug (sticks out above the board) ----------
rrect(820, 105, 980, 215, 12, fill="#C9CDD1", outline="#7D8388", width=3 * S)
rect(845, 105, 955, 124, fill="#9AA0A6")

# ---------- PCB ----------
rrect(BX0, BY0, BX1, BY1, 14, fill=PCB, outline=PCB_EDGE, width=4 * S)

# mounting holes (4 corners)
for (hx, hy) in [(BX0 + 50, BY0 + 55), (BX1 - 50, BY0 + 55), (BX0 + 50, BY1 - 55), (BX1 - 50, BY1 - 55)]:
    ellipse(hx - 26, hy - 26, hx + 26, hy + 26, fill=GOLD, outline=GOLD_EDGE, width=3 * S)
    ellipse(hx - 15, hy - 15, hx + 15, hy + 15, fill="white", outline="#BBBBBB", width=2 * S)

# BOOTSEL button
rrect(845, 330, 915, 400, 8, fill="#E8E8E8", outline="#9A9A9A", width=3 * S)
ellipse(862, 347, 898, 383, fill="white", outline="#9A9A9A", width=2 * S)
# LED
rect(800, 290, 826, 312, fill="#D8F5C8", outline="#7AA86A", width=2 * S)

# small SMD parts
for (x, y, w, h, c) in [(985, 285, 40, 30, "#1A1A1A"), (1040, 300, 26, 40, "#1A1A1A"),
                        (930, 440, 34, 22, "#C8B27A"), (975, 440, 34, 22, "#C8B27A"),
                        (1020, 435, 18, 30, "#2E6FD8")]:
    rect(x, y, x + w, y + h, fill=c)

# RP2350 chip
rrect(840, 540, 960, 660, 6, fill="#161616", outline="#000000", width=2 * S)

# wireless module (metal can)
rect(800, 800, 1000, 1060, fill="#D5D7DA", outline="#8C9096", width=3 * S)
line([(800, 850), (1000, 850)], fill="#8C9096", width=3)
line([(800, 1010), (1000, 1010)], fill="#8C9096", width=3)

# DEBUG pads
rect(860, 1150, 990, 1185, fill="#161616")
for px in (885, 925, 965):
    ellipse(px - 9, 1158, px + 9, 1176, fill=GOLD)

# board text (rotated, reads bottom -> top like the silkscreen)
def vtext(cx, cy, s, f, fill):
    tmp = Image.new("RGBA", (int(textw(s, f) * S) + 8, int(f.size * 1.4) + 8), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.text((tmp.width / 2, tmp.height / 2), s, font=f, fill=fill, anchor="mm")
    tmp = tmp.rotate(90, expand=True)
    img.paste(tmp, (int(cx * S - tmp.width / 2), int(cy * S - tmp.height / 2)), tmp)

vtext(800, 470, "BOOTSEL", font(24), "white")
vtext(BX0 + 36, 900, "Raspberry Pi Pico 2 W", font(34), "white")
text(965, 770, "DEBUG", font(20), "white")

# ---------- pin holes ----------
for i in range(20):
    y = ys[i]
    for x in (BX0 + 20, BX1 - 20):
        ellipse(x - 15, y - 15, x + 15, y + 15, fill=GOLD, outline=GOLD_EDGE, width=2 * S)
        ellipse(x - 7, y - 7, x + 7, y + 7, fill="#3B3B3B")

# ---------- labels ----------
F_NAME = font(34)
F_NUM = font(32)
LAB_H = 46
NAME_W = 200

def label_box(x0, x1, y, name, kind, pin, highlight=False):
    bg, fg = STYLE[kind]
    if highlight:
        rrect(x0 - 9, y - LAB_H / 2 - 9, x1 + 9, y + LAB_H / 2 + 9, 12, fill=HILITE, outline=HILITE_EDGE, width=4 * S)
    rrect(x0, y - LAB_H / 2, x1, y + LAB_H / 2, 6, fill=bg)
    text((x0 + x1) / 2, y + 1, name, F_NAME, fg)

def num_box(cx, y, pin, highlight=False):
    w = 58
    if highlight:
        rrect(cx - w / 2 - 8, y - LAB_H / 2 - 8, cx + w / 2 + 8, y + LAB_H / 2 + 8, 10, outline=HILITE_EDGE, width=5 * S)
    rrect(cx - w / 2, y - LAB_H / 2, cx + w / 2, y + LAB_H / 2, 6, fill="#CFCFCF")
    text(cx, y + 1, str(pin), F_NUM, "black")

for i, (pin, name, kind) in enumerate(LEFT):
    y = ys[i]
    hl = pin in USED
    # name box, number box, leader to pad
    nb_x1 = BX0 - 14
    nb_x0 = nb_x1 - 58
    nm_x1 = nb_x0 - 10
    nm_x0 = nm_x1 - NAME_W
    label_box(nm_x0, nm_x1, y, name, kind, pin, hl)
    num_box((nb_x0 + nb_x1) / 2, y, pin)
    line([(nb_x1, y), (BX0 + 4, y)], fill="#777777", width=3)
    if hl:
        # outer ring around the pad
        ellipse(BX0 + 20 - 24, y - 24, BX0 + 20 + 24, y + 24, outline=HILITE_EDGE, width=6 * S)

for i, (pin, name, kind) in enumerate(RIGHT):
    y = ys[i]
    hl = pin in USED
    nb_x0 = BX1 + 14
    nb_x1 = nb_x0 + 58
    nm_x0 = nb_x1 + 10
    nm_x1 = nm_x0 + NAME_W
    num_box((nb_x0 + nb_x1) / 2, y, pin)
    label_box(nm_x0, nm_x1, y, name, kind, pin, hl)
    line([(BX1 - 4, y), (nb_x0, y)], fill="#777777", width=3)
    if pin in ADC_NOTE:
        ax0 = nm_x1 + 10
        ax1 = ax0 + 110
        bg = C_GND if ADC_NOTE[pin] == "AGND" else C_ADC
        rrect(ax0, y - LAB_H / 2, ax1, y + LAB_H / 2, 6, fill=bg)
        text((ax0 + ax1) / 2, y + 1, ADC_NOTE[pin], font(30), "white")
    if hl:
        ellipse(BX1 - 20 - 24, y - 24, BX1 - 20 + 24, y + 24, outline=HILITE_EDGE, width=6 * S)

# ---------- callouts for used pins ----------
F_CALL = font(32)
def callout_left(y, s, colour):
    # box to the left of the left name boxes
    nm_x0 = BX0 - 14 - 58 - 10 - NAME_W
    x1 = nm_x0 - 40
    x0 = 20
    rrect(x0, y - 36, x1, y + 36, 12, fill="white", outline=colour, width=6 * S)
    text((x0 + x1) / 2, y - 12, "Sensor wire", font(22, False), "#333333")
    text((x0 + x1) / 2, y + 14, s, F_CALL, "black")
    line([(x1, y), (nm_x0 - 10, y)], fill=colour, width=6)
    d.polygon([sc(nm_x0 - 10, y - 12), sc(nm_x0 - 10, y + 12), sc(nm_x0 + 2, y)], fill=colour)

def callout_right(y, s, colour):
    nm_x1 = BX1 + 14 + 58 + 10 + NAME_W
    x0 = nm_x1 + 40
    x1 = W - 20
    rrect(x0, y - 36, x1, y + 36, 12, fill="white", outline=colour, width=6 * S)
    text((x0 + x1) / 2, y - 12, "Sensor wire", font(22, False), "#333333")
    text((x0 + x1) / 2, y + 14, s, F_CALL, "black")
    line([(nm_x1 + 10, y), (x0, y)], fill=colour, width=6)
    d.polygon([sc(nm_x1 + 10, y - 12), sc(nm_x1 + 10, y + 12), sc(nm_x1 - 2, y)], fill=colour)

callout_left(ys[19], "DHT22  out", "#D9A800")
callout_right(ys[2], "DHT22  −", "#111111")
callout_right(ys[4], "DHT22  +", C_POWER)

# ---------- debug labels at bottom (horizontal boxes) ----------
dbg_y0, dbg_y1 = BY1 + 60, BY1 + 112
dbg = [("SWCLK", C_DBG, 885, 800), ("GND", C_GND, 925, 925), ("SWDIO", C_DBG, 965, 1050)]
for (s_, bg, px, lx) in dbg:
    # pad -> down -> across -> down to label
    line([(px, 1176), (px, BY1 + 20), (lx, BY1 + 20), (lx, dbg_y0)], fill="#999999", width=2)
    w = 100
    rrect(lx - w / 2, dbg_y0, lx + w / 2, dbg_y1, 6, fill=bg)
    text(lx, (dbg_y0 + dbg_y1) / 2 + 1, s_, font(26), "white")

# ---------- legend ----------
LG_X0, LG_Y0, LG_X1, LG_Y1 = 30, 1540, 640, 1785
rect(LG_X0, LG_Y0, LG_X1, LG_Y1, fill="white", outline="#333333", width=3 * S)
items = [
    (C_POWER, "white", "Power (VBUS, VSYS, 3V3)"),
    (C_GND, "white", "Ground"),
    (C_GPIO, "black", "GPIO (GP0 – GP28)"),
    (C_SYS, "black", "System control (3V3_EN, RUN)"),
]
yy = LG_Y0 + 30
for (bg, fg, s_) in items:
    rrect(LG_X0 + 24, yy - 18, LG_X0 + 84, yy + 18, 5, fill=bg)
    text(LG_X0 + 104, yy, s_, font(28, False), "black", anchor="lm")
    yy += 46
rrect(LG_X0 + 16, yy - 24, LG_X0 + 92, yy + 24, 8, fill=HILITE, outline=HILITE_EDGE, width=3 * S)
rrect(LG_X0 + 26, yy - 15, LG_X0 + 82, yy + 15, 4, fill="#CFCFCF")
text(LG_X0 + 104, yy, "Yellow highlight = pins used\nfor the DHT22 sensor", font(28), "black", anchor="lm")

# note bottom right
text(W - 30, 1700, "Pin 33 is the analog ground (AGND).", font(26, False), "#444444", anchor="rm")
text(W - 30, 1740, "Debug pads (SWCLK / GND / SWDIO) are not used.", font(26, False), "#444444", anchor="rm")

out = img.resize((W, H), Image.LANCZOS)
out.save("/workspace/pi-projects/inky-pack/diagrams/pico2w-pinout.png")
print(out.size)
