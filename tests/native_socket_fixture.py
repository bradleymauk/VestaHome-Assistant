"""Exercise native routes together, substituting only HA registration and state constants."""

import sys
from importlib import import_module
from types import SimpleNamespace as NS
from unittest.mock import patch


def native_socket(loaded=None):
    def passthrough(arg):
        return arg

    api = NS(
        websocket_command=lambda _: passthrough,
        require_admin=passthrough,
        async_response=passthrough,
    )
    with patch.dict(
        sys.modules,
        {
            "probatio": NS(Required=passthrough, Optional=passthrough),
            "homeassistant.components": NS(websocket_api=api),
            "homeassistant.config_entries": NS(ConfigEntryState=NS(LOADED=loaded)),
            "homeassistant.core": NS(callback=passthrough),
        },
    ):
        return import_module("custom_components.vestahome.websocket")
