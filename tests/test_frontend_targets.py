"""Native identity projection uses only trusted available registry bindings."""

import unittest
from types import SimpleNamespace

from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.frontend_targets import native_target_identities
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget


class FrontendTargetTests(unittest.TestCase):
    def test_virtual_target_uses_the_same_native_shared_identity_projection(self):
        virtual = AssistantPlaygroundTarget(
            assistant_playground_identity("installation_a"), "native_virtual", "Heart"
        )
        bindings = BoardBindings({}, frozenset())
        owner = SimpleNamespace(
            board_provisioning=SimpleNamespace(
                host=SimpleNamespace(current_bindings=lambda: bindings)
            ),
            shared_settings=SimpleNamespace(
                host=SimpleNamespace(
                    closed=False,
                    paused=False,
                    store=SimpleNamespace(context=("installation_a", "history", "collection")),
                )
            ),
            assistant_playground=lambda: virtual,
        )
        hass = SimpleNamespace(data={"vestahome_library": owner})
        self.assertEqual(native_target_identities(hass), {"native_virtual": virtual.identity})
        owner.shared_settings.host.paused = True
        self.assertEqual(native_target_identities(hass), {})

    def test_foreign_installation_virtual_identity_is_not_advertised(self):
        virtual = AssistantPlaygroundTarget(
            assistant_playground_identity("different_installation"), "native_virtual", "Heart"
        )
        owner = SimpleNamespace(
            board_provisioning=SimpleNamespace(
                host=SimpleNamespace(current_bindings=lambda: BoardBindings({}, frozenset()))
            ),
            shared_settings=SimpleNamespace(
                host=SimpleNamespace(
                    closed=False,
                    paused=False,
                    store=SimpleNamespace(context=("installation_a", "history", "collection")),
                )
            ),
            assistant_playground=lambda: virtual,
        )
        self.assertEqual(
            native_target_identities(SimpleNamespace(data={"vestahome_library": owner})), {}
        )

    def test_only_available_unambiguous_bindings_are_exposed(self):
        first = "11111111-1111-4111-8111-111111111111"
        second = "22222222-2222-4222-8222-222222222222"
        bindings = BoardBindings(
            {first: "native_first", second: "native_second"}, frozenset({first})
        )
        hass = SimpleNamespace(
            data={
                "vestahome_library": SimpleNamespace(
                    board_provisioning=SimpleNamespace(
                        host=SimpleNamespace(current_bindings=lambda: bindings)
                    )
                )
            }
        )
        self.assertEqual(native_target_identities(hass), {"native_first": first})

    def test_missing_or_paused_registry_never_guesses_from_names(self):
        self.assertEqual(native_target_identities(SimpleNamespace(data={})), {})

        def paused():
            raise SharedSettingsError()

        hass = SimpleNamespace(
            data={
                "vestahome_library": SimpleNamespace(
                    board_provisioning=SimpleNamespace(
                        host=SimpleNamespace(current_bindings=paused)
                    )
                )
            }
        )
        self.assertEqual(native_target_identities(hass), {})
