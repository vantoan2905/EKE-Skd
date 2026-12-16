# EKE OCR SDK

The SDK calls EKE-Core for local image and PDF recognition. Core selects a
local or third-party provider and passes its `OCRResult` back to the SDK unchanged.
Applications can also [import EKE-Core directly](../EKE-Core/README.md).

## Install

Use Python 3.12 or later. With the three sibling checkouts in the EKE-Ops
workspace, run the following commands from the workspace root.

```bash
cd EKE-Skd
uv sync --locked --python 3.12
uv run python -m pytest
```

For pip, supply all three local packages in one command from the workspace root.

```bash
python -m pip install ./EKE-Lib-local ./EKE-Core ./EKE-Skd
```

For PaddleOCR, replace `./EKE-Lib-local` with `'./EKE-Lib-local[paddle]'`.
Tesseract requires the executable and language data on the host. Marker and
PaddleOCR may download models on first use.

## Receive both formats

```python
from eke_sdk import OCR, OCRConfig, result_to_dict

ocr = OCR(OCRConfig(provider="tesseract", language="vie+eng"))
result = ocr.recognize("invoice.pdf")
print(result.md)
print(result.json["regions"])
payload = result_to_dict(result, include_markdown=True)
```

`payload` has two keys, `md` for the Markdown string and `json` for the
structured dictionary. Reading both uses one recognition run. The existing
`result_to_dict(result)` call still returns the flat JSON dictionary with
`provider`, `text`, `regions` and `metadata`. Both forms validate JSON data.
PDF images are available separately through `result.images`.

Core routes `.pdf` files to Marker. Images use the configured Tesseract or
PaddleOCR provider. For PaddleOCR, use `OCRConfig(provider="paddleocr", language="en", device="cpu")`.
To supply a provider for all inputs, use `OCR(provider=my_provider)`. It must
implement `recognize(image)` and return an `OCRResult`. Provider exceptions
propagate to the caller.

## Asynchronous use

```python
from eke_sdk import OCR, result_to_dict

ocr = OCR()

async def recognize_authorized_file(path: str) -> dict:
    result = await ocr.recognize_async(path)
    return result_to_dict(result, include_markdown=True)
```

An application or MCP handler must authorize access and resolve a trusted
local path before calling the SDK. Each instance serializes recognition calls.
Cancelling an async wait does not stop work already running in its worker thread.

## Call the SDK from an MCP tool

Install the SDK and the MCP server library in the server environment. This example reads a server-configured file and returns both formats.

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
    return result_to_dict(result, include_markdown=True)

if __name__ == "__main__":
    mcp.run(transport="stdio")
```
