"""Command line for inspecting and testing OCR cores: ``eke-sdk --help``."""
import argparse
import json
import sys
from dataclasses import asdict

from eke_ocr_local import OCRError

from .config import ConfigError
from .manager import CoreManager
from .ocr import result_to_dict
from .registry import default_registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eke-sdk", description="Manage EKE OCR cores.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("kinds", help="List registered core kinds.")
    check = commands.add_parser("check", help="Check that each configured core's runtime is installed.")
    check.add_argument("--config", required=True, help="Core configuration TOML file.")
    check.add_argument("--core", help="Check only this core.")
    run = commands.add_parser("recognize", help="Recognize one local image.")
    run.add_argument("image")
    run.add_argument("--config", required=True, help="Core configuration TOML file.")
    run.add_argument("--core", help="Core to use; default is the configured default.")
    run.add_argument("--no-fallback", action="store_true", help="Do not try other cores on failure.")
    run.add_argument("--json", action="store_true", help="Print the full result as JSON.")
    args = parser.parse_args(argv)

    try:
        if args.command == "kinds":
            for name in default_registry.names():
                print(f"{name}\t{default_registry.get(name).description}")
            return 0
        with CoreManager.from_toml(args.config) as manager:
            if args.command == "check":
                reports = manager.check(args.core)
                for report in reports:
                    mark = "ok" if report.available else "unavailable"
                    print(f"{report.name}\t{report.kind}\t{mark}" + (f"\t{report.detail}" if report.detail else ""))
                return 0 if all(report.available for report in reports) else 1
            result = manager.recognize(args.image, core=args.core, fallback=not args.no_fallback)
            if args.json:
                payload = {"result": result_to_dict(result), "cores": [asdict(s) for s in manager.status()]}
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(result.text)
            return 0
    except (ConfigError, OCRError, KeyError, OSError) as exc:
        print(f"eke-sdk: {exc}", file=sys.stderr)
        return 2
