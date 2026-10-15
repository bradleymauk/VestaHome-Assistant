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
