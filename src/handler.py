"""Turn a Shelly plug on when it is warm and dry outside, and off otherwise."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT = 8
RETRY_DELAYS = (2, 5)

# WMO codes from 51 up are all drizzle, rain, snow, showers or thunderstorms.
# Codes below that are clear, cloudy or fog.
FIRST_PRECIPITATION_CODE = 51


class RequestFailed(Exception):
    pass


def request_json(request, what):
    """Send a request, retrying transient failures. Returns parsed JSON or None.

    Errors name `what`, never the URL: the Shelly URL contains the auth key.
    """
    for delay in (*RETRY_DELAYS, None):
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
                body = response.read()
            return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as err:
            detail = err.read(500).decode("utf-8", "replace")
            failure = f"{what}: HTTP {err.code} {detail}"
            transient = err.code == 429 or err.code >= 500
        except (OSError, ValueError) as err:
            failure = f"{what}: {type(err).__name__}: {err}"
            transient = True
        if not transient or delay is None:
            raise RequestFailed(failure)
        time.sleep(delay)


def get_weather(latitude, longitude):
    query = urllib.parse.urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,precipitation,weather_code",
            "temperature_unit": "fahrenheit",
        }
    )
    data = request_json(urllib.request.Request(f"{WEATHER_URL}?{query}"), "Open-Meteo")
    try:
        current = data["current"]
        return {
            "temperature_f": float(current["temperature_2m"]),
            "precipitation_mm": float(current["precipitation"]),
            "weather_code": int(current["weather_code"]),
        }
    except (KeyError, TypeError, ValueError) as err:
        raise RequestFailed(f"Open-Meteo: unusable response: {err!r}") from err


def should_be_on(weather, min_temp_f):
    precipitating = (
        weather["precipitation_mm"] > 0
        or weather["weather_code"] >= FIRST_PRECIPITATION_CODE
    )
    return weather["temperature_f"] >= min_temp_f and not precipitating


def get_auth_key():
    import boto3  # Provided by the Lambda runtime; not needed for the tests.

    response = boto3.client("ssm").get_parameter(
        Name=os.environ["AUTH_KEY_PARAMETER"], WithDecryption=True
    )
    return response["Parameter"]["Value"].strip()


def set_plug(on):
    query = urllib.parse.urlencode({"auth_key": get_auth_key()})
    request = urllib.request.Request(
        f"https://{os.environ['SHELLY_HOST']}/v2/devices/api/set/switch?{query}",
        data=json.dumps(
            {"id": os.environ["SHELLY_DEVICE_ID"], "channel": 0, "on": on}
        ).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request_json(request, "Shelly")


def lambda_handler(event, context):
    try:
        weather = get_weather(os.environ["LATITUDE"], os.environ["LONGITUDE"])
    except RequestFailed:
        # Can't confirm it is warm and dry, so turn off. Re-raising marks the
        # run as failed, and Lambda retries it.
        set_plug(False)
        print(json.dumps({"plug_on": False, "reason": "weather unavailable"}))
        raise

    on = should_be_on(weather, float(os.environ["MIN_TEMP_F"]))
    # Sent every run, even if unchanged, so the plug recovers from missed runs.
    set_plug(on)
    result = {"plug_on": on, **weather}
    print(json.dumps(result))
    return result
