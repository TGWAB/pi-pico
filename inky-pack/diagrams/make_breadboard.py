#!/usr/bin/env python3
"""Breadboard wiring diagram: Pico 2 W (USB left, cols 1-20, rows c/h) + DHT22 module
(row b, cols 30-32) + 3 jumpers. Drawn with Pillow."""
from PIL import Image, ImageDraw, ImageFont

S = 3
W, H = 1800, 1800
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, int(size * S))

img = Image.new("RGB", (W * S, H * S), "white")
d = ImageDraw.Draw(img)
def SC(*v): return tuple(x * S for x in v)
def rect(x0, y0, x1, y1, **kw): d.rectangle(SC(x0, y0, x1, y1), **kw)
def rrect(x0, y0, x1, y1, r, **kw): d.rounded_rectangle(SC(x0, y0, x1, y1), radius=r * S, **kw)
def ellipse(x0, y0, x1, y1, **kw): d.ellipse(SC(x0, y0, x1, y1), **kw)
def line(pts, fill, width): d.line([SC(x, y) for x, y in pts], fill=fill, width=int(width * S), joint="curve")
def text(x, y, s, f, fill="black", anchor="mm"): d.text(SC(x, y), s, font=f, fill=fill, anchor=anchor)
def textw(s, f): return d.textlength(s, font=f) / S

