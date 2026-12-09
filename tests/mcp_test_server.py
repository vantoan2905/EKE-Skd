"""MCP test server that calls the SDK; not a production server."""
from mcp.server.fastmcp import FastMCP
from eke_sdk import OCR, OCRResult, TextRegion, result_to_dict


class DemoProvider:
    def recognize(self, image):
        return OCRResult("demo", (TextRegion(f"read:{image}", 0.9, ((1, 2), (3, 4))),))


ocr = OCR(provider=DemoProvider())
server = FastMCP("ocr-sdk-test")


@server.tool()
async def recognize_demo(document_id: str) -> dict:
    return result_to_dict(await ocr.recognize_async(document_id))


if __name__ == "__main__":
    server.run(transport="stdio")
