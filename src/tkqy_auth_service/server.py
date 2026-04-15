from __future__ import annotations

import os
from pathlib import Path

import uvicorn

from .app import create_app
from .service import AuthService
from .storage import JsonFileStore


def build_app(data_path: str | Path | None = None):
    resolved_data_path = Path(data_path or os.environ.get("TKQY_AUTH_DATA", "auth-service-data.json"))
    return create_app(AuthService(JsonFileStore(resolved_data_path)))


def main() -> int:
    host = os.environ.get("TKQY_AUTH_HOST", "127.0.0.1")
    port = int(os.environ.get("TKQY_AUTH_PORT", "34781"))
    uvicorn.run(build_app(), host=host, port=port, log_level=os.environ.get("TKQY_AUTH_LOG_LEVEL", "info"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
