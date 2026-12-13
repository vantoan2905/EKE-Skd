"""Conversion of OCR results for transport."""
import json
from typing import Any

from eke_ocr_local import OCRResult


def result_to_dict(result: OCRResult) -> dict[str, Any]:
    """Convert an OCR result to a JSON-compatible structure for transport."""
    payload = {
        "provider": result.provider,
        "text": result.text,
        "regions": [
            {"text": region.text, "confidence": region.confidence,
             "polygon": [[x, y] for x, y in region.polygon]}
            for region in result.regions
        ],
        "metadata": dict(result.metadata),
    }
    json.dumps(payload, allow_nan=False)
    return payload
