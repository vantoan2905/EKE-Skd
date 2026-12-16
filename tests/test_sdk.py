import asyncio
import json
import sys
from pathlib import Path
from threading import Lock
from time import sleep

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from eke_sdk import OCR, OCRConfig, OCRError, OCRResult, TextRegion, UnknownProviderError, result_to_dict


class FakeProvider:
    def recognize(self, image):
        return OCRResult("fake", (TextRegion(str(image), 0.8, ((1, 2), (3, 4))),), {"language": "en"})


def test_injected_provider_and_serialization():
    payload = result_to_dict(OCR(provider=FakeProvider()).recognize("test.png"))
    assert json.loads(json.dumps(payload)) == {
        "provider": "fake", "text": "test.png", "markdown": "test.png", "metadata": {"language": "en"},
        "regions": [{"text": "test.png", "confidence": 0.8, "polygon": [[1, 2], [3, 4]]}],
    }


def test_configuration_and_errors():
    with pytest.raises(UnknownProviderError):
        OCR(OCRConfig(provider="unknown"))
    with pytest.raises(ValueError):
        OCR(OCRConfig(), provider=FakeProvider())
    with pytest.raises(TypeError):
        OCR(provider=object())
    class Failure:
        def recognize(self, image):
            raise OCRError("failed")
    with pytest.raises(OCRError, match="failed"):
        OCR(provider=Failure()).recognize("missing")


async def test_async_calls_are_serialized():
    class Stateful:
        active = 0
        peak = 0
        guard = Lock()
        def recognize(self, image):
            with self.guard:
                self.active += 1
                self.peak = max(self.peak, self.active)
            sleep(0.03)
            with self.guard:
                self.active -= 1
            return OCRResult("fake")
    provider = Stateful()
    sdk = OCR(provider=provider)
    await asyncio.gather(*(sdk.recognize_async("test") for _ in range(3)))
    assert provider.peak == 1


async def test_mcp_tool_invokes_sdk():
    path = Path(__file__).with_name("mcp_test_server.py")
    params = StdioServerParameters(command=sys.executable, args=[str(path)])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("recognize_demo", {"document_id": "fixture"})
            assert not result.isError
            payload = result.structuredContent or json.loads(result.content[0].text)
            assert payload["text"] == "read:fixture"
            assert payload["provider"] == "demo"
