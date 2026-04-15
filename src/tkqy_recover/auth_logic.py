from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AuthLogicReport:
    local_license_path: str | None
    local_verifiers: tuple[str, ...]
    machine_fingerprint_scripts: tuple[str, ...]
    base_url: str | None
    remote_http_base_url: str | None
    remote_http_base_url_list: tuple[str, ...]
    tenant_id: str | None
    client_id: str | None
    client_secret: str | None
    client_code: str | None
    account_endpoints: tuple[str, ...]
    activation_flow_detected: bool
    exchange_flow_detected: bool
    activation_status_codes: tuple[int, ...]
    exchange_status_codes: tuple[int, ...]
    activation_input_fields: tuple[str, ...]
    exchange_input_fields: tuple[str, ...]


def extract_auth_logic(ipc_main_source: str, bundle_source: str) -> AuthLogicReport:
    local_license_path = _search_first(ipc_main_source, r"license\.lic")
    local_verifiers = tuple(_search_all(ipc_main_source, r"(get_expired_check\.(?:bat|sh))"))
    machine_fingerprint_scripts = tuple(
        _search_all(ipc_main_source, r"(get_device_fingerprint\.(?:bat|sh))")
    )

    primary_config = _primary_config_block(bundle_source)
    base_url = _capture_config(primary_config, "baseUrl") or _capture_config(bundle_source, "baseUrl")
    remote_http_base_url = _capture_config(primary_config, "remoteHttpBaseUrl") or _capture_config(bundle_source, "remoteHttpBaseUrl")
    remote_http_base_url_list = tuple(_extract_remote_http_base_url_list(primary_config) or _extract_remote_http_base_url_list(bundle_source))
    tenant_id = _capture_config(primary_config, "tenantId") or _capture_config(bundle_source, "tenantId")
    client_id = _capture_config(primary_config, "clientId") or _capture_config(bundle_source, "clientId")
    client_secret = _capture_config(primary_config, "clientSecret") or _capture_config(bundle_source, "clientSecret")
    client_code = _capture_config(primary_config, "client_code") or _capture_config(bundle_source, "client_code")

    account_endpoints = tuple(
        f"/account/{name}"
        for name in _search_all(bundle_source, r'Ff\+"/([^"]+)"')
    )

    return AuthLogicReport(
        local_license_path=local_license_path,
        local_verifiers=local_verifiers,
        machine_fingerprint_scripts=machine_fingerprint_scripts,
        base_url=base_url,
        remote_http_base_url=remote_http_base_url,
        remote_http_base_url_list=remote_http_base_url_list,
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        client_code=client_code,
        account_endpoints=account_endpoints,
        activation_flow_detected="Jl.activate(" in bundle_source,
        exchange_flow_detected="Jl.exchange(" in bundle_source,
        activation_status_codes=tuple(_extract_status_codes(bundle_source, "activate")),
        exchange_status_codes=tuple(_extract_status_codes(bundle_source, "exchange")),
        activation_input_fields=tuple(_extract_input_fields(bundle_source, "activate")),
        exchange_input_fields=tuple(_extract_input_fields(bundle_source, "exchange")),
    )


