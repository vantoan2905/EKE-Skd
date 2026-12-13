# EKE OCR SDK

Python SDK that manages OCR cores and lets applications and MCP servers call them. A *core* is a named, configured OCR engine, such as Tesseract for Vietnamese or PaddleOCR on a GPU. `CoreManager` creates cores on first use, routes each request to a core, falls back to the next core when one fails, reports health and usage, and releases engines on shutdown. Built-in core kinds come from [EKE-Lib-local](https://github.com/vantoan2905/EKE-Lib-local); other kinds can be registered. The SDK is a library: it does not start an MCP server or check who may read a document. Remote OCR APIs and EKE-Core are not integrated yet.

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

## Use one core

```python
from eke_sdk import OCR, OCRConfig, result_to_dict

ocr = OCR(OCRConfig(provider="tesseract", language="eng"))
result = ocr.recognize("page.png")
print(result.text)
payload = result_to_dict(result)
```

Install the Tesseract executable and the requested language data separately. For PaddleOCR, install the optional runtime using `python -m pip install 'eke-ocr-local[paddle] @ git+https://github.com/vantoan2905/EKE-Lib-local.git@1b21c0f905307c002e52ef893073fee50bf4af49'` and configure `OCRConfig(provider="paddleocr", language="en", device="cpu")`. `OCRConfig` passes only language and device, so it cannot disable oneDNN, which PaddlePaddle 3.x needs on CPU: configure such a core through `CoreManager` with `enable_mkldnn = false` instead (see [PaddleOCR notes](#paddleocr-notes)). PaddleOCR may download model files unless local models have been provisioned in advance. Custom providers can be passed as `OCR(provider=my_provider)` if they implement `recognize(image)` and return `OCRResult`. `OCR` is a single-core `CoreManager` without fallback; use `CoreManager` directly for several cores.

`result_to_dict()` returns provider, text, regions with confidence and polygon coordinates, and metadata. Metadata must contain JSON-serializable values. Provider errors propagate to the caller. Concurrent calls to one core are serialized; `recognize_async()` runs blocking work in a thread so an async handler need not block its event loop. Cancelling the async wait does not stop OCR already running in that thread.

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

The MCP server is a separate application. Install this SDK and the MCP server library in that application's environment, then call the SDK from a tool handler. For example, this handler uses one server-configured image; replace that lookup with an authorized document-storage integration for real use:

```python
import os
from mcp.server.fastmcp import FastMCP
from eke_sdk import CoreManager, result_to_dict

mcp = FastMCP("ocr")
cores = CoreManager.from_toml(os.environ["OCR_CORES_CONFIG"])

@mcp.tool()
async def recognize_configured_image() -> dict:
    """Recognize the image configured by the server operator."""
    result = await cores.recognize_async(os.environ["OCR_SAMPLE_IMAGE"])
    return result_to_dict(result)

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

The MCP server must authenticate callers, authorize access to each document and restrict file access. Do not pass arbitrary paths supplied by an agent directly to `recognize`: resolve an authorized document identifier to a trusted file first. The SDK does not perform those checks.

The project `EKE-MCP-Server` remains a placeholder. Tests use fake providers for the manager, and a separate temporary MCP server to verify the tool-to-SDK call; they do not test real OCR models.
