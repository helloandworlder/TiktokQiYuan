from __future__ import annotations

import re


def rewrite_remote_auth_config(source: str, remote_base_url: str) -> str:
    source = re.sub(
        r'remoteHttpBaseUrl:"[^"]+"',
        f'remoteHttpBaseUrl:"{remote_base_url}"',
        source,
    )
    source = re.sub(
        r'path:"https://[^"]+/api"',
        f'path:"{remote_base_url}"',
        source,
    )
    return source
