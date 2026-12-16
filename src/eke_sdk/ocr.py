"""Synchronous and asynchronous access to the OCR core."""
from pathlib import Path

from eke_ocr_core import (
    OCRConfig,
    OCRCore,
    OCRProvider,
    OCRResult,
    UnknownProviderError,
    result_to_dict,
)

__all__ = ["OCR", "OCRConfig", "UnknownProviderError", "result_to_dict"]


class OCR:
    """Expose the core's Markdown and JSON result to Python and MCP clients."""

    def __init__(self, config: OCRConfig | None = None, *, provider: OCRProvider | None = None):
        self._core = OCRCore(config, provider=provider)

    def recognize(self, image: str | Path) -> OCRResult:
        """Recognize a local image or PDF through the core."""
        return self._core.recognize(image)

    async def recognize_async(self, image: str | Path) -> OCRResult:
        """Run blocking OCR in a worker thread."""
        return await self._core.recognize_async(image)
