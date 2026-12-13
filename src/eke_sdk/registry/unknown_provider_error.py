"""Error raised for a core kind that is not registered."""


class UnknownProviderError(ValueError):
    """The requested OCR core kind is not registered."""
