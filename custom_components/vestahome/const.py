"""Product/configuration constants; no credentials or native codes."""

DOMAIN = "vestahome"
CONF_PLAYGROUND = "playground"
PLAYGROUND_UNIQUE_ID = "virtual-playground"
CONF_ORIGIN = "origin"
CONF_PRODUCT = "product"
DEFAULT_ORIGIN = "http://vestaboard.local:7000"
REQUEST_TIMEOUT_SECONDS = 8
MAX_RESPONSE_BYTES = 16 * 1024
MAX_TRANSITION_INTEGER = 2**31 - 1
POLL_INTERVAL_OPTION = "poll_interval_minutes"
DEFAULT_POLL_INTERVAL_MINUTES = 30
POLL_INTERVAL_SECONDS = DEFAULT_POLL_INTERVAL_MINUTES * 60
MIN_POLL_INTERVAL_MINUTES = 5
MAX_POLL_INTERVAL_MINUTES = 180
READBACK_DELAY_SECONDS = 15


def valid_poll_interval(value):
    return type(value) is int and MIN_POLL_INTERVAL_MINUTES <= value <= MAX_POLL_INTERVAL_MINUTES


def board_poll_interval(options):
    value = options.get(POLL_INTERVAL_OPTION, DEFAULT_POLL_INTERVAL_MINUTES)
    return value if valid_poll_interval(value) else DEFAULT_POLL_INTERVAL_MINUTES
