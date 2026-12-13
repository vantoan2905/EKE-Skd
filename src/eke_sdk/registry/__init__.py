"""Registry of OCR core kinds: how to build a provider and how to check its runtime."""
from .core_kind import Check, CoreKind, Factory
from .core_registry import ENTRY_POINT_GROUP, CoreRegistry
from .unknown_provider_error import UnknownProviderError

default_registry = CoreRegistry()

__all__ = ["Check", "CoreKind", "CoreRegistry", "ENTRY_POINT_GROUP", "Factory", "UnknownProviderError",
           "default_registry"]
