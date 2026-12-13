"""Configuration of one named OCR core."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from .config_error import ConfigError


@dataclass(frozen=True)
class CoreSpec:
    """One named core: its kind (e.g. ``tesseract``) and the options its factory receives."""

    name: str
    kind: str
    options: Mapping[str, Any] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.name or not self.kind:
            raise ConfigError("A core needs a nonempty name and kind")
        object.__setattr__(self, "options", MappingProxyType(dict(self.options)))
