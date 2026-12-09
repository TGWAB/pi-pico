"""CPython tests for cli/pi-sensor (no network needed).

Run: python3 tests/test_pi_sensor_cli.py
"""
import io
import os
import socket
import sys
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(os.path.dirname(HERE), "cli", "pi-sensor")

import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402

loader = importlib.machinery.SourceFileLoader("pi_sensor_cli", CLI)
spec = importlib.util.spec_from_loader("pi_sensor_cli", loader)
cli = importlib.util.module_from_spec(spec)
loader.exec_module(cli)

# Example address used when a test needs an IP. Not a real sensor.
EXAMPLE_IP = "192.168.1.51"


class Defaults(unittest.TestCase):
    def setUp(self):
        self._env = {}
        for key in ("PI_SENSOR_HOST", "PI_SENSOR_IP", "PI_SENSOR_HOST_FILE"):
            self._env[key] = os.environ.pop(key, None)
        # Ignore a developer's real pi-sensor.host, if they have one.
        os.environ["PI_SENSOR_HOST_FILE"] = os.path.join(HERE, "no-such-host-file")

    def tearDown(self):
        for key, val in self._env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def test_default_host_is_lan_dns_name(self):
        self.assertEqual(cli.DEFAULT_HOST, "pi-sensor.mykk.foo")
        self.assertEqual(cli.parse_args([]).host, "pi-sensor.mykk.foo")

    def test_env_and_host_file_override_the_default(self):
        os.environ["PI_SENSOR_HOST"] = "sensor.example"
        self.assertEqual(cli.parse_args([]).host, "sensor.example")
        del os.environ["PI_SENSOR_HOST"]
        path = os.path.join(HERE, "pi-sensor.host.test")
        with open(path, "w") as f:
            f.write("# comment\nbench.mykk.foo\n" + EXAMPLE_IP + "\n")
        try:
            os.environ["PI_SENSOR_HOST_FILE"] = path
            self.assertEqual(cli.parse_args([]).host, "bench.mykk.foo")
            self.assertEqual(cli.configured_fallback_ip(), EXAMPLE_IP)
            # A command-line host still wins.
            self.assertEqual(cli.parse_args(["other.example"]).host, "other.example")
        finally:
            os.remove(path)

    def test_ip_and_hostname_arguments(self):
        self.assertEqual(cli.parse_args([EXAMPLE_IP]).host, EXAMPLE_IP)
        self.assertEqual(cli.parse_args(["sensor.example"]).host, "sensor.example")

    def test_is_ip(self):
        self.assertTrue(cli._is_ip(EXAMPLE_IP))
        self.assertFalse(cli._is_ip("pi-sensor.mykk.foo"))


class Errors(unittest.TestCase):
    def setUp(self):
        self._env = {}
        for key in ("PI_SENSOR_HOST", "PI_SENSOR_IP", "PI_SENSOR_HOST_FILE"):
            self._env[key] = os.environ.pop(key, None)
        os.environ["PI_SENSOR_HOST_FILE"] = os.path.join(HERE, "no-such-host-file")

    def tearDown(self):
        for key, val in self._env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def run_with(self, exc, argv):
        def fake_fetch(*a, **k):
            raise exc
        orig = cli.fetch
        cli.fetch = fake_fetch
        err = io.StringIO()
        try:
            rc = cli.read_once(cli.parse_args(argv), out=io.StringIO(), err=err)
        finally:
            cli.fetch = orig
        return rc, err.getvalue()

    def test_dns_failure_wrapped_in_urlerror(self):
        os.environ["PI_SENSOR_IP"] = EXAMPLE_IP
        rc, msg = self.run_with(urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided")), [])
        self.assertEqual(rc, 1)
        self.assertIn("can't look up the name 'pi-sensor.mykk.foo'", msg)
        self.assertIn("pi-sensor " + EXAMPLE_IP, msg)

    def test_dns_failure_without_fallback_ip(self):
        rc, msg = self.run_with(socket.gaierror(-2, "Name or service not known"), [])
        self.assertEqual(rc, 1)
        self.assertIn("Try the sensor's IP address instead", msg)
        self.assertNotIn(EXAMPLE_IP, msg)

    def test_timeout_with_hostname_mentions_ip(self):
        os.environ["PI_SENSOR_IP"] = EXAMPLE_IP
        rc, msg = self.run_with(urllib.error.URLError(TimeoutError("timed out")), [])
        self.assertEqual(rc, 1)
        self.assertIn("cannot reach pi-sensor.mykk.foo:80", msg)
        self.assertIn("try the IP: pi-sensor " + EXAMPLE_IP, msg)

    def test_timeout_with_ip_no_dns_hint(self):
        rc, msg = self.run_with(urllib.error.URLError(TimeoutError("timed out")), [EXAMPLE_IP])
        self.assertEqual(rc, 1)
        self.assertIn("Is the sensor Pico powered", msg)
        self.assertNotIn("try the IP", msg)


class Output(unittest.TestCase):
    BODY = '{"id":"office","t_f":74.0,"t_c":23.3,"h":53.0,"seq":12,"age_s":23,"uptime_s":3600}'

    def test_friendly_line_unchanged(self):
        import json
        self.assertEqual(cli.format_line(json.loads(self.BODY)),
                         "[office] 74.0°F  53%  (23.3°C)  (23s ago)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
