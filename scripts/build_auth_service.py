from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    dist_dir = project_root / "dist"
    build_dir = project_root / "build" / "tkqy-auth-service"
    entrypoint = project_root / "scripts" / "auth_service_entry.py"
    binary_name = "tkqy-auth-service.exe" if platform.system() == "Windows" else "tkqy-auth-service"

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        binary_name,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir),
        "--paths",
        str(project_root / "src"),
        "--collect-all",
        "fastapi",
        "--collect-all",
        "starlette",
        "--collect-all",
        "pydantic",
        str(entrypoint),
    ]
    subprocess.run(command, check=True, env={**os.environ, "PYTHONPATH": str(project_root / "src")})
    print(dist_dir / binary_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
