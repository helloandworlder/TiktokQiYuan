from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .analysis import PyInstallerSummary, summarize_pyinstaller_entries


@dataclass(frozen=True)
class PyInstallerInspection:
    executable: Path
    entry_names: list[str]
    summary: PyInstallerSummary

    def to_dict(self) -> dict[str, object]:
        return {
            "executable": self.executable.as_posix(),
            "entry_names": self.entry_names,
            "summary": {
                "python_version": self.summary.python_version,
                "pyarmor_family": self.summary.pyarmor_family,
                "has_mitmproxy": self.summary.has_mitmproxy,
                "has_windivert": self.summary.has_windivert,
                "entry_count": self.summary.entry_count,
            },
        }


def inspect_pyinstaller_executable(executable: Path) -> PyInstallerInspection:
    CArchiveReader = _load_carchive_reader()
    archive = CArchiveReader(str(executable))
    entry_names = list(archive.toc)
    return PyInstallerInspection(
        executable=executable.absolute(),
        entry_names=entry_names,
        summary=summarize_pyinstaller_entries(entry_names),
    )


def extract_pyinstaller_artifacts(executable: Path, output_dir: Path) -> None:
    CArchiveReader = _load_carchive_reader()
    ZlibArchiveReader = _load_zlib_archive_reader()
    archive = CArchiveReader(str(executable))
    output_dir.mkdir(parents=True, exist_ok=True)

    pkg_dir = output_dir / "pkg"
    pkg_dir.mkdir(exist_ok=True)
    toc_manifest: list[dict[str, object]] = []

    for name, entry in archive.toc.items():
        relative = Path(name.replace("\\", "/"))
        dest = pkg_dir / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = archive.extract(name)
        if isinstance(data, bytes):
            dest.write_bytes(data)
        else:
            dest.write_text(repr(data), encoding="utf-8")
        toc_manifest.append(
            {
                "name": name,
                "typecode": entry[4],
                "is_compressed": bool(entry[3]),
                "length": entry[1],
                "uncompressed_length": entry[2],
            }
        )

    (output_dir / "pkg_toc.json").write_text(
        json.dumps(toc_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if "PYZ-00.pyz" not in archive.toc:
        return

    pyz_path = pkg_dir / "PYZ-00.pyz"
    pyz = ZlibArchiveReader(str(pyz_path))
    pyz_manifest = [
        {
            "name": name,
            "typecode": entry[0],
            "offset": entry[1],
            "length": entry[2],
        }
        for name, entry in pyz.toc.items()
    ]
    (output_dir / "pyz_toc.json").write_text(
        json.dumps(pyz_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    focus_dir = output_dir / "pyz_focus"
    focus_dir.mkdir(exist_ok=True)
    for name in pyz.toc:
        lowered = name.lower()
        if not any(token in lowered for token in ("pyarmor", "pytransform", "obf", "run")):
            continue
        data = pyz.extract(name, raw=True)
        relative = Path(name.replace(".", "/")).with_suffix(".marshal")
        dest = focus_dir / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def _load_carchive_reader():
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PyInstaller is required to inspect service executables") from exc
    return CArchiveReader


def _load_zlib_archive_reader():
    try:
        from PyInstaller.archive.readers import ZlibArchiveReader
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PyInstaller is required to inspect PYZ archives") from exc
    return ZlibArchiveReader