def rtext(cx, cy, s, f, fill, angle=90):
    """Rotated text centred at (cx, cy). angle=90 reads bottom->top."""
    tmp = Image.new("RGBA", (int(textw(s, f) * S) + 12, int(f.size * 1.5) + 12), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((tmp.width / 2, tmp.height / 2), s, font=f, fill=fill, anchor="mm")
    tmp = tmp.rotate(angle, expand=True)
    img.paste(tmp, (int(cx * S - tmp.width / 2), int(cy * S - tmp.height / 2)), tmp)

# ---------------- colours ----------------
RED = "#E02020"
BLACK = "#111111"
YELLOW = "#F2C200"
PCB = "#0B6B33"
HILITE = "#FFD400"

# ---------------- geometry ----------------
PITCH = 40                      # hole pitch
NCOL = 36
X1 = 250                    # x of column 1
def cx(c): return X1 + (c - 1) * PITCH
ROW_Y = {"a": 740, "b": 780, "c": 820, "d": 860, "e": 900,
         "f": 1020, "g": 1060, "h": 1100, "i": 1140, "j": 1180}
def ry(r): return ROW_Y[r]

BB_X0, BB_X1 = 110, cx(NCOL) + 62          # breadboard outline
BB_Y0, BB_Y1 = 700, 1220

TOP_PINS = {  # row c : col -> (pin, name)
    1: (40, "VBUS"), 2: (39, "VSYS"), 3: (38, "GND"), 4: (37, "3V3_EN"), 5: (36, "3V3(OUT)"),
    6: (35, "ADC_VREF"), 7: (34, "GP28"), 8: (33, "GND"), 9: (32, "GP27"), 10: (31, "GP26"),
    11: (30, "RUN"), 12: (29, "GP22"), 13: (28, "GND"), 14: (27, "GP21"), 15: (26, "GP20"),
    16: (25, "GP19"), 17: (24, "GP18"), 18: (23, "GND"), 19: (22, "GP17"), 20: (21, "GP16")}
BOT_PINS = {  # row h : col -> (pin, name)
    1: (1, "GP0"), 2: (2, "GP1"), 3: (3, "GND"), 4: (4, "GP2"), 5: (5, "GP3"),
    6: (6, "GP4"), 7: (7, "GP5"), 8: (8, "GND"), 9: (9, "GP6"), 10: (10, "GP7"),
    11: (11, "GP8"), 12: (12, "GP9"), 13: (13, "GND"), 14: (14, "GP10"), 15: (15, "GP11"),
    16: (16, "GP12"), 17: (17, "GP13"), 18: (18, "GND"), 19: (19, "GP14"), 20: (20, "GP15")}



def halo_text(x, y, s_, f, fill="#222222", anchor="mm", halo="white", sw=4):
    d.text(SC(x, y), s_, font=f, fill=fill, anchor=anchor, stroke_width=int(sw * S), stroke_fill=halo)

# ---------------- title ----------------
text(W / 2, 46, "Pico 2 W + DHT22 Sensor  –  Breadboard Wiring", font(52), "#111111")
text(30, 100, "Top view. Pico lies components-up, USB pointing LEFT,\nacross the centre gap (rows c and h, columns 1–20).",
     font(27, False), "#333333", anchor="lm")

# ---------------- breadboard ----------------
rrect(BB_X0, BB_Y0, BB_X1, BB_Y1, 14, fill="#F4F1E8", outline="#9C968A", width=3 * S)
rect(BB_X0 + 3, 950, BB_X1 - 3, 970, fill="#DAD5C8")
line([(BB_X0 + 3, 950), (BB_X1 - 3, 950)], fill="#BDB7A8", width=2)
line([(BB_X0 + 3, 970), (BB_X1 - 3, 970)], fill="#BDB7A8", width=2)

def hole(x, y):
    s_ = 11
    rect(x - s_, y - s_, x + s_, y + s_, fill="#2A2A2A", outline="#111111", width=1 * S)
    rect(x - s_ + 4, y - s_ + 4, x + s_ - 4, y + s_ - 4, fill="#555555")

PICO_COLS = range(1, 21)
for c in range(1, NCOL + 1):
    for r in "abcdefghij":
        if r in "ch" and c in PICO_COLS:
            continue
        if r == "b" and c in (30, 31, 32):
            continue
        hole(cx(c), ry(r))

# row letters
F_ROW = font(28)
for r in "abcdefghij":
    text(BB_X0 + 24, ry(r), r, F_ROW, "#333333")
    text(BB_X1 - 24, ry(r), r, F_ROW, "#333333")

# ---------------- Pico outline ----------------
PX0 = cx(1) - 0.6 * PITCH
PX1 = cx(20) + 0.6 * PITCH
PY0 = ry("c") - 0.63 * PITCH
PY1 = ry("h") + 0.63 * PITCH
mid_y = (PY0 + PY1) / 2
rrect(PX0 - 80, mid_y - 52, PX0 + 10, mid_y + 52, 8, fill="#C9CDD1", outline="#7D8388", width=3 * S)
rect(PX0 - 80, mid_y - 36, PX0 - 64, mid_y + 36, fill="#9AA0A6")
text(PX0 - 32, mid_y, "USB", font(24), "#222222")

rrect(PX0, PY0, PX1, PY1, 10, fill=PCB, outline="#064D24", width=4 * S)

for hy in (PY0 + 40, PY1 - 40):
    ellipse(cx(1) - 36 - 13, hy - 13, cx(1) - 36 + 13, hy + 13, fill="#E9C64A", outline="#A98A1E", width=2 * S)
    ellipse(cx(1) - 36 - 7, hy - 7, cx(1) - 36 + 7, hy + 7, fill="white")
# BOOTSEL button (USB end, centre strip)
bs_x = (cx(2) + cx(3)) / 2
rrect(bs_x - 18, mid_y - 18, bs_x + 18, mid_y + 18, 4, fill="#E8E8E8", outline="#9A9A9A", width=2 * S)
ellipse(bs_x - 10, mid_y - 10, bs_x + 10, mid_y + 10, fill="white", outline="#9A9A9A", width=2 * S)
# wireless module can
rect(cx(16) - 70, mid_y - 22, cx(18) + 70, mid_y + 22, fill="#D5D7DA", outline="#8C9096", width=2 * S)
text((cx(7) + cx(12)) / 2, mid_y, "Raspberry Pi Pico 2 W", font(26), "white")

for c in PICO_COLS:
    for r in "ch":
        x, y = cx(c), ry(r)
        ellipse(x - 15, y - 15, x + 15, y + 15, fill="#E9C64A", outline="#A98A1E", width=2 * S)
        ellipse(x - 6, y - 6, x + 6, y + 6, fill="#3B3B3B")

# ---------------- jumper wires ----------------
def plug(x, y, colour):
    rrect(x - 13, y - 13, x + 13, y + 13, 4, fill=colour, outline="#000000", width=2 * S)

def wire(points, colour, w=11):
    line(points, "#000000", w + 5)
    line(points, colour, w)

def bez(p0, p1, p2, p3, n=60):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0]
        y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts

