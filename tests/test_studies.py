import json
from pathlib import Path

import pytest

import ses_mcp.studies as studies
from ses_mcp.config import Settings


@pytest.mark.usefixtures('local_ses_samples')
def test_parameter_study_is_bounded_and_persisted(tmp_path: Path, monkeypatch) -> None:
    class DeferredThread:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self) -> None:
            pass

    monkeypatch.setattr(studies.threading, "Thread", DeferredThread)
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    result = studies.run_parameter_study(settings, str(baseline), [0.1, 0.2], 60.0)
    assert result["execution_policy"] == "sequential"
    assert [case["value"] for case in result["cases"]] == [0.1, 0.2]
    status = studies.get_parameter_study_status(settings, result["study_id"])
    assert status["state"] == "running"
    assert status["terminal"] is False
    assert status["completed_cases"] == 0


@pytest.mark.usefixtures('local_ses_samples')
def test_parameter_study_rejects_duplicate_or_excessive_values(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    with pytest.raises(ValueError, match="unique"):
        studies.run_parameter_study(settings, str(baseline), [0.1, 0.1])
    with pytest.raises(ValueError, match="between 2 and 10"):
        studies.run_parameter_study(settings, str(baseline), [0.01] * 11)


def test_reads_completed_parameter_study_manifest(tmp_path: Path) -> None:
    study_id = "20261113T120000Z-1234abcd"
    study_dir = tmp_path / "runs" / "studies" / study_id
    study_dir.mkdir(parents=True)
    (study_dir / "study.json").write_text(json.dumps({
        "study_id": study_id,
        "state": "completed",
        "cases": [
            {"case": 1, "state": "succeeded", "run_id": "run-1"},
            {"case": 2, "state": "succeeded", "run_id": "run-2"},
        ],
    }), encoding="utf-8")
    status = studies.get_parameter_study_status(Settings(tmp_path, tmp_path / "runs", (tmp_path,)), study_id)
    assert status["terminal"] is True
    assert status["completed_cases"] == 2


@pytest.mark.usefixtures('local_ses_samples')
def test_fire_parameter_study_is_bounded_and_persisted(tmp_path: Path, monkeypatch) -> None:
    class DeferredThread:
        def __init__(self, *args, **kwargs) -> None:
            pass
        def start(self) -> None:
            pass
    monkeypatch.setattr(studies.threading, "Thread", DeferredThread)
    baseline = Path("SES Version 4.1/Samples/R02.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    result = studies.run_fire_parameter_study(
        settings, str(baseline), 1, [20_000_000.0, 30_000_000.0, 40_000_000.0]
    )
    assert result["parameter"] == "fire_sensible_heat_btu_per_hr"
    assert result["heat_source_index"] == 1
    assert len(result["cases"]) == 3


@pytest.mark.usefixtures('local_ses_samples')
def test_fire_study_rejects_unknown_source(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/R02.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    with pytest.raises(ValueError, match="heat_source_index"):
        studies.run_fire_parameter_study(settings, str(baseline), 2, [20_000_000.0, 30_000_000.0])


def test_summarizes_completed_study_and_peak_trend(tmp_path: Path, monkeypatch) -> None:
    study_id = "20261113T120000Z-1234abcd"
    study_dir = tmp_path / "runs" / "studies" / study_id
    study_dir.mkdir(parents=True)
    (study_dir / "study.json").write_text(json.dumps({
        "study_id": study_id, "state": "completed", "parameter": "fire_sensible_heat_btu_per_hr",
        "cases": [
            {"case": 1, "value": 20.0, "state": "succeeded", "scenario_id": "s1", "run_id": "r1"},
            {"case": 2, "value": 30.0, "state": "succeeded", "scenario_id": "s2", "run_id": "r2"},
        ],
    }), encoding="utf-8")
    def fake_analysis(settings, run_id, *args, **kwargs):
        value = 200.0 if run_id == "r1" else 300.0
        return {
            "maximum": {"value": value, "time_seconds": 100},
            "minimum": {"value": 80, "time_seconds": 0},
            "threshold": {"reached": True, "first_time_seconds": 10},
            "sample_count": 101,
        }
    monkeypatch.setattr(studies, "analyze_time_history", fake_analysis)
    result = studies.summarize_parameter_study(
        Settings(tmp_path, tmp_path / "runs", (tmp_path,)), study_id,
        "dry_bulb_temperature", 313, "313-313-5", threshold=150,
    )
    assert result["successful_cases"] == 2
    assert result["maximum_trend_by_parameter"] == "nondecreasing"
    assert result["cases"][1]["maximum"]["value"] == 300.0
