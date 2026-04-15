from __future__ import annotations

from .analysis import ExtractedLayout, PyInstallerSummary


def render_markdown_report(
    extracted: ExtractedLayout,
    pyinstaller_reports: dict[str, PyInstallerSummary],
) -> str:
    lines = [
        "# TK起源 Static Recovery Report",
        "",
        "## Bundle",
        "",
        f"- Electron bundle detected: {'yes' if extracted.has_electron_bundle else 'no'}",
    ]

    if extracted.app_asar is not None:
        lines.append(f"- app.asar: {extracted.app_asar.relative_to(extracted.root).as_posix()}")

    if extracted.launcher_name:
        lines.append(f"- Launcher: {extracted.launcher_name}")

    if extracted.service_executables:
        service_names = ", ".join(path.name for path in extracted.service_executables)
        lines.append(f"- Service executables: {service_names}")

    lines.extend(["", "## Services", ""])

    if not pyinstaller_reports:
        lines.append("- No PyInstaller reports generated.")
        return "\n".join(lines) + "\n"

    for service_name, report in sorted(pyinstaller_reports.items()):
        lines.append(f"### {service_name}")
        lines.append("")
        lines.append(f"- Python: {report.python_version or 'unknown'}")
        lines.append(f"- PyArmor family: {report.pyarmor_family or 'not detected'}")
        lines.append(f"- mitmproxy detected: {'yes' if report.has_mitmproxy else 'no'}")
        lines.append(f"- WinDivert detected: {'yes' if report.has_windivert else 'no'}")
        lines.append(f"- Enumerated entries: {report.entry_count}")
        lines.append("")

    return "\n".join(lines)
