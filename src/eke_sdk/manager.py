"""Manage several named OCR cores: lifecycle, routing, fallback, health and usage."""
import asyncio
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from threading import Lock, RLock
from typing import Any, Literal

from eke_ocr_local import InvalidImageError, OCRError, OCRProvider, OCRResult, ProviderUnavailableError

from .config import ConfigError, CoreSpec, ManagerConfig
from .registry import CoreRegistry, default_registry

State = Literal["idle", "ready", "unavailable", "failed", "disabled"]


class CoreNotFoundError(KeyError):
    """No core with this name is managed."""


class AllCoresFailedError(OCRError):
    """Every core in the routing chain failed; ``errors`` maps core name to its error."""

    def __init__(self, errors: Mapping[str, BaseException]):
        self.errors = dict(errors)
        detail = "; ".join(f"{name}: {error}" for name, error in self.errors.items())
        super().__init__(f"All OCR cores failed ({detail})")


@dataclass(frozen=True)
class CoreStatus:
    name: str
    kind: str
    state: State
    calls: int
    failures: int
    average_seconds: float | None
    last_error: str | None


@dataclass(frozen=True)
class HealthReport:
    name: str
    kind: str
    available: bool
    detail: str | None = None


class _Core:
    """One managed core. ``lock`` serializes calls because OCR engines may not be thread-safe."""

    def __init__(self, spec: CoreSpec, provider: OCRProvider | None = None):
        self.spec = spec
        self.provider = provider
        self.injected = provider is not None
        self.lock = Lock()
        self.calls = 0
        self.failures = 0
        self.seconds = 0.0
        self.last_error: str | None = None
        self.state: State = "ready" if provider is not None else ("idle" if spec.enabled else "disabled")


