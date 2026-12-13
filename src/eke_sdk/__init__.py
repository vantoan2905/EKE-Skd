"""Python SDK for managing OCR cores and calling them from applications and MCP servers."""
from eke_ocr_local import (
    InvalidImageError,
    OCRError,
    OCRProvider,
    OCRResult,
    ProviderUnavailableError,
    TextRegion,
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
    "OCRError", "OCRProvider", "OCRResult", "ProviderUnavailableError", "TextRegion", "UnknownProviderError",
    "default_registry", "result_to_dict",
]
