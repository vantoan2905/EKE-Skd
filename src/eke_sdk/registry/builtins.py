"""Built-in core kinds backed by EKE-Lib-local."""
import importlib.util
import shutil
from collections.abc import Mapping
from typing import Any

from eke_ocr_local import OCRProvider, ProviderUnavailableError

from .core_kind import CoreKind


def _tesseract(**options: Any) -> OCRProvider:
    from eke_ocr_local.tesseract import TesseractProvider
    device = options.pop("device", "cpu")
    if device != "cpu":
        raise ValueError("Tesseract supports only the cpu device")
    options.setdefault("language", "eng")
    return TesseractProvider(**options)


def _check_tesseract(options: Mapping[str, Any]) -> None:
    executable = options.get("executable", "tesseract")
    if shutil.which(executable) is None:
        raise ProviderUnavailableError(f"Tesseract executable was not found: {executable}")


def _paddle(**options: Any) -> OCRProvider:
    from eke_ocr_local.paddle import PaddleOCRProvider
    options.setdefault("language", "en")
    return PaddleOCRProvider(**options)


def _check_paddle(options: Mapping[str, Any]) -> None:
    if importlib.util.find_spec("paddleocr") is None:
        raise ProviderUnavailableError("Install eke-ocr-local[paddle] to use PaddleOCR")


BUILTIN_KINDS = (
    CoreKind("tesseract", _tesseract, _check_tesseract, "Tesseract CLI (CPU)"),
    CoreKind("paddleocr", _paddle, _check_paddle, "PaddleOCR 3.x"),
)
