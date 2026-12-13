"""Declarative configuration for a set of named OCR cores."""
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

_RESERVED = {"kind", "enabled"}


class ConfigError(ValueError):
    """The core configuration is invalid."""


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


@dataclass(frozen=True)
class ManagerConfig:
    """Cores, the default core, and the order to try when a core fails.

    An empty ``fallback`` means only the requested core is tried.
    """

    cores: tuple[CoreSpec, ...] = ()
    default: str | None = None
    fallback: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        names = [core.name for core in self.cores]
        duplicates = {name for name in names if names.count(name) > 1}
        if duplicates:
            raise ConfigError(f"Duplicate core names: {sorted(duplicates)}")
        enabled = {core.name for core in self.cores if core.enabled}
        if self.default is not None and self.default not in enabled:
            raise ConfigError(f"Default core is not an enabled core: {self.default}")
        unknown = [name for name in self.fallback if name not in enabled]
        if unknown:
            raise ConfigError(f"Fallback refers to unknown or disabled cores: {unknown}")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ManagerConfig":
        """Build from ``{"default": ..., "fallback": [...], "cores": {name: {"kind": ..., **options}}}``."""
        unexpected = set(data) - {"default", "fallback", "cores"}
        if unexpected:
            raise ConfigError(f"Unknown configuration keys: {sorted(unexpected)}")
        cores_data = data.get("cores", {})
        if not isinstance(cores_data, Mapping):
            raise ConfigError("'cores' must be a table of named cores")
        cores = []
        for name, entry in cores_data.items():
            if not isinstance(entry, Mapping) or "kind" not in entry:
                raise ConfigError(f"Core {name!r} must be a table with a 'kind'")
            enabled = entry.get("enabled", True)
            if not isinstance(enabled, bool):
                raise ConfigError(f"Core {name!r}: 'enabled' must be true or false")
            options = {key: value for key, value in entry.items() if key not in _RESERVED}
            cores.append(CoreSpec(name, str(entry["kind"]), options, enabled))
        fallback = data.get("fallback", ())
        if isinstance(fallback, str) or not all(isinstance(item, str) for item in fallback):
            raise ConfigError("'fallback' must be a list of core names")
        return cls(tuple(cores), data.get("default"), tuple(fallback))

    @classmethod
    def from_toml(cls, path: str | Path) -> "ManagerConfig":
        with open(path, "rb") as file:
            try:
                data = tomllib.load(file)
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc
        return cls.from_dict(data)
