# EKE OCR SDK

The SDK calls EKE-Core for local image and PDF recognition. Core selects a
local or third-party provider and passes its `OCRResult` back to the SDK unchanged.
Use `CoreManager` for named configurations, fallback, health checks and usage statistics.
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
PaddleOCR provider. For PaddleOCR, use `OCRConfig(provider="paddleocr", language="en", device="cpu", options={"enable_mkldnn": False})`.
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

## Manage several cores

Describe the cores in a TOML file (see [examples/cores.toml](examples/cores.toml)). Every key in a core table except `kind` and `enabled` is passed to that kind's provider:

```toml
default = "tesseract-vi"
fallback = ["tesseract-vi", "paddle-cpu"]

[cores.tesseract-vi]
kind = "tesseract"
language = "vie+eng"

[cores.paddle-cpu]
kind = "paddleocr"
language = "vi"
device = "cpu"
enable_mkldnn = false
```

```python
from eke_sdk import CoreManager

with CoreManager.from_toml("cores.toml") as cores:
    result = cores.recognize("page.png")                  # default core, then fallback
    result = cores.recognize("page.png", core="paddle-cpu", fallback=False)
    print(cores.check())    # runtime installed? Does not load models
    print(cores.status())   # state, calls, failures, average seconds, last error
```

Behaviour:

- **Routing.** A request uses the named core, otherwise the default, otherwise the first fallback core, otherwise the first enabled core. With `fallback=True` it then tries the `fallback` list in order, skipping cores already tried.
- **Fallback.** Any provider error moves the request to the next core. `InvalidImageError` is raised at once, because every core would reject the same input. If one core was tried, its own error is raised; if several were tried, `AllCoresFailedError.errors` holds each core's error.
- **Lifecycle.** A core's engine is created on its first request and reused. Calls to one core are serialized; different cores run in parallel. `close()` or leaving the `with` block waits for running calls and calls each engine's `close()` if it has one.
- **Changes at run time.** `add()`, `remove()`, `enable()`, `disable()`, `set_default()` and `set_fallback()`. Disabling or removing a core also removes it from the default and the fallback list; `enable()` does not add it back.
- **State** in `status()`: `idle` (not created), `ready`, `unavailable` (runtime missing on the last call), `failed` (the last call failed), `disabled`.

A core can also wrap an existing provider object: `cores.add("custom", provider=my_provider)`, where `my_provider.recognize(image)` returns `OCRResult`.

### Add a core kind

Register a factory, and optionally a cheap check that raises `ProviderUnavailableError` when the runtime is missing:

```python
from eke_sdk import CoreKind, default_registry

default_registry.register(CoreKind("my-onnx", factory=lambda **options: MyOnnxProvider(**options),
                                   check=my_check, description="ONNX text recognizer"))
```

A separate package can add a kind without changing this SDK by declaring an entry point that points to a `CoreKind`:

```toml
[project.entry-points."eke_sdk.cores"]
my-onnx = "my_package.ocr:MY_ONNX_KIND"
```

### PaddleOCR notes

Tested with PaddleOCR 3.x and PaddlePaddle 3.x on CPU, through `CoreManager`:

- **CPU needs `enable_mkldnn = false`.** With the default oneDNN backend, recognition fails with `NotImplementedError: ... ConvertPirAttribute2RuntimeAttribute not support ...`; the SDK reports it as `PaddleOCR recognition failed`, and the original error is in the exception's `__cause__`. The option is passed to PaddleOCR unchanged.
- **Vietnamese letters with two diacritics are not recognized.** The character sets of `PP-OCRv6_medium_rec` (the default for `language = "vi"`) and `latin_PP-OCRv5_mobile_rec` (`ocr_version = "PP-OCRv5"`) contain ă, â, đ, ê, ô, ơ and ư but not letters such as ễ, ổ, ộ, ệ or ữ. Those letters are dropped: "Nguyễn" is read as "Nguyn" and "Tổng cộng" as "Tng cng". Confidence stays high, so the error is not visible in the scores. Use Tesseract with the `vie` language data, or register a core kind for a Vietnamese recognition model.
- On first use PaddleOCR downloads models to `~/.paddlex/official_models/` and checks connectivity to its model hosts; set `PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True` to skip the check once models are present. On CPU, one small page took about 5 seconds after the models were loaded. Setting `use_doc_orientation_classify`, `use_doc_unwarping` and `use_textline_orientation` to `false` skips preprocessing models that flat scans do not need.

### Command line

```bash
eke-sdk kinds                                   # registered core kinds
eke-sdk check --config cores.toml               # exit code 1 if any core is unavailable
eke-sdk recognize page.png --config cores.toml [--core NAME] [--no-fallback] [--json]
```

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

## OCR modes

`get_ocr_modes()` reports registered Core providers without loading models.
Use `catalog.count` for the number of modes and `catalog.modes` for their names,
device, file types, and installation status.

```python
from eke_sdk import get_ocr_modes

catalog = get_ocr_modes()
print(catalog.count)
for mode in catalog.modes:
    print(mode.name, mode.file_types, mode.installed)
```

All recognition results have a Markdown view at `result.md` and
`result.json["markdown"]`.
