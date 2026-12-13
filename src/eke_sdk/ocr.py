"""Single-core OCR facade, and conversion of results for transport."""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eke_ocr_local import OCRProvider, OCRResult

from .manager import CoreManager
from .registry import CoreRegistry


@dataclass(frozen=True)
class OCRConfig:
    """``provider`` is a registered core kind, e.g. ``tesseract`` or ``paddleocr``."""

    provider: str = "tesseract"
    language: str | None = None
    device: str = "cpu"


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
            self._manager.add(self._NAME, provider=provider, default=True)
        else:
            config = config or OCRConfig()
            options: dict[str, Any] = {"device": config.device}
            if config.language is not None:
                options["language"] = config.language
            self._manager.add(self._NAME, config.provider, options=options, default=True)

    def recognize(self, image: str | Path) -> OCRResult:
        """Recognize a local image and return the provider-independent result."""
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
