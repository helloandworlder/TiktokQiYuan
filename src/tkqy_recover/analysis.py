from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ExtractedLayout:
    root: Path
    app_asar: Path | None
    launcher: Path | None
    service_executables: tuple[Path, ...]

    @property
    def has_electron_bundle(self) -> bool:
        return self.app_asar is not None

    @property
    def launcher_name(self) -> str | None:
        return self.launcher.name if self.launcher else None


@dataclass(frozen=True)
class PyInstallerSummary:
    python_version: str | None
    pyarmor_family: str | None
    has_mitmproxy: bool
    has_windivert: bool
    entry_count: int


def scan_extracted_root(root: Path) -> ExtractedLayout:
    root = root.absolute()
    app_asar = root / "resources" / "app.asar"
    launcher = next(
        (
            candidate
            for candidate in sorted(root.glob("*.exe"))
            if candidate.parent == root
        ),
        None,
    )
    service_dir = root / "service"
    service_executables = tuple(sorted(service_dir.glob("*.exe"))) if service_dir.exists() else ()
    return ExtractedLayout(
        root=root,
        app_asar=app_asar if app_asar.exists() else None,
        launcher=launcher,
        service_executables=service_executables,
    )


def summarize_pyinstaller_entries(entries: Iterable[str]) -> PyInstallerSummary:
    normalized = tuple(entries)
    lowered = [entry.lower() for entry in normalized]

    python_version = None
    for entry in lowered:
        if entry.startswith("python") and entry.endswith(".dll"):
            digits = "".join(ch for ch in entry if ch.isdigit())
            if len(digits) >= 2:
                python_version = f"{digits[0]}.{digits[1:]}"
                break

    pyarmor_family = None
    if any("_pytransform.dll" in entry for entry in lowered) or "pytransform" in lowered:
        pyarmor_family = "pytransform"
    elif any("pyarmor_runtime_" in entry for entry in lowered):
        pyarmor_family = "pyarmor_runtime"

    return PyInstallerSummary(
        python_version=python_version,
        pyarmor_family=pyarmor_family,
        has_mitmproxy=any("mitmproxy" in entry for entry in lowered),
        has_windivert=any("windivert" in entry for entry in lowered),
        entry_count=len(normalized),
    )
