import json
from pathlib import Path

import pytest

import ses_mcp.runner as runner
from ses_mcp.config import Settings
from ses_mcp.runner import FATAL_MARKER, VERIFICATION_MARKER, cancel_run, get_run_status, list_run_artifacts


def test_rejects_invalid_run_id(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    with pytest.raises(ValueError):
        list_run_artifacts(settings, "../escape")


def test_lists_manifest_artifacts(tmp_path: Path) -> None:
    run_id = "20261113T120000Z-1234abcd"
    run_dir = tmp_path / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps({"state": "failed", "artifacts": [{"name": "x.TMP"}]}))
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    assert list_run_artifacts(settings, run_id)["artifacts"] == [{"name": "x.TMP"}]


def test_zero_verification_errors_is_not_fatal() -> None:
    text = "END OF SES INPUT VERIFICATION.   0 ERRORS WERE FOUND."
    assert int(VERIFICATION_MARKER.search(text).group(1)) == 0
    assert FATAL_MARKER.search(text) is None


def test_reads_bounded_terminal_run_status(tmp_path: Path) -> None:
    run_id = "20261113T120000Z-1234abcd"
    run_dir = tmp_path / "runs" / run_id
    run_dir.mkdir(parents=True)
    manifest = {
        "run_id": run_id,
        "state": "succeeded",
        "started_at": "2026-11-13T12:00:00+00:00",
        "finished_at": "2026-11-13T12:00:02.500000+00:00",
        "return_code": 100,
        "completion_marker_found": True,
        "verification_error_count": 0,
        "fatal_marker_found": False,
        "stdout": "0123456789",
        "stderr": "",
        "artifacts": [{"name": "normal.PRN"}],
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    status = get_run_status(settings, run_id, log_tail_chars=4)
    assert status["terminal"] is True
    assert status["elapsed_seconds"] == 2.5
    assert status["stdout_tail"] == "6789"
    assert status["artifact_count"] == 1
    assert status["process_liveness_verified"] is False


def test_rejects_unbounded_status_log_request(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    with pytest.raises(ValueError):
        get_run_status(settings, "20261113T120000Z-1234abcd", log_tail_chars=16001)


def test_cancel_stops_only_registered_run_process(tmp_path: Path) -> None:
    class FakeProcess:
        def __init__(self) -> None:
            self.terminated = False

        def poll(self):
            return None

        def terminate(self) -> None:
            self.terminated = True

    run_id = "20261113T120000Z-1234abcd"
    run_dir = tmp_path / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps({
        "run_id": run_id,
        "state": "running",
        "started_at": "2026-11-13T12:00:00+00:00",
    }), encoding="utf-8")
    process = FakeProcess()
    event = runner.threading.Event()
    runner._ACTIVE_RUNS[run_id] = (process, event)
    try:
        result = cancel_run(Settings(tmp_path, tmp_path / "runs", (tmp_path,)), run_id)
    finally:
        runner._ACTIVE_RUNS.pop(run_id, None)
    assert result["cancel_requested"] is True
    assert process.terminated is True
    assert event.is_set() is True

