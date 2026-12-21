import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import handler  # noqa: E402

ENV = {
    "LATITUDE": "40.0",
    "LONGITUDE": "-75.0",
    "MIN_TEMP_F": "60",
    "SHELLY_HOST": "shelly.example",
    "SHELLY_DEVICE_ID": "abc123",
    "AUTH_KEY_PARAMETER": "/unused",
}


def weather_body(temp=70, precip=0, code=0):
    return json.dumps(
        {"current": {"temperature_2m": temp, "precipitation": precip, "weather_code": code}}
    ).encode()


def http_error(code, body=b"{}"):
    return urllib.error.HTTPError("https://x/?auth_key=SECRET", code, "err", {}, io.BytesIO(body))


class HandlerTest(unittest.TestCase):
    def setUp(self):
        self.commands = []
        self.weather = [weather_body()]
        self.shelly = [b""]
        for patch in (
            mock.patch.dict(os.environ, ENV),
            mock.patch.object(handler, "get_auth_key", return_value="SECRET"),
            mock.patch.object(handler.time, "sleep"),
            mock.patch.object(handler.urllib.request, "urlopen", self.urlopen),
            mock.patch("builtins.print"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def urlopen(self, request, timeout):
        if "open-meteo" in request.full_url:
            replies = self.weather
        else:
            self.assertEqual(
                request.full_url,
                "https://shelly.example/v2/devices/api/set/switch?auth_key=SECRET",
            )
            self.assertEqual(request.get_method(), "POST")
            self.commands.append(json.loads(request.data))
            replies = self.shelly
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(reply)

    def run_with(self, **weather):
        self.weather = [weather_body(**weather)]
        handler.lambda_handler({}, None)
        return self.commands[-1]["on"]

    def test_command_body(self):
        self.run_with()
        self.assertEqual(self.commands, [{"id": "abc123", "channel": 0, "on": True}])

    def test_temperature_threshold(self):
        self.assertTrue(self.run_with(temp=60))
        self.assertFalse(self.run_with(temp=59.9))

    def test_precipitation(self):
        self.assertFalse(self.run_with(precip=0.1))
        for code in (51, 61, 71, 80, 95):
            self.assertFalse(self.run_with(code=code), code)
        for code in (0, 3, 45, 48):
            self.assertTrue(self.run_with(code=code), code)

    def test_transient_weather_failure_is_retried(self):
        self.weather = [http_error(429), weather_body()]
        handler.lambda_handler({}, None)
        self.assertTrue(self.commands[-1]["on"])

    def test_weather_unavailable_turns_off_and_fails(self):
        for reply in (http_error(503), http_error(400), b"{}", weather_body(temp=None), b"<html>"):
            self.commands.clear()
            self.weather = [reply]
            with self.assertRaises(handler.RequestFailed):
                handler.lambda_handler({}, None)
            self.assertEqual([c["on"] for c in self.commands], [False])

    def test_offline_plug_fails_without_retry_or_leaking_key(self):
        self.shelly = [http_error(400, b'{"error":"DEVICE_OFFLINE"}')]
        with self.assertRaises(handler.RequestFailed) as caught:
            handler.lambda_handler({}, None)
        self.assertIn("DEVICE_OFFLINE", str(caught.exception))
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertEqual(len(self.commands), 1)


if __name__ == "__main__":
    unittest.main()
