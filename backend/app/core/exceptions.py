"""Exceptions shared by services and mapped to safe HTTP details."""


class ModelProvidersUnavailable(RuntimeError):
    """Every configured model provider failed for one chat step.

    Raised instead of the underlying provider error so the user-facing
    message never blames a single provider when the fallback chain also
    failed.
    """
