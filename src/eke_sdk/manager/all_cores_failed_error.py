"""Error raised when every core in a routing chain failed."""
from collections.abc import Mapping

from eke_ocr_local import OCRError


class AllCoresFailedError(OCRError):
    """Every core in the routing chain failed; ``errors`` maps core name to its error."""

    def __init__(self, errors: Mapping[str, BaseException]):
        self.errors = dict(errors)
        detail = "; ".join(f"{name}: {error}" for name, error in self.errors.items())
        super().__init__(f"All OCR cores failed ({detail})")