def write_auth_logic_reports(report: AuthLogicReport, output_root: Path) -> tuple[Path, Path]:
    output_root.mkdir(parents=True, exist_ok=True)
    json_path = output_root / "auth_logic.json"
    md_path = output_root / "auth_logic.md"
    json_path.write_text(
        json.dumps(
            {
                "local_license_path": report.local_license_path,
                "local_verifiers": list(report.local_verifiers),
                "machine_fingerprint_scripts": list(report.machine_fingerprint_scripts),
                "base_url": report.base_url,
                "remote_http_base_url": report.remote_http_base_url,
                "remote_http_base_url_list": list(report.remote_http_base_url_list),
                "tenant_id": report.tenant_id,
                "client_id": report.client_id,
                "client_secret": report.client_secret,
                "client_code": report.client_code,
                "account_endpoints": list(report.account_endpoints),
                "activation_flow_detected": report.activation_flow_detected,
                "exchange_flow_detected": report.exchange_flow_detected,
                "activation_status_codes": list(report.activation_status_codes),
                "exchange_status_codes": list(report.exchange_status_codes),
                "activation_input_fields": list(report.activation_input_fields),
                "exchange_input_fields": list(report.exchange_input_fields),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_auth_logic_markdown(report) + "\n", encoding="utf-8")
    return json_path, md_path


def render_auth_logic_markdown(report: AuthLogicReport) -> str:
    lines = [
        "# TK起源 Authorization Logic",
        "",
        "## Local License",
        "",
        f"- License file: {report.local_license_path or 'not found'}",
        f"- Expiry check scripts: {', '.join(report.local_verifiers) if report.local_verifiers else 'not found'}",
        f"- Machine fingerprint scripts: {', '.join(report.machine_fingerprint_scripts) if report.machine_fingerprint_scripts else 'not found'}",
        "",
        "## Remote Account Flow",
        "",
        f"- Local API base: {report.base_url or 'unknown'}",
        f"- Remote HTTP base: {report.remote_http_base_url or 'unknown'}",
        f"- Remote line list: {', '.join(report.remote_http_base_url_list) if report.remote_http_base_url_list else 'unknown'}",
        f"- Tenant/client: tenantId={report.tenant_id or 'unknown'}, clientId={report.client_id or 'unknown'}, clientSecret={report.client_secret or 'unknown'}, client_code={report.client_code or 'unknown'}",
        f"- Activation flow detected: {'yes' if report.activation_flow_detected else 'no'}",
        f"- Activation status codes: {', '.join(str(code) for code in report.activation_status_codes) if report.activation_status_codes else 'unknown'}",
        f"- Activation input fields: {', '.join(report.activation_input_fields) if report.activation_input_fields else 'unknown'}",
        f"- Exchange flow detected: {'yes' if report.exchange_flow_detected else 'no'}",
        f"- Exchange status codes: {', '.join(str(code) for code in report.exchange_status_codes) if report.exchange_status_codes else 'unknown'}",
        f"- Exchange input fields: {', '.join(report.exchange_input_fields) if report.exchange_input_fields else 'unknown'}",
        "",
        "## Account Endpoints",
        "",
    ]

    if report.account_endpoints:
        lines.extend(f"- {endpoint}" for endpoint in report.account_endpoints)
    else:
        lines.append("- none found")

    return "\n".join(lines)


def _capture_config(source: str, key: str) -> str | None:
    if not source:
        return None
    matches = re.findall(rf'{re.escape(key)}:"([^"]+)"', source)
    return matches[-1] if matches else None


def _search_first(source: str, pattern: str) -> str | None:
    match = re.search(pattern, source)
    return match.group(0) if match else None


def _search_all(source: str, pattern: str, value_pattern: str | None = None) -> list[str]:
    matches: list[str] = []
    for match in re.finditer(pattern, source, flags=re.DOTALL):
        if value_pattern:
            nested = re.findall(value_pattern, match.group(1))
            for item in nested:
                if item not in matches:
                    matches.append(item)
            continue
        value = match.group(1) if match.groups() else match.group(0)
        if value not in matches:
            matches.append(value)
    return matches


def _primary_config_block(source: str) -> str:
    if not source:
        return ""

    anchor_patterns = [
        'client_code:"tkqy"',
        'remoteHttpBaseUrlList:[',
        'remoteHttpBaseUrl:"',
    ]
    segments: list[tuple[int, str]] = []
    for pattern in anchor_patterns:
        start = 0
        while True:
            anchor = source.find(pattern, start)
            if anchor < 0:
                break
            left = max(0, anchor - 800)
            right = min(len(source), anchor + 2400)
            segment = source[left:right]
            segments.append((_score_config_segment(segment), segment))
            start = anchor + len(pattern)

    if not segments:
        return ""
    return max(segments, key=lambda item: item[0])[1]


def _score_config_segment(segment: str) -> int:
    keys = [
        'tenantId:"',
        'clientId:"',
        'clientSecret:"',
        'baseUrl:"',
        'remoteHttpBaseUrl:"',
        'remoteHttpBaseUrlList:[',
        'client_code:"tkqy"',
    ]
    return sum(1 for key in keys if key in segment)


def _extract_remote_http_base_url_list(source: str) -> list[str]:
    if not source:
        return []

    marker = "remoteHttpBaseUrlList:["
    start = source.find(marker)
    if start < 0:
        return []

    bracket_start = start + len(marker) - 1
    depth = 0
    end = -1
    for index in range(bracket_start, len(source)):
        char = source[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                end = index
                break

    if end < 0:
        return []
    return _search_all(source[bracket_start : end + 1], r'path:"([^"]+)"')


def _extract_status_codes(source: str, action: str) -> list[int]:
    values: list[int] = []
    pattern = rf'==\s*(\d{{3}})\s*&&\s*Jl\.{re.escape(action)}\('
    for match in re.finditer(pattern, source):
        code = int(match.group(1))
        if code not in values:
            values.append(code)
    return values


def _extract_input_fields(source: str, action: str) -> list[str]:
    candidates = {
        "activate": ("inviteCode", "device_no", "deviceNo"),
        "exchange": ("redeemCode", "device_no", "deviceNo"),
    }
    if f"Jl.{action}(" not in source:
        return []

    fields: list[str] = []
    for field in candidates.get(action, ()):
        if field in source and field not in fields:
            fields.append(field)
    return fields
