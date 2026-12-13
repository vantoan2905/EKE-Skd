"""Internal record of one managed core and its engine."""
from threading import Lock

from eke_ocr_local import OCRProvider

from ..config import CoreSpec
from .core_status import State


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
