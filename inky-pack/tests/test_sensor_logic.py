"""CPython tests for sensor.py's pure helpers. Run: python3 tests/test_sensor_logic.py"""
import json
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
m = types.ModuleType("machine")
m.Pin = object
sys.modules["machine"] = m
import sensor  # noqa: E402


class T(unittest.TestCase):
    def test_packet(self):
        p = sensor.make_packet("office", 21.4, 38.24, 12)
        self.assertEqual(p, b'{"id":"office","t_f":70.5,"t_c":21.4,"h":38.2,"seq":12}')
        self.assertEqual(json.loads(p)["seq"], 12)
        self.assertLess(len(p), 100)

    def test_conv_avg_valid(self):
        self.assertAlmostEqual(sensor.c_to_f(0), 32.0)
        self.assertAlmostEqual(sensor.c_to_f(100), 212.0)
        self.assertAlmostEqual(sensor.moving_average([20, 22]), 21)
        self.assertTrue(sensor.valid_reading(21, 50))
        self.assertFalse(sensor.valid_reading(90, 50))
        self.assertFalse(sensor.valid_reading(21, 101))


if __name__ == "__main__":
    unittest.main(verbosity=2)
