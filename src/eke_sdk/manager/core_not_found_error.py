"""Error raised for a core name the manager does not hold."""


class CoreNotFoundError(KeyError):
    """No core with this name is managed."""
