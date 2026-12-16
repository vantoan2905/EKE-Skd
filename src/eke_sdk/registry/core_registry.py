"""Thread-safe registry of OCR core kinds, extensible through entry points."""
from collections.abc import Mapping
from functools import partial
from importlib.metadata import entry_points
from threading import Lock
from typing import Any

from eke_ocr_core import OCRProvider

from .builtins import BUILTIN_KINDS, create_core
from .core_kind import CoreKind
from .unknown_provider_error import UnknownProviderError

ENTRY_POINT_GROUP = "eke_sdk.cores"


class CoreRegistry:
    """Maps a core kind name to its factory. Thread-safe.

    Third-party packages can add kinds without code changes here by declaring an
    entry point in the ``eke_sdk.cores`` group whose object is a ``CoreKind``.
    """

    def __init__(self, *, builtins: bool = True, load_entry_points: bool = True):
        self._kinds: dict[str, CoreKind] = {}
        self._lock = Lock()
        self._entry_points_pending = load_entry_points
        if builtins:
            for kind in BUILTIN_KINDS:
                self.register(kind)

    def register(self, kind: CoreKind, *, replace: bool = False) -> None:
        with self._lock:
            if kind.name in self._kinds and not replace:
                raise ValueError(f"Core kind already registered: {kind.name}")
            self._kinds[kind.name] = kind

    def unregister(self, name: str) -> None:
        with self._lock:
            self._kinds.pop(name, None)

    def get(self, name: str) -> CoreKind:
        self._load_entry_points()
        with self._lock:
            try:
                return self._kinds[name]
            except KeyError:
                raise UnknownProviderError(f"Unknown OCR provider: {name}") from None

    def names(self) -> list[str]:
        self._load_entry_points()
        with self._lock:
            return sorted(self._kinds)

    def create(self, name: str, options: Mapping[str, Any] | None = None) -> OCRProvider:
        provider = self.get(name).factory(**dict(options or {}))
        if not isinstance(provider, OCRProvider):
            raise TypeError(f"Factory for {name!r} did not return an OCRProvider")
        return provider

    def check(self, name: str, options: Mapping[str, Any] | None = None) -> None:
        kind = self.get(name)
        if kind.check is not None:
            kind.check(dict(options or {}))

    def _load_entry_points(self) -> None:
        with self._lock:
            if not self._entry_points_pending:
                return
            self._entry_points_pending = False
        for point in entry_points(group=ENTRY_POINT_GROUP):
            kind = point.load()
            if not isinstance(kind, CoreKind):
                raise TypeError(f"Entry point {point.name!r} must be a CoreKind")
            with self._lock:
                self._kinds.setdefault(kind.name, kind)
        for point in entry_points(group="eke_ocr_core.providers"):
            kind = CoreKind(point.name, partial(create_core, point.name), description="EKE-Core provider")
            with self._lock:
                self._kinds.setdefault(kind.name, kind)
