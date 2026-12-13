"""A registered kind of OCR core: how to build a provider and check its runtime."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from eke_ocr_local import OCRProvider

Factory = Callable[..., OCRProvider]
Check = Callable[[Mapping[str, Any]], None]


@dataclass(frozen=True)
class CoreKind:
    """A registered kind of OCR core.

    ``factory(**options)`` builds a provider. ``check(options)`` raises
    ``ProviderUnavailableError`` when the runtime is missing; it must be cheap and
    must not load models.
    """

    name: str
    factory: Factory
    check: Check | None = None
    description: str = ""
