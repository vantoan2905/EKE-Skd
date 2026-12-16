"""Python SDK for managing OCR cores and calling them from applications and MCP servers."""
from eke_ocr_core import (
    InvalidImageError,
    OCRError,
    OCRMode,
    OCRModeCatalog,
    OCRProvider,
    OCRResult,
    ProviderUnavailableError,
    TextRegion,
    get_ocr_modes,
)

from .config import ConfigError, CoreSpec, ManagerConfig
from .manager import (
    AllCoresFailedError,
    CoreManager,
    CoreNotFoundError,
    CoreStatus,
    HealthReport,
)
from .ocr import OCR, OCRConfig, result_to_dict
from .registry import CoreKind, CoreRegistry, UnknownProviderError, default_registry

__all__ = [
    "AllCoresFailedError", "ConfigError", "CoreKind", "CoreManager", "CoreNotFoundError", "CoreRegistry",
    "CoreSpec", "CoreStatus", "HealthReport", "InvalidImageError", "ManagerConfig", "OCR", "OCRConfig",
    "OCRError", "OCRMode", "OCRModeCatalog", "OCRProvider", "OCRResult", "ProviderUnavailableError",
    "TextRegion", "UnknownProviderError", "default_registry", "get_ocr_modes", "result_to_dict",
]
