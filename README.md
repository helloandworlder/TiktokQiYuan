# TK起源 Static Recovery Toolkit

This repository contains a static recovery workflow for the `TK起源_26.4.6.exe` bundle.

## What it does

- extracts the outer NSIS installer if needed
- detects the Electron bundle and service executables
- extracts `resources/app.asar` with `@electron/asar` when available
- inspects PyInstaller-based service executables
- stages top-level PKG entries and focused `PYZ` marshalled modules for manual reverse engineering
- writes `report.json`, `report.md`, and per-service manifests

## Usage

Run against an already extracted root:

```bash
PYTHONPATH=src python3 -m tkqy_recover.cli analyze \
  --extracted-root .tmp_tk_extract \
  --output-root recovery_output
```

Run from the installer and let the workflow extract it:

```bash
PYTHONPATH=src python3 -m tkqy_recover.cli analyze \
  --installer refers/TK起源_26.4.6.exe \
  --output-root recovery_output
```

## Notes

- `PyInstaller` inspection requires the Python environment running the CLI to have `PyInstaller` installed.
- `app.asar` extraction requires `npx`.
- When a step cannot run, the workflow still writes reports and records warnings in `warnings.json`.
