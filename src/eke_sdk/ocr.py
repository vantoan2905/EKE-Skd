"""Stable OCR facade usable from application code and MCP tool handlers."""
import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from eke_ocr_local import OCRProvider, OCRResult


class UnknownProviderError(ValueError):
    """The requested built-in OCR provider does not exist."""


@dataclass(frozen=True)
class OCRConfig:
    provider: Literal["tesseract", "paddleocr"] = "tesseract"
    language: str | None = None
    device: str = "cpu"


class OCR:
    """Use a built-in local provider or inject a provider implementing OCRProvider.

    Calls on one instance are serialized because OCR engines may not be thread-safe.
    """

    def __init__(self, config: OCRConfig | None = None, *, provider: OCRProvider | None = None):
        if config is not None and provider is not None:
            raise ValueError("Pass either config or provider, not both")
        self._provider = provider if provider is not None else self._create_provider(config or OCRConfig())
        if not isinstance(self._provider, OCRProvider):
            raise TypeError("provider must implement recognize(image)")
        self._lock = Lock()

    @staticmethod
    def _create_provider(config: OCRConfig) -> OCRProvider:
        if config.provider == "tesseract":
            from eke_ocr_local.tesseract import TesseractProvider
            if config.device != "cpu":
                raise ValueError("Tesseract supports only the cpu device")
            return TesseractProvider(language=config.language or "eng")
        if config.provider == "paddleocr":
            from eke_ocr_local.paddle import PaddleOCRProvider
            return PaddleOCRProvider(language=config.language or "en", device=config.device)
        raise UnknownProviderError(f"Unknown OCR provider: {config.provider}")

    def recognize(self, image: str | Path) -> OCRResult:
        """Recognize a local image and return the provider-independent result."""
        with self._lock:
            return self._provider.recognize(image)

    async def recognize_async(self, image: str | Path) -> OCRResult:
        """Run blocking OCR in a worker thread for an async MCP tool handler."""
        return await asyncio.to_thread(self.recognize, image)


def result_to_dict(result: OCRResult) -> dict[str, Any]:
    """Convert an OCR result to a JSON-compatible structure for transport."""
    payload = {
        "provider": result.provider,
        "text": result.text,
        "regions": [
            {"text": region.text, "confidence": region.confidence,
             "polygon": [[x, y] for x, y in region.polygon]}
            for region in result.regions
        ],
        "metadata": dict(result.metadata),
    }
    json.dumps(payload, allow_nan=False)
    return payload
