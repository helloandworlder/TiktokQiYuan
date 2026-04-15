from __future__ import annotations

import argparse
from pathlib import Path

from .api_scan import scan_api_surface
from .workflow import recover_bundle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tkqy-recover")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Run the static recovery workflow")
    analyze.add_argument("--installer", type=Path, help="Path to the NSIS installer executable")
    analyze.add_argument("--extracted-root", type=Path, help="Path to an already extracted installer root")
    analyze.add_argument("--output-root", type=Path, required=True, help="Directory for reports and extracted artifacts")
    analyze.add_argument(
        "--skip-asar-extract",
        action="store_true",
        help="Do not extract resources/app.asar",
    )
    analyze.add_argument(
        "--skip-pyi-extract",
        action="store_true",
        help="Do not extract top-level PyInstaller payload files",
    )

    scan_apis = subparsers.add_parser("scan-apis", help="Scan recovered frontend bundles for API surface")
    scan_apis.add_argument("--input-root", type=Path, required=True, help="Directory containing recovered app_asar bundle files")
    scan_apis.add_argument("--output-root", type=Path, help="Directory for API scan reports, defaults to input-root")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        recover_bundle(
            installer_path=args.installer,
            extracted_root=args.extracted_root,
            output_root=args.output_root,
            extract_asar=not args.skip_asar_extract,
            extract_pyinstaller=not args.skip_pyi_extract,
        )
        return 0
    if args.command == "scan-apis":
        scan_api_surface(args.input_root, args.output_root)
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
