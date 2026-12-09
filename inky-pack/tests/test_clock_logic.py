"""CPython unit tests for the pure logic in clock.py.

Run:  python3 tests/test_clock_logic.py
Stubs the Pico-only modules (machine, picographics). Font widths come from
pimoroni-pico v1.29.0-2 libraries/bitmap_fonts/font8_data.cpp (tests/font8_widths.txt).
"""
import ast
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.modules["machine"] = types.ModuleType("machine")
pg = types.ModuleType("picographics")
pg.DISPLAY_INKY_PACK = 0
pg.PicoGraphics = object
sys.modules["picographics"] = pg

import clock  # noqa: E402

WIDTHS = ast.literal_eval(open(os.path.join(HERE, "font8_widths.txt")).read())
assert len(WIDTHS) == 105


def measure(text, scale, spacing=1):
    """Model of bitmap::measure_text for font8 (no trailing spacing)."""
    raw = text.encode("utf-8")
    total = 0
    i = 0
    page194 = False
    n = 0
    while i < len(raw):
        c = raw[i]
        i += 1
        if c == 194:
            page194 = True
            continue
        if c == 195:
            continue
        if c > 127:
            # only the degree sign (c2 b0 -> '\x88') is needed here
            assert page194 and c == 0xB0, hex(c)
            idx = 0x88
        else:
            idx = c
        page194 = False
        total += WIDTHS[idx - 32] * scale + spacing * scale
        n += 1
    return total - spacing * scale if n else 0


class Tests(unittest.TestCase):
    def test_degree_is_3px_wide(self):
        self.assertEqual(measure("\u00b0", 1), 3)

    def test_measure_matches_known(self):
        self.assertEqual(measure("Example Name", 2), 118)
        self.assertEqual(measure("TechGuyWithABeard", 2), 170)

    def test_format_temp(self):
        self.assertEqual(clock.format_temp(70.54), "70.5\u00b0F")
        self.assertEqual(clock.format_temp(70.54, 0), "71\u00b0F")
        self.assertEqual(clock.format_temp(None), "--\u00b0F")
        self.assertEqual(clock.format_temp(-0.04), "0.0\u00b0F")
        self.assertEqual(clock.format_temp(-5.25), "-5.2\u00b0F" if round(-5.25, 1) == -5.2 else "-5.3\u00b0F")

    def test_format_hum(self):
        self.assertEqual(clock.format_hum(38.2), "38%")
        self.assertEqual(clock.format_hum(38.6), "39%")
        self.assertEqual(clock.format_hum(None), "--%")

    def test_parse_reading(self):
        pkt = b'{"id":"office","t_f":70.5,"t_c":21.4,"h":38.2,"seq":7}'
        self.assertEqual(clock.parse_reading(pkt), ("office", 70.5, 38.2, 7))
        self.assertEqual(clock.parse_reading(pkt, "office")[0], "office")
        self.assertIsNone(clock.parse_reading(pkt, "garage"))
        self.assertIsNone(clock.parse_reading(b"not json"))
        self.assertIsNone(clock.parse_reading(b'{"t_f":70}'))
        self.assertIsNone(clock.parse_reading(b'{"t_f":500,"h":10}'))
        self.assertIsNone(clock.parse_reading(b'{"t_f":70,"h":120}'))
        self.assertIsNone(clock.parse_reading(b"\xff\xfe"))

    def test_stale(self):
        lim = 300000
        self.assertFalse(clock.reading_is_stale(0, lim))
        self.assertFalse(clock.reading_is_stale(299999, lim))
        self.assertTrue(clock.reading_is_stale(300000, lim))
        self.assertTrue(clock.reading_is_stale(-5, lim))

    def test_should_redraw(self):
        f = clock.should_redraw
        self.assertTrue(f(True, False, 0, 60000))
        self.assertTrue(f(True, True, 0, 60000))
        self.assertFalse(f(False, False, 999999, 60000))
        self.assertFalse(f(False, True, 59999, 60000))
        self.assertTrue(f(False, True, 60000, 60000))

    def test_footer_layout_scale2_fits(self):
        cfg = clock.footer_layout(
            measure, 296, clock.FOOTER_MARGIN, clock.FOOTER_MIN_GAP,
            clock.NAME, clock.BRAND, "-99.9\u00b0F", "100%", 2)
        self.assertEqual(cfg["scale"], 2)
        self.assertEqual(cfg["left_x"], 6)
        self.assertEqual(cfg["right_edge"], 290)

    def test_footer_no_overlap_all_cases(self):
        cfg = clock.footer_layout(
            measure, 296, clock.FOOTER_MARGIN, clock.FOOTER_MIN_GAP,
            clock.NAME, clock.BRAND, "-99.9\u00b0F", "100%", 2)
        s = cfg["scale"]
        temps = [clock.format_temp(None)] + [clock.format_temp(t / 10.0) for t in (-999, -50, 0, 705, 1000, 1760)]
        hums = [clock.format_hum(None), clock.format_hum(0), clock.format_hum(38), clock.format_hum(100)]
        for row, texts, left in ((0, temps, clock.NAME), (1, hums, clock.BRAND)):
            lw = measure(left, s)
            for t in texts:
                x = cfg["right_edge"] - measure(t, s)
                self.assertGreaterEqual(x, cfg["left_x"] + lw + clock.FOOTER_MIN_GAP, (t, x))
                self.assertLessEqual(cfg["right_edge"], 296)
        # Vertical: 94..110 and 112..128 at scale 2
        self.assertLessEqual(clock.BRAND_Y + 8 * s, 128)
        self.assertLessEqual(clock.NAME_Y + 8 * s, clock.BRAND_Y)

    def test_footer_layout_steps_down(self):
        # A long brand, not the short default, is what forces scale 1.
        cfg = clock.footer_layout(
            measure, 200, 6, 12, "Your Name", "TechGuyWithABeard", "70.5\u00b0F", "38%", 2)
        self.assertEqual(cfg["scale"], 1)

    def test_example_positions(self):
        s = 2
        edge = 290
        self.assertEqual(edge - measure("70.5\u00b0F", s), 238)
        self.assertEqual(edge - measure("38%", s), 262)


if __name__ == "__main__":
    unittest.main(verbosity=2)
