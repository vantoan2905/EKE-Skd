"""Registry of OCR core kinds: how to build a provider and how to check its runtime."""
import importlib.util
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from threading import Lock
from typing import Any

from eke_ocr_local import OCRProvider, ProviderUnavailableError

ENTRY_POINT_GROUP = "eke_sdk.cores"

Factory = Callable[..., OCRProvider]
Check = Callable[[Mapping[str, Any]], None]


class UnknownProviderError(ValueError):
    """The requested OCR core kind is not registered."""


@dataclass(frozen=True)
class CoreKind:
    """A registered kind of OCR core.

    ``factory(**options)`` builds a provider. ``check(options)`` raises
    ``ProviderUnavailableError`` when the runtime is missing; it must be cheap and
    must not load models.
    """

    name: str
    factory: Factory
    check: Check | None = None
    description: str = ""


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
            self.register(CoreKind("tesseract", _tesseract, _check_tesseract, "Tesseract CLI (CPU)"))
            self.register(CoreKind("paddleocr", _paddle, _check_paddle, "PaddleOCR 3.x"))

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


default_registry = CoreRegistry()
