"""Single-core OCR facade over CoreManager."""
from pathlib import Path
from typing import Any

from eke_ocr_core import OCRCore, OCRProvider, OCRResult

from ..manager import CoreManager
from ..registry import CoreRegistry
from .ocr_config import OCRConfig


class OCR:
    """Use one built-in core or an injected provider implementing OCRProvider.

    For several cores, routing and fallback use ``CoreManager``. Calls on one
    instance are serialized because OCR engines may not be thread-safe.
    """

    _NAME = "default"

    def __init__(self, config: OCRConfig | None = None, *, provider: OCRProvider | None = None,
                 registry: CoreRegistry | None = None):
        if config is not None and provider is not None:
            raise ValueError("Pass either config or provider, not both")
        self._manager = CoreManager(registry=registry)
        if provider is not None:
            self._manager.add(self._NAME, provider=OCRCore(provider=provider), default=True)
        else:
            config = config or OCRConfig()
            options: dict[str, Any] = {**config.options, "device": config.device}
            if config.language is not None:
                options["language"] = config.language
            self._manager.add(self._NAME, config.provider, options=options, default=True)

    def recognize(self, image: str | Path) -> OCRResult:
        """Recognize a local image or PDF and return the provider-independent result."""
        return self._manager.recognize(image, fallback=False)

    async def recognize_async(self, image: str | Path) -> OCRResult:
        """Run blocking OCR in a worker thread for an async MCP tool handler."""
        return await self._manager.recognize_async(image, fallback=False)

    def close(self) -> None:
        self._manager.close()

    def __enter__(self) -> "OCR":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