def poly_round(pts, r=18, n=10):
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p_prev, p, p_next = pts[i - 1], pts[i], pts[i + 1]
        def toward(a, b, dist):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = (dx * dx + dy * dy) ** 0.5
            k = min(dist, L / 2) / L
            return (a[0] + dx * k, a[1] + dy * k)
        a = toward(p, p_prev, r)
        b = toward(p, p_next, r)
        out += bez(a, p, p, b, n)
    out.append(pts[-1])
    return out

# DHT-side jumper ends are in row d (row b holds the DHT22 pins).
# RED: DHT22 + (row d, col 30) -> 3V3(OUT) (row a, col 5). Rises on col 28 (left of module).
red_s = (cx(30), ry("d"))
red_e = (cx(5), ry("a"))
red_pts = poly_round([red_s, (cx(28), ry("d")), (cx(28), 400), (cx(5), 400), red_e], r=26)
wire(red_pts, RED)

# BLACK: DHT22 − (row d, col 32) -> GND (row a, col 3). Rises on col 34 (right of module).
blk_s = (cx(32), ry("d"))
blk_e = (cx(3), ry("a"))
blk_pts = poly_round([blk_s, (cx(34), ry("d")), (cx(34), 352), (cx(3), 352), blk_e], r=26)
wire(blk_pts, BLACK)

# YELLOW: DHT22 out (row d, col 31) -> GP15 (row j, col 20). Down to row e, around right edge and below.
yel_s = (cx(31), ry("d"))
yel_e = (cx(20), ry("j"))
RX = BB_X1 + 44
BY = BB_Y1 + 36
yel_pts = poly_round([yel_s, (cx(31), ry("e")), (RX, ry("e")), (RX, BY), (cx(20), BY), yel_e], r=30)
wire(yel_pts, YELLOW)

for (x, y), col in [(blk_s, BLACK), (blk_e, BLACK), (red_s, RED), (red_e, RED), (yel_s, YELLOW), (yel_e, YELLOW)]:
    plug(x, y, col)

# ---------------- DHT22 module (plugs into row b, cols 30-32) ----------------
M_X0, M_X1 = cx(30) - 52, cx(32) + 52
M_Y0, M_Y1 = 440, 612
for c in (30, 31, 32):
    rect(cx(c) - 6, M_Y1 - 4, cx(c) + 6, ry("b") + 8, fill="#B8BCC0", outline="#6C7075", width=2 * S)
rrect(M_X0, M_Y0, M_X1, M_Y1, 8, fill="#1F4FA8", outline="#12306A", width=3 * S)
S_X0, S_X1 = M_X0 + 22, M_X1 - 22
S_Y0, S_Y1 = M_Y0 + 12, M_Y0 + 118
rrect(S_X0, S_Y0, S_X1, S_Y1, 6, fill="#F2F2EE", outline="#9C9C96", width=2 * S)
for k in range(4):
    yy = S_Y0 + 14 + k * 24
    rect(S_X0 + 16, yy, S_X1 - 16, yy + 10, fill="#CFCFC8")
F_MOD = font(28)
for c, s_ in [(30, "+"), (31, "out"), (32, "−")]:
    text(cx(c), M_Y1 - 24, s_, F_MOD, "white")
text(cx(31), 262, "DHT22 module", font(30), "#12306A")
text(cx(31), 298, "(sensor facing you)", font(25, False), "#12306A")

for c in (30, 31, 32):
    x, y = cx(c), ry("b")
    rect(x - 11, y - 11, x + 11, y + 11, fill="#C8CCD0", outline="#555555", width=2 * S)


