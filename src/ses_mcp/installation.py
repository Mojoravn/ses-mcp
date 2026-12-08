from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .config import Settings
from . import __version__

_DLL_PATTERN = re.compile(rb"[A-Za-z0-9_.-]+\.(?:dll|ocx)", re.IGNORECASE)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def imported_runtime_names(executable: Path) -> list[str]:
    if not executable.is_file():
        return []
    names: dict[str, str] = {}
    for match in _DLL_PATTERN.findall(executable.read_bytes()):
        name = match.decode("ascii", errors="replace")
        names.setdefault(name.casefold(), name)
    return sorted(names.values(), key=str.casefold)


def installation_info(settings: Settings) -> dict:
    exe = settings.executable
    ctl = settings.printer_control
    runtime_names = imported_runtime_names(exe)
    issues: list[dict] = []
    if not exe.is_file():
        issues.append({"code": "missing_executable", "message": f"SES executable not found: {exe}"})
    if not ctl.is_file():
        issues.append({"code": "missing_printer_control", "message": f"Printer control file not found: {ctl}"})
    third_party_files = []
    third_party_warnings = []
    if settings.third_party_dir and settings.third_party_dir.is_dir():
        for path in sorted(settings.third_party_dir.iterdir(), key=lambda item: item.name.casefold()):
            if path.name.startswith("~$"):
                continue
            try:
                if path.is_file():
                    third_party_files.append({
                        "name": path.name,
                        "size": path.stat().st_size,
                        "sha256": sha256_file(path),
                    })
            except OSError as exc:
                third_party_warnings.append({"name": path.name, "message": str(exc)})
    return {
        "mcp_server_version": __version__,
        "ready": not issues,
        "installation_dir": str(settings.installation_dir),
        "executable": str(exe),
        "executable_sha256": sha256_file(exe) if exe.is_file() else None,
        "printer_control": str(ctl),
        "imported_runtime_names": runtime_names,
        "notes": ([
            "DFORMSG.DLL appears in the executable import strings, but direct execution is the authoritative readiness check."
        ] if any(name.casefold() == "dformsg.dll" for name in runtime_names) else []),
        "run_root": str(settings.run_root),
        "scenario_root": str(settings.scenario_root),
        "model_roots": [str(path) for path in settings.model_roots],
        "third_party_tools": {
            "directory": str(settings.third_party_dir) if settings.third_party_dir else None,
            "available": bool(third_party_files),
            "files": third_party_files,
            "warnings": third_party_warnings,
            "execution_enabled": False,
        },
        "issues": issues,
    }

