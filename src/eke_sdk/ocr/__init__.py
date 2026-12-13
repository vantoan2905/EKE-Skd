"""Single-core OCR facade, and conversion of results for transport."""
from .ocr import OCR
from .ocr_config import OCRConfig
from .serialization import result_to_dict

__all__ = ["OCR", "OCRConfig", "result_to_dict"]
