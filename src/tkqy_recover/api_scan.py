from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

LEGACY_REMOTE_URLS = (
    "https://api.smdbs.com/api",
    "https://api.sphkits.com/api",
    "https://jkjz.mallbei.com/api",
)

HTTP_METHODS = ("get", "post", "put", "delete", "patch")


@dataclass(frozen=True)
class LegacyHit:
    file: str
    url: str
    count: int


@dataclass(frozen=True)
class ApiSurfaceReport:
    input_root: Path
    output_root: Path
    scanned_files: tuple[str, ...]
    remote_base_urls: tuple[str, ...]
    legacy_remote_urls: tuple[str, ...]
    endpoints: tuple[str, ...]
    legacy_hits: tuple[LegacyHit, ...]


def scan_api_surface(input_root: Path, output_root: Path | None = None) -> ApiSurfaceReport:
    input_root = Path(input_root).absolute()
    output_root = (Path(output_root) if output_root is not None else input_root).absolute()
    output_root.mkdir(parents=True, exist_ok=True)

    bundle_files = _resolve_bundle_files(input_root)
    remote_base_urls: list[str] = []
    legacy_remote_urls: list[str] = []
    endpoints: list[str] = []
    legacy_hits: list[LegacyHit] = []

    for bundle_file in bundle_files:
        source = bundle_file.read_text(encoding="utf-8", errors="ignore")
        constants = _extract_string_constants(source)
        http_clients = _extract_http_clients(source)

        for url in _search_all(source, r'https?://[^"]+/api'):
            if url in LEGACY_REMOTE_URLS:
                if url not in legacy_remote_urls:
                    legacy_remote_urls.append(url)
                count = source.count(url)
                if count:
                    legacy_hits.append(LegacyHit(file=bundle_file.relative_to(input_root).as_posix(), url=url, count=count))
            elif url not in remote_base_urls:
                remote_base_urls.append(url)

        for endpoint in _extract_endpoints(source, constants, http_clients):
            if endpoint not in endpoints:
                endpoints.append(endpoint)

    report = ApiSurfaceReport(
        input_root=input_root,
        output_root=output_root,
        scanned_files=tuple(path.relative_to(input_root).as_posix() for path in bundle_files),
        remote_base_urls=tuple(remote_base_urls),
        legacy_remote_urls=tuple(legacy_remote_urls),
        endpoints=tuple(endpoints),
        legacy_hits=tuple(legacy_hits),
    )
    write_api_surface_reports(report, output_root)
    return report


