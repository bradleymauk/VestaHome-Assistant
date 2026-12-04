"""Stable, payload-free operational failures."""


class LocalApiError(Exception):
    """A rejected Local API operation; never include upstream text or inputs."""

    code = "invalid_response"

    def __init__(self):
        super().__init__(self.code)


class InvalidAuth(LocalApiError):
    code = "invalid_auth"


class CannotConnect(LocalApiError):
    code = "cannot_connect"


class BoardTypeMismatch(LocalApiError):
    code = "board_type_mismatch"


class InvalidPublishMessage(LocalApiError):
    """A logical message cannot be encoded for the selected Local API target."""

    code = "invalid_publish_message"


class InvalidTransition(LocalApiError):
    code = "invalid_transition"


class DeliveryUncertain(LocalApiError):
    """A POST was attempted but its acknowledgement could not be admitted."""

    code = "delivery_uncertain"


class OperationBusy(LocalApiError):
    """A send is already admitted; no second POST is queued."""

    code = "operation_busy"
