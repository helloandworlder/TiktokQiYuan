from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .analysis import ExtractedLayout, PyInstallerSummary, scan_extracted_root, summarize_pyinstaller_entries
from .reporting import render_markdown_report


@dataclass(frozen=True)
class RecoveryArtifacts:
    extracted_root: Path
    output_root: Path
    report_json: Path
    report_markdown: Path


def run_static_recovery(
    extracted_root: Path,
    output_root: Path,
    pyinstaller_entries: dict[str, Iterable[str]] | None = None,
) -> RecoveryArtifacts:
    extracted_root = extracted_root.absolute()
    output_root = output_root.absolute()
    output_root.mkdir(parents=True, exist_ok=True)

    extracted = scan_extracted_root(extracted_root)
    service_reports = {
        service_name: summarize_pyinstaller_entries(entries)
        for service_name, entries in sorted((pyinstaller_entries or {}).items())
    }

    report_json = output_root / "report.json"
    report_markdown = output_root / "report.md"

    report_json.write_text(
        json.dumps(_serialize_report(extracted, service_reports), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    report_markdown.write_text(
        render_markdown_report(extracted, service_reports) + "\n",
        encoding="utf-8",
    )

    return RecoveryArtifacts(
        extracted_root=extracted_root,
        output_root=output_root,
        report_json=report_json,
        report_markdown=report_markdown,
    )


def _serialize_report(
    extracted: ExtractedLayout,
    service_reports: dict[str, PyInstallerSummary],
) -> dict[str, object]:
    return {
        "bundle": {
            "root": extracted.root.as_posix(),
            "launcher": extracted.launcher_name,
            "app_asar": extracted.app_asar.relative_to(extracted.root).as_posix()
            if extracted.app_asar
            else None,
            "has_electron_bundle": extracted.has_electron_bundle,
            "service_executables": [path.name for path in extracted.service_executables],
        },
        "services": {
            name: {
                "python_version": report.python_version,
                "pyarmor_family": report.pyarmor_family,
                "has_mitmproxy": report.has_mitmproxy,
                "has_windivert": report.has_windivert,
                "entry_count": report.entry_count,
            }
            for name, report in sorted(service_reports.items())
        },
    }
