"""Configuration of the single-core OCR facade."""
from dataclasses import dataclass


@dataclass(frozen=True)
class OCRConfig:
    """``provider`` is a registered core kind, e.g. ``tesseract`` or ``paddleocr``."""

    provider: str = "tesseract"
    language: str | None = None
    device: str = "cpu"
