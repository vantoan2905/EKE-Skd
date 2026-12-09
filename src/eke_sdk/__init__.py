"""Public Python API for local OCR applications and MCP servers."""
from eke_ocr_local import InvalidImageError, OCRError, OCRProvider, OCRResult, ProviderUnavailableError, TextRegion

from .ocr import OCR, OCRConfig, UnknownProviderError, result_to_dict

__all__ = ["InvalidImageError", "OCR", "OCRConfig", "OCRError", "OCRProvider", "OCRResult", "ProviderUnavailableError", "TextRegion", "UnknownProviderError", "result_to_dict"]
