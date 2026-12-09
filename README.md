# EKE OCR SDK

Python SDK for applications and MCP servers to invoke local OCR providers. The SDK wraps [EKE-Lib-local](https://github.com/vantoan2905/EKE-Lib-local) and provides a unified OCR result. The SDK is a library; it does not start an MCP server or register tools itself. OCR core and remote OCR providers are not integrated yet.

## Install

Requires Python 3.12 or later and Git. Install from a local EKE-Skd checkout:

```bash
python -m pip install ./EKE-Skd
```

The package dependency installs EKE-Lib-local from its pinned Git commit. With the complete EKE-Ops workspace cloned, developers can use the neighboring `EKE-Lib-local` checkout instead:

```bash
cd EKE-Skd
uv sync --python 3.12
uv run python -m pytest
```

`uv` uses the workspace path configured in `pyproject.toml`; keep that neighboring checkout available. When releasing a new SDK version, update and test the pinned local-library commit and the workspace lock file together.

## Use in Python

```python
from eke_sdk import OCR, OCRConfig, result_to_dict

ocr = OCR(OCRConfig(provider="tesseract", language="eng"))
result = ocr.recognize("page.png")
print(result.text)
payload = result_to_dict(result)
```

Install the Tesseract executable and the requested language data separately. For PaddleOCR, install the optional runtime using `python -m pip install 'eke-ocr-local[paddle] @ git+https://github.com/vantoan2905/EKE-Lib-local.git@1b21c0f905307c002e52ef893073fee50bf4af49'` and configure `OCRConfig(provider="paddleocr", language="en", device="cpu")`. PaddleOCR may download model files unless local models have been provisioned in advance. Custom providers can be passed as `OCR(provider=my_provider)` if they implement `recognize(image)` and return `OCRResult`.

`result_to_dict()` returns provider, text, regions with confidence and polygon coordinates, and metadata. Metadata must contain JSON-serializable values. Provider errors propagate to the caller. Concurrent calls through one `OCR` instance are serialized; `recognize_async()` runs blocking work in a thread so an async handler need not block its event loop. Cancelling the async wait does not stop OCR already running in that thread.

## Call the SDK from an MCP tool

The MCP server is a separate application. Install this SDK and the MCP server library in that application's environment, then call the SDK from a tool handler. For example, this handler uses one server-configured image; replace that lookup with an authorized document-storage integration for real use:

```python
import os
from mcp.server.fastmcp import FastMCP
from eke_sdk import OCR, OCRConfig, result_to_dict

mcp = FastMCP("ocr")
ocr = OCR(OCRConfig(provider="tesseract", language="eng"))

@mcp.tool()
async def recognize_configured_image() -> dict:
    """Recognize the image configured by the server operator."""
    result = await ocr.recognize_async(os.environ["OCR_SAMPLE_IMAGE"])
    return result_to_dict(result)

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

The MCP server must authenticate callers, authorize access to each document and restrict file access. Do not pass arbitrary paths supplied by an agent directly to `recognize`: resolve an authorized document identifier to a trusted file first. The SDK does not perform those checks.

The project `EKE-MCP-Server` remains a placeholder. Tests use a separate temporary MCP server and a fake OCR provider to verify the tool-to-SDK call; they do not test real OCR models.
