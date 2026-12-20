"""Constants for the Nussbaum Therm-Control integration."""

from datetime import timedelta

DOMAIN = "nussbaum_thermcontrol"
MANUFACTURER = "R. Nussbaum AG (Oblamatik)"

SCAN_INTERVAL = timedelta(seconds=60)
REQUEST_TIMEOUT = 10
# The base station briefly answers HTTP 500 / drops the connection every ~2 h;
# one retry after this delay bridges it instead of marking all rooms unavailable.
RETRY_DELAY_SECONDS = 5

# Allowed setpoint range reported by the controller (temperatureMin/Max)
DEFAULT_MIN_TEMP = 16.0
DEFAULT_MAX_TEMP = 30.0
TEMP_STEP = 0.5