def write_api_surface_reports(report: ApiSurfaceReport, output_root: Path) -> tuple[Path, Path]:
    output_root.mkdir(parents=True, exist_ok=True)
    json_path = output_root / "api_surface.json"
    md_path = output_root / "api_surface.md"
    json_path.write_text(
        json.dumps(
            {
                "input_root": report.input_root.as_posix(),
                "scanned_files": list(report.scanned_files),
                "remote_base_urls": list(report.remote_base_urls),
                "legacy_remote_urls": list(report.legacy_remote_urls),
                "endpoints": list(report.endpoints),
                "legacy_hits": [
                    {"file": item.file, "url": item.url, "count": item.count}
                    for item in report.legacy_hits
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_api_surface_markdown(report) + "\n", encoding="utf-8")
    return json_path, md_path


def render_api_surface_markdown(report: ApiSurfaceReport) -> str:
    lines = [
        "# TK起源 API Surface Scan",
        "",
        "## Bundles",
        "",
    ]

    if report.scanned_files:
        lines.extend(f"- {path}" for path in report.scanned_files)
    else:
        lines.append("- No bundle files found")

    lines.extend(["", "## Remote Bases", ""])
    if report.remote_base_urls:
        lines.extend(f"- {url}" for url in report.remote_base_urls)
    else:
        lines.append("- none found")

    lines.extend(["", "## Legacy URLs", ""])
    if report.legacy_remote_urls:
        lines.extend(f"- {url}" for url in report.legacy_remote_urls)
    else:
        lines.append("- none found")

    lines.extend(["", "## Endpoints", ""])
    if report.endpoints:
        lines.extend(f"- {endpoint}" for endpoint in report.endpoints)
    else:
        lines.append("- none found")

    if report.legacy_hits:
        lines.extend(["", "## Legacy Hits", ""])
        for item in report.legacy_hits:
            lines.append(f"- {item.file}: {item.url} x{item.count}")

    return "\n".join(lines)


def _resolve_bundle_files(input_root: Path) -> tuple[Path, ...]:
    candidates = (
        input_root / "app_asar" / "dist" / "assets",
        input_root / "dist" / "assets",
        input_root,
    )
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix == ".js":
            return (candidate,)
        if candidate.is_dir():
            files = tuple(sorted(path for path in candidate.rglob("*.js") if path.is_file()))
            if files:
                return files
    return ()


def _extract_string_constants(source: str) -> dict[str, str]:
    constants: dict[str, str] = {}
    pattern = re.compile(r'([A-Za-z_$][\w$]{0,40})="([^"\n]{1,120})"')
    for name, value in pattern.findall(source):
        if "/" in value or value.isalpha():
            constants[name] = value
    return constants


def _extract_http_clients(source: str) -> set[str]:
    preferred_clients: set[str] = set()
    preferred_patterns = (
        re.compile(
            r'([A-Za-z_$][\w$]{0,40})=[A-Za-z_$][\w$]{0,40}\(\{[^{}]{0,400}?baseURL:[^,}]{0,160}?(?:\.baseUrl|remoteHttpBaseUrl)',
            re.DOTALL,
        ),
        re.compile(
            r'([A-Za-z_$][\w$]{0,40})=[A-Za-z_$][\w$]{0,40}\.create\(\{[^{}]{0,400}?baseURL:[^,}]{0,160}?(?:\.baseUrl|remoteHttpBaseUrl)',
            re.DOTALL,
        ),
    )
    for pattern in preferred_patterns:
        for name in pattern.findall(source):
            preferred_clients.add(name)
    if preferred_clients:
        return preferred_clients

    clients: set[str] = set()
    patterns = (
        re.compile(r'([A-Za-z_$][\w$]{0,40})=[A-Za-z_$][\w$]{0,40}\(\{[^{}]{0,400}?baseURL:', re.DOTALL),
        re.compile(r'([A-Za-z_$][\w$]{0,40})=[A-Za-z_$][\w$]{0,40}\.create\(\{[^{}]{0,400}?baseURL:', re.DOTALL),
    )
    for pattern in patterns:
        for name in pattern.findall(source):
            clients.add(name)
    return clients


def _extract_endpoints(source: str, constants: dict[str, str], http_clients: set[str]) -> list[str]:
    endpoints: list[str] = []
    method_pattern = "|".join(HTTP_METHODS)
    pattern = re.compile(
        rf'([A-Za-z_$][\w$]{{0,40}})\.({method_pattern})\(((?:[A-Za-z_$][\w$]{{0,40}}\+"/[^"]+"|"[^"]+"))',
    )
    for client_name, method, expression in pattern.findall(source):
        if http_clients and client_name not in http_clients:
            continue
        path = _resolve_path_expression(expression, constants)
        if not path:
            continue
        endpoint = f"{method.upper()} {path}"
        if endpoint not in endpoints:
            endpoints.append(endpoint)
    return endpoints


def _resolve_path_expression(expression: str, constants: dict[str, str]) -> str | None:
    if expression.startswith('"') and expression.endswith('"'):
        return _normalize_path(expression.strip('"'))

    match = re.fullmatch(r'([A-Za-z_$][\w$]{0,40})\+"(/[^"]+)"', expression)
    if not match:
        return None
    prefix = constants.get(match.group(1))
    if not prefix:
        return None
    return _normalize_path(f"{prefix}{match.group(2)}")


def _normalize_path(path: str) -> str | None:
    if not path or path.startswith("http://") or path.startswith("https://"):
        return None
    normalized = path if path.startswith("/") else f"/{path}"
    return normalized


def _search_all(source: str, pattern: str) -> list[str]:
    values: list[str] = []
    for match in re.finditer(pattern, source):
        value = match.group(0)
        if value not in values:
            values.append(value)
    return values
