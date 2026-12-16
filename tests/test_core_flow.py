import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from eke_ocr_core import OCRCore
from eke_sdk import OCR, OCRConfig, OCRResult, TextRegion, result_to_dict


def test_sdk_passes_the_core_result_through_unchanged():
    result = OCRResult("marker", (TextRegion("Hóa đơn", page_id=0),), markdown="# Hóa đơn")
    with patch.object(OCRCore, "recognize", return_value=result) as recognize:
        actual = OCR().recognize("invoice.pdf")
    recognize.assert_called_once_with("invoice.pdf")
    assert actual is result
    assert actual.md == "# Hóa đơn"
    assert actual.json["regions"][0]["page_id"] == 0
    assert result_to_dict(actual) == actual.json


async def test_library_to_core_to_sdk_uses_one_image_recognition(tmp_path, monkeypatch):
    image = tmp_path / "page.png"
    image.touch()
    tsv = (
        "page_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "1\t1\t1\t1\t0\t0\t10\t5\t90\tXin\n"
        "1\t1\t1\t1\t12\t0\t10\t5\t95\tchào\n"
    )
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout=tsv))
    monkeypatch.setattr("subprocess.run", run)
    result = await OCR(OCRConfig(language="vie")).recognize_async(image)
    payload = result_to_dict(result, include_markdown=True)
    assert json.loads(json.dumps(payload, ensure_ascii=False)) == {
        "json": result.json,
        "md": "Xin chào",
    }
    assert result.json["provider"] == "tesseract"
    assert result.json["text"] == "Xin\nchào"
    assert result.json["metadata"] == {"language": "vie"}
    assert result.json["regions"][1]["confidence"] == 0.95
    run.assert_called_once()
    assert run.call_args.args[0] == ["tesseract", str(image), "stdout", "-l", "vie", "tsv"]


def test_dual_payload_excludes_binary_images_and_validates_metadata():
    result = OCRResult("marker", markdown="![](one.png)", images={"one.png": object()})
    payload = result_to_dict(result, include_markdown=True)
    assert set(payload) == {"json", "md"}
    assert payload["md"] == "![](one.png)"
    assert "images" not in payload["json"]
    with pytest.raises(ValueError):
        result_to_dict(OCRResult("fake", metadata={"value": float("nan")}), include_markdown=True)
