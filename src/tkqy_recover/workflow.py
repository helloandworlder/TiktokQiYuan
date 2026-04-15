from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .auth_logic import extract_auth_logic, write_auth_logic_reports
from .analysis import scan_extracted_root
from .pipeline import RecoveryArtifacts, run_static_recovery
from .pyinstaller import extract_pyinstaller_artifacts, inspect_pyinstaller_executable


@dataclass(frozen=True)
class RecoveryRun:
    artifacts: RecoveryArtifacts
    warnings: tuple[str, ...]


def recover_bundle(
    *,
    installer_path: Path | None,
    extracted_root: Path | None,
    output_root: Path,
    extract_asar: bool = True,
    extract_pyinstaller: bool = True,
) -> RecoveryRun:
    if not installer_path and not extracted_root:
        raise ValueError("Either installer_path or extracted_root must be provided.")

    output_root = output_root.absolute()
    output_root.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    if extracted_root is None:
        extracted_root = output_root / "installer_root"
        _extract_installer(installer_path=installer_path, extracted_root=extracted_root)
    else:
        extracted_root = extracted_root.absolute()

    layout = scan_extracted_root(extracted_root)

    pyinstaller_entries: dict[str, list[str]] = {}
    pyinstaller_dir = output_root / "pyinstaller"
    pyinstaller_dir.mkdir(exist_ok=True)

    for service_exe in layout.service_executables:
        try:
            inspection = inspect_pyinstaller_executable(service_exe)
            pyinstaller_entries[service_exe.name] = inspection.entry_names
            service_dir = pyinstaller_dir / service_exe.stem
            service_dir.mkdir(parents=True, exist_ok=True)
            (service_dir / "entries.json").write_text(
                json.dumps(inspection.to_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            if extract_pyinstaller:
                extract_pyinstaller_artifacts(service_exe, service_dir)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{service_exe.name}: {exc}")

    if extract_asar and layout.app_asar is not None:
        try:
            _extract_asar(layout.app_asar, output_root / "app_asar")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"app.asar: {exc}")

    _maybe_write_auth_logic_reports(output_root, warnings)

    artifacts = run_static_recovery(
        extracted_root=extracted_root,
        output_root=output_root,
        pyinstaller_entries=pyinstaller_entries,
    )

    if warnings:
        (output_root / "warnings.json").write_text(
            json.dumps({"warnings": warnings}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return RecoveryRun(artifacts=artifacts, warnings=tuple(warnings))


def _extract_installer(*, installer_path: Path | None, extracted_root: Path) -> None:
    if installer_path is None:
        raise ValueError("installer_path is required when extracted_root is not provided.")
    installer_path = installer_path.absolute()
    extracted_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["bsdtar", "-xf", str(installer_path), "-C", str(extracted_root)],
        check=True,
        capture_output=True,
        text=True,
    )


def _extract_asar(asar_path: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if shutil.which("npx") is None:
        raise RuntimeError("npx is not available")
    subprocess.run(
        ["npx", "--yes", "@electron/asar", "extract", str(asar_path), str(output_dir)],
        check=True,
        capture_output=True,
        text=True,
    )


def _maybe_write_auth_logic_reports(output_root: Path, warnings: list[str]) -> None:
    ipc_main_path = output_root / "app_asar" / "electron" / "ipcMain.js"
    if not ipc_main_path.exists():
        return

    dist_dir = output_root / "app_asar" / "dist" / "assets"
    bundle_candidates = sorted(dist_dir.glob("index*.js"))
    if not bundle_candidates:
        warnings.append("auth_logic: renderer bundle not found")
        return

    bundle_path = next((path for path in bundle_candidates if path.name.startswith("index.")), bundle_candidates[0])
    report = extract_auth_logic(
        ipc_main_source=ipc_main_path.read_text(encoding="utf-8", errors="ignore"),
        bundle_source=bundle_path.read_text(encoding="utf-8", errors="ignore"),
    )
    write_auth_logic_reports(report, output_root)