# ---------------- pin-name labels for the three used Pico pins ----------------
F_LAB = font(21)
def pin_label(c, row, lines, colour, above):
    """Rotated label on the Pico next to the header pin in (row, c)."""
    x = cx(c)
    txt = "  ".join(lines)
    L = textw(txt, F_LAB)
    wdt = F_LAB.size / S + 14
    if above:   # top header, row c: label goes downward into the Pico
        y0 = ry(row) + 22
        y1 = y0 + L + 16
    else:       # bottom header, row h: label goes upward into the Pico
        y1 = ry(row) - 22
        y0 = y1 - L - 16
    rrect(x - wdt / 2 - 5, y0 - 5, x + wdt / 2 + 5, y1 + 5, 10, fill="#FFFFFF", outline=colour, width=5 * S)
    rrect(x - wdt / 2, y0, x + wdt / 2, y1, 6, fill=HILITE)
    rtext(x, (y0 + y1) / 2, txt, F_LAB, "black", angle=-90)

pin_label(3, "c", ["GND", "pin 38"], BLACK, True)
pin_label(5, "c", ["3V3(OUT)", "pin 36"], RED, True)
pin_label(20, "h", ["GP15", "pin 20"], "#B8900A", False)

# highlight rings on the used Pico pins
for c, r, col in [(3, "c", BLACK), (5, "c", RED), (20, "h", "#B8900A")]:
    x, y = cx(c), ry(r)
    ellipse(x - 21, y - 21, x + 21, y + 21, outline=col, width=5 * S)

# ---------------- column numbers ----------------
F_COL = font(22)
for c in range(1, NCOL + 1):
    halo_text(cx(c), BB_Y0 + 19, str(c), F_COL)
    halo_text(cx(c), BB_Y1 - 19, str(c), F_COL)


# ---------------- legend ----------------
LG_Y0 = BB_Y1 + 80
rrect(40, LG_Y0, 1130, LG_Y0 + 330, 14, fill="white", outline="#333333", width=3 * S)
text(70, LG_Y0 + 40, "Jumper wires", font(34), "#111111", anchor="lm")
rows = [
    (RED, "RED", "DHT22  +   →   Pico 3V3(OUT), pin 36", "(DHT end: row d, col 30   ·   Pico end: row a, col 5)"),
    (BLACK, "BLACK", "DHT22  −   →   Pico GND, pin 38", "(DHT end: row d, col 32   ·   Pico end: row a, col 3)"),
    (YELLOW, "YELLOW", "DHT22  out   →   Pico GP15, pin 20", "(DHT end: row d, col 31   ·   Pico end: row j, col 20)"),
]
yy = LG_Y0 + 105
for col, name, desc, ends in rows:
    line([(70, yy), (170, yy)], "#000000", 20)
    line([(70, yy), (170, yy)], col, 14)
    text(190, yy, name, font(28), "#111111", anchor="lm")
    text(340, yy, desc, font(28), "#111111", anchor="lm")
    text(340, yy + 32, ends, font(21, False), "#444444", anchor="lm")
    yy += 78

# warning note
NX0, NX1 = 1170, 1760
rrect(NX0, LG_Y0, NX1, LG_Y0 + 330, 14, fill="#FFF4D6", outline="#C0392B", width=5 * S)
text((NX0 + NX1) / 2, LG_Y0 + 60, "Don't swap + and −", font(40), "#C0392B")
notes = [
    "DHT22 pins go into row b:",
    "col 30 = + ,  col 31 = out ,  col 32 = −",
    "The 5 holes in one column on the",
    "same half (a–e or f–j) are connected.",
    "The centre gap separates the halves.",
]
ny = LG_Y0 + 125
for n_ in notes:
    text((NX0 + NX1) / 2, ny, n_, font(25, n_.startswith("DHT22")), "#222222")
    ny += 38

# row letters redrawn on top (halo keeps them readable where a wire passes)
for r in "abcdefghij":
    halo_text(BB_X0 + 24, ry(r), r, F_ROW, "#222222", sw=4)
    halo_text(BB_X1 - 24, ry(r), r, F_ROW, "#222222", sw=4)

img = img.resize((W, H), Image.LANCZOS)
img.save("/workspace/pi-projects/inky-pack/diagrams/sensor-breadboard-wiring.png")
print(img.size, "BB", BB_X0, BB_X1, "PX0", PX0, "cx36", cx(36))