class CoreManager:
    """Owns OCR core instances and routes recognition requests to them.

    Cores are created on first use and reused. Calls to the same core are
    serialized; different cores run concurrently. When a core fails, the request
    moves to the next core in the fallback chain. Invalid input is not retried
    on other cores, because every core would reject it.
    """

    def __init__(self, config: ManagerConfig | None = None, *, registry: CoreRegistry | None = None):
        self._registry = registry or default_registry
        self._cores: dict[str, _Core] = {}
        self._lock = RLock()
        self._closed = False
        config = config or ManagerConfig()
        for spec in config.cores:
            self._registry.get(spec.kind)
            self._cores[spec.name] = _Core(spec)
        self._default = config.default
        self._fallback = list(config.fallback)

    @classmethod
    def from_toml(cls, path: str | Path, *, registry: CoreRegistry | None = None) -> "CoreManager":
        return cls(ManagerConfig.from_toml(path), registry=registry)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, registry: CoreRegistry | None = None) -> "CoreManager":
        return cls(ManagerConfig.from_dict(data), registry=registry)

    # -- membership --------------------------------------------------------

    def add(self, name: str, kind: str | None = None, *, provider: OCRProvider | None = None,
            options: Mapping[str, Any] | None = None, default: bool = False) -> None:
        """Add a core built from a registered ``kind``, or an already constructed ``provider``."""
        if (kind is None) == (provider is None):
            raise ValueError("Pass exactly one of kind or provider")
        if provider is not None:
            if options:
                raise ValueError("options apply only to a kind")
            if not isinstance(provider, OCRProvider):
                raise TypeError("provider must implement recognize(image)")
            spec = CoreSpec(name, type(provider).__name__)
        else:
            self._registry.get(kind)
            spec = CoreSpec(name, kind, options or {})
        with self._lock:
            self._ensure_open()
            if name in self._cores:
                raise ValueError(f"Core already exists: {name}")
            self._cores[name] = _Core(spec, provider)
            if default:
                self._default = name

    def remove(self, name: str) -> None:
        """Stop routing to a core, wait for its running call to finish, and release it."""
        with self._lock:
            core = self._core(name)
            del self._cores[name]
            self._fallback = [item for item in self._fallback if item != name]
            if self._default == name:
                self._default = None
        with core.lock:
            self._release(core)

    def set_default(self, name: str | None) -> None:
        with self._lock:
            if name is not None:
                self._enabled_core(name)
            self._default = name

    def set_fallback(self, names: list[str]) -> None:
        with self._lock:
            for name in names:
                self._enabled_core(name)
            self._fallback = list(dict.fromkeys(names))

    def enable(self, name: str) -> None:
        with self._lock:
            core = self._core(name)
            if core.state == "disabled":
                core.state = "ready" if core.provider is not None else "idle"

    def disable(self, name: str) -> None:
        """Stop routing to a core and release its engine; the configuration is kept."""
        with self._lock:
            core = self._core(name)
            core.state = "disabled"
            self._fallback = [item for item in self._fallback if item != name]
            if self._default == name:
                self._default = None
        with core.lock:
            if not core.injected:
                self._release(core)

    def names(self) -> list[str]:
        with self._lock:
            return list(self._cores)

    @property
    def default(self) -> str | None:
        with self._lock:
            return self._default

    @property
    def fallback(self) -> list[str]:
        with self._lock:
            return list(self._fallback)

    # -- recognition -------------------------------------------------------

    def route(self, core: str | None = None, *, fallback: bool = True) -> list[str]:
        """Names of the cores a request would try, in order."""
        with self._lock:
            first = core or self._default
            if first is None:
                enabled = [name for name, item in self._cores.items() if item.state != "disabled"]
                if not enabled:
                    raise ConfigError("No enabled OCR core is configured")
                first = (self._fallback or enabled)[0]
            self._enabled_core(first)
            chain = [first]
            if fallback:
                chain += [name for name in self._fallback if name != first]
            return chain

    def recognize(self, image: str | Path, *, core: str | None = None, fallback: bool = True) -> OCRResult:
        """Recognize a local image with ``core`` (or the default), falling back on failure.

        Raises ``InvalidImageError`` for bad input, the core's own error when only one
        core was tried, and ``AllCoresFailedError`` when several cores were tried.
        """
        chain = self.route(core, fallback=fallback)
        errors: dict[str, BaseException] = {}
        for name in chain:
            with self._lock:
                self._ensure_open()
                item = self._cores.get(name)
            if item is None or item.state == "disabled":
                continue
            try:
                return self._run(item, image)
            except InvalidImageError:
                raise
            except Exception as exc:
                errors[name] = exc
        if len(errors) == 1:
            raise next(iter(errors.values()))
        if not errors:
            raise ConfigError("No enabled OCR core is available for this request")
        raise AllCoresFailedError(errors)

    async def recognize_async(self, image: str | Path, *, core: str | None = None,
                              fallback: bool = True) -> OCRResult:
        """Run blocking OCR in a worker thread, for async handlers such as MCP tools.

        Cancelling the await does not stop OCR already running in that thread.
        """
        return await asyncio.to_thread(self.recognize, image, core=core, fallback=fallback)

    def _run(self, core: _Core, image: str | Path) -> OCRResult:
        with core.lock:
            if core.state == "disabled":
                raise ProviderUnavailableError(f"Core is disabled: {core.spec.name}")
            started = time.perf_counter()
            try:
                if core.provider is None:
                    core.provider = self._registry.create(core.spec.kind, core.spec.options)
                result = core.provider.recognize(image)
            except InvalidImageError:
                raise
            except Exception as exc:
                core.calls += 1
                core.failures += 1
                core.seconds += time.perf_counter() - started
                core.last_error = f"{type(exc).__name__}: {exc}"
                core.state = "unavailable" if isinstance(exc, ProviderUnavailableError) else "failed"
                raise
            core.calls += 1
            core.seconds += time.perf_counter() - started
            core.state = "ready"
            return result

    # -- inspection --------------------------------------------------------

    def status(self) -> list[CoreStatus]:
        """Usage counters and state of every core, without loading any engine."""
        with self._lock:
            cores = list(self._cores.values())
        return [CoreStatus(core.spec.name, core.spec.kind, core.state, core.calls, core.failures,
                           core.seconds / core.calls if core.calls else None, core.last_error)
                for core in cores]

    def check(self, name: str | None = None) -> list[HealthReport]:
        """Check that each core's runtime is installed, without loading models or running OCR."""
        with self._lock:
            cores = [self._core(name)] if name else list(self._cores.values())
        reports = []
        for core in cores:
            if core.state == "disabled":
                reports.append(HealthReport(core.spec.name, core.spec.kind, False, "disabled"))
            elif core.injected:
                reports.append(HealthReport(core.spec.name, core.spec.kind, True))
            else:
                try:
                    self._registry.check(core.spec.kind, core.spec.options)
                except Exception as exc:
                    reports.append(HealthReport(core.spec.name, core.spec.kind, False, str(exc)))
                else:
                    reports.append(HealthReport(core.spec.name, core.spec.kind, True))
        return reports

    def provider(self, name: str) -> OCRProvider:
        """The engine instance of a core, created if needed."""
        core = self._core(name)
        with core.lock:
            if core.provider is None:
                core.provider = self._registry.create(core.spec.kind, core.spec.options)
                core.state = "ready"
            return core.provider

    # -- lifecycle ---------------------------------------------------------

    def close(self) -> None:
        """Release every engine. Waits for running calls; further calls raise."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            cores = list(self._cores.values())
        for core in cores:
            with core.lock:
                self._release(core)

    def __enter__(self) -> "CoreManager":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def __contains__(self, name: object) -> bool:
        with self._lock:
            return name in self._cores

    @staticmethod
    def _release(core: _Core) -> None:
        provider, core.provider = core.provider, None
        if core.state != "disabled":
            core.state = "idle"
        close = getattr(provider, "close", None)
        if callable(close):
            close()

    def _core(self, name: str) -> _Core:
        with self._lock:
            try:
                return self._cores[name]
            except KeyError:
                raise CoreNotFoundError(name) from None

    def _enabled_core(self, name: str) -> _Core:
        core = self._core(name)
        if core.state == "disabled":
            raise ConfigError(f"Core is disabled: {name}")
        return core

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("CoreManager is closed")
