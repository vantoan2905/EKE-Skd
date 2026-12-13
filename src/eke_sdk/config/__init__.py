"""Declarative configuration for a set of named OCR cores."""
from .config_error import ConfigError
from .core_spec import CoreSpec
from .manager_config import ManagerConfig

__all__ = ["ConfigError", "CoreSpec", "ManagerConfig"]
