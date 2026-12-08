from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings
from .installation import sha256_file

SUCCESS_MARKER = re.compile(r"END OF SIMULATION", re.IGNORECASE)
FATAL_MARKER = re.compile(r"FATAL ERROR|IRRECOVERABLE|EXECUTION .* SUPPRESSED", re.IGNORECASE)
VERIFICATION_MARKER = re.compile(r"END OF SES INPUT VERIFICATION\.\s*(\d+)\s+ERRORS? WERE FOUND", re.IGNORECASE)
RUN_ID_PATTERN = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
_ACTIVE_RUNS: dict[str, tuple[subprocess.Popen[bytes], threading.Event]] = {}
_ACTIVE_LOCK = threading.Lock()


def _within(path: Path, roots: tuple[Path, ...]) -> bool:
    resolved = path.resolve(strict=True)
    return any(resolved == root.resolve() or root.resolve() in resolved.parents for root in roots)


def _write_manifest(path: Path, manifest: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _run_directory(settings: Settings, run_id: str) -> Path:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("Invalid run ID")
    run_root = settings.run_root.resolve()
    run_dir = (run_root / run_id).resolve()
    if run_root not in run_dir.parents or not run_dir.is_dir():
        raise FileNotFoundError("Run not found")
    return run_dir


def _load_manifest(settings: Settings, run_id: str) -> dict:
    path = _run_directory(settings, run_id) / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError("Run manifest not found")
    for attempt in range(20):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            break
        except (PermissionError, json.JSONDecodeError) as exc:
            if attempt == 19:
                raise ValueError(f"Run manifest is unreadable: {exc}") from exc
            time.sleep(0.05)
        except OSError as exc:
            raise ValueError(f"Run manifest is unreadable: {exc}") from exc
    if manifest.get("run_id", run_id) != run_id:
        raise ValueError("Run manifest ID does not match requested run")
    return manifest


def _finalize_run(
    run_id: str,
    run_dir: Path,
    manifest: dict,
    process: subprocess.Popen[bytes],
    cancelled: threading.Event,
    timeout: float,
) -> None:
    try:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            manifest["return_code"] = process.returncode
            manifest["stdout"] = stdout.decode("windows-1252", errors="replace")[-16000:]
            manifest["stderr"] = stderr.decode("windows-1252", errors="replace")[-16000:]
        except subprocess.TimeoutExpired as exc:
            process.kill()
            stdout, stderr = process.communicate()
            manifest.update(state="timed_out", error=f"SES exceeded timeout of {timeout} seconds")
            manifest["stdout"] = ((exc.stdout or b"") + (stdout or b"")).decode("windows-1252", errors="replace")[-16000:]
            manifest["stderr"] = ((exc.stderr or b"") + (stderr or b"")).decode("windows-1252", errors="replace")[-16000:]

        artifacts = []
        combined = manifest.get("stdout", "") + "\n" + manifest.get("stderr", "")
        for artifact in run_dir.iterdir():
            if artifact.is_file() and artifact.name not in {"manifest.json", "manifest.json.tmp"}:
                artifacts.append({"name": artifact.name, "size": artifact.stat().st_size, "sha256": sha256_file(artifact)})
                if artifact.suffix.upper() in {".PRN", ".TMP"}:
                    combined += "\n" + artifact.read_text(encoding="windows-1252", errors="replace")
        manifest["artifacts"] = artifacts
        manifest["completion_marker_found"] = bool(SUCCESS_MARKER.search(combined))
        verification = VERIFICATION_MARKER.search(combined)
        manifest["verification_error_count"] = int(verification.group(1)) if verification else None
        manifest["fatal_marker_found"] = bool(FATAL_MARKER.search(combined))
        if cancelled.is_set():
            manifest["state"] = "cancelled"
            manifest["error"] = "Run was cancelled by request"
        elif manifest["state"] == "running":
            simulation_ok = manifest.get("return_code") == 100 and manifest["completion_marker_found"]
            verification_only_ok = manifest.get("return_code") == 99 and manifest["verification_error_count"] == 0
            manifest["state"] = (
                "succeeded"
                if (simulation_ok or verification_only_ok)
                and manifest["verification_error_count"] in {0, None}
                and not manifest["fatal_marker_found"]
                else "failed"
            )
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        _write_manifest(run_dir / "manifest.json", manifest)
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_RUNS.pop(run_id, None)


def run_simulation(settings: Settings, model_path: str, timeout_seconds: float | None = None) -> dict:
    source = Path(model_path).expanduser().resolve(strict=True)
    if not source.is_file() or not _within(source, settings.allowed_model_roots):
        raise ValueError("Model must be a file within a configured model root")
    if not settings.executable.is_file():
        raise FileNotFoundError(f"SES executable not found: {settings.executable}")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    run_dir = settings.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    staged = run_dir / source.name
    shutil.copy2(source, staged)
    started = datetime.now(timezone.utc)
    manifest = {
        "run_id": run_id,
        "state": "running",
        "started_at": started.isoformat(),
        "source_model": str(source),
        "staged_model": str(staged),
        "input_sha256": sha256_file(staged),
        "executable": str(settings.executable),
        "executable_sha256": sha256_file(settings.executable),
        "invocation": [str(settings.executable), str(staged)],
    }
    _write_manifest(run_dir / "manifest.json", manifest)
    timeout = timeout_seconds if timeout_seconds is not None else settings.timeout_seconds
    try:
        process = subprocess.Popen(
            [str(settings.executable), str(staged)],
            cwd=run_dir,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            # SES41 is a legacy QuickWin GUI-subsystem executable. On current
            # Windows, CREATE_NO_WINDOW/hidden launch modes can fail even when
            # ordinary direct execution succeeds.
            creationflags=0,
        )
    except OSError as exc:
        manifest.update(state="failed", error=f"Windows could not start SES: {exc}", winerror=getattr(exc, "winerror", None))
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        _write_manifest(run_dir / "manifest.json", manifest)
        return manifest

    manifest["pid"] = process.pid
    cancelled = threading.Event()
    with _ACTIVE_LOCK:
        _ACTIVE_RUNS[run_id] = (process, cancelled)
    _write_manifest(run_dir / "manifest.json", manifest)
    threading.Thread(
        target=_finalize_run,
        args=(run_id, run_dir, manifest, process, cancelled, timeout),
        name=f"ses-run-{run_id}",
        daemon=True,
    ).start()
    return manifest.copy()


def list_run_artifacts(settings: Settings, run_id: str) -> dict:
    manifest = _load_manifest(settings, run_id)
    return {"run_id": run_id, "state": manifest["state"], "artifacts": manifest.get("artifacts", [])}


def get_run_status(settings: Settings, run_id: str, log_tail_chars: int = 4000) -> dict:
    """Return bounded, persisted status for a managed SES run."""
    if not 0 <= log_tail_chars <= 16000:
        raise ValueError("log_tail_chars must be between 0 and 16000")
    manifest = _load_manifest(settings, run_id)
    started = datetime.fromisoformat(manifest["started_at"])
    finished_text = manifest.get("finished_at")
    observed_end = datetime.fromisoformat(finished_text) if finished_text else datetime.now(timezone.utc)
    elapsed = max(0.0, (observed_end - started).total_seconds())
    state = manifest.get("state", "unknown")
    with _ACTIVE_LOCK:
        active = _ACTIVE_RUNS.get(run_id)
    liveness_verified = active is not None
    process_alive = active[0].poll() is None if active else None
    return {
        "run_id": run_id,
        "state": state,
        "terminal": state in {"succeeded", "failed", "timed_out", "cancelled"},
        "started_at": manifest["started_at"],
        "finished_at": finished_text,
        "elapsed_seconds": elapsed,
        "return_code": manifest.get("return_code"),
        "completion_marker_found": manifest.get("completion_marker_found"),
        "verification_error_count": manifest.get("verification_error_count"),
        "fatal_marker_found": manifest.get("fatal_marker_found"),
        "error": manifest.get("error"),
        "stdout_tail": manifest.get("stdout", "")[-log_tail_chars:] if log_tail_chars else "",
        "stderr_tail": manifest.get("stderr", "")[-log_tail_chars:] if log_tail_chars else "",
        "artifact_count": len(manifest.get("artifacts", [])),
        "status_basis": "persisted run manifest",
        "process_liveness_verified": liveness_verified,
        "process_alive": process_alive,
    }


def cancel_run(settings: Settings, run_id: str) -> dict:
    """Cancel only a currently active process launched for the requested run."""
    manifest = _load_manifest(settings, run_id)
    if manifest.get("state") in {"succeeded", "failed", "timed_out", "cancelled"}:
        return {"run_id": run_id, "state": manifest["state"], "cancel_requested": False, "terminal": True}
    with _ACTIVE_LOCK:
        active = _ACTIVE_RUNS.get(run_id)
    if active is None:
        raise RuntimeError("Run is not active in this server process; no process was stopped")
    process, cancelled = active
    if process.poll() is not None:
        return {"run_id": run_id, "state": "finishing", "cancel_requested": False, "terminal": False}
    cancelled.set()
    process.terminate()
    return {"run_id": run_id, "state": "cancellation_requested", "cancel_requested": True, "terminal": False}

