import csv
import json
from pathlib import Path

from ses_mcp.config import Settings
from ses_mcp import reports


def _settings(tmp_path: Path) -> Settings:
    return Settings(tmp_path, tmp_path / "runs", (tmp_path,))


def test_exports_network_screening_as_json_and_csv(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(reports, "rank_time_history_extrema", lambda *args, **kwargs: {
        "run_id": "20261113T120000Z-1234abcd",
        "quantity": "dry_bulb_temperature",
        "direction": "maximum",
        "rankings": [{
            "rank": 1, "section_id": 313, "partition": "313-313-5",
            "unit": "DEG F", "value": 1001.908, "time_seconds": 100.0,
            "sample_count": 101, "provenance": {"artifact": "R02.PRN", "line": 307578},
        }],
    })
    result = reports.export_screening_report(
        _settings(tmp_path), "20261113T120000Z-1234abcd", "dry_bulb_temperature"
    )
    assert result["report_type"] == "network_extrema_ranking"
    assert result["returned_rows"] == 1
    report_dir = Path(result["report_directory"])
    payload = json.loads((report_dir / "screening-report.json").read_text(encoding="utf-8"))
    assert payload["analysis"]["rankings"][0]["partition"] == "313-313-5"
    with (report_dir / "screening-report.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["value"] == "1001.908"
    assert rows[0]["artifact"] == "R02.PRN"
    assert all(item["sha256"] for item in result["files"])


def test_exports_spatial_comparison_columns(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(reports, "compare_partition_extrema", lambda *args, **kwargs: {
        "rankings": [{
            "rank": 1, "section_id": 313, "partition": "313-313-5", "unit": "DEG F",
            "baseline": {"value": 1000.0, "time_seconds": 100.0, "provenance": {"artifact": "base.PRN", "line": 10}},
            "candidate": {"value": 1300.0, "time_seconds": 100.0, "provenance": {"artifact": "case.PRN", "line": 11}},
            "absolute_change": 300.0,
        }],
    })
    result = reports.export_screening_report(
        _settings(tmp_path), "20261113T120000Z-1234abcd", "dry_bulb_temperature",
        candidate_run_id="20261113T120100Z-1234abce",
    )
    assert result["report_type"] == "partition_extrema_comparison"
    csv_path = Path(result["report_directory"]) / "screening-report.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["absolute_change"] == "300.0"
    assert rows[0]["candidate_artifact"] == "case.PRN"


def test_rejects_excessive_report_rows(tmp_path: Path) -> None:
    try:
        reports.export_screening_report(
            _settings(tmp_path), "20261113T120000Z-1234abcd",
            "dry_bulb_temperature", limit=101,
        )
    except ValueError as exc:
        assert "limit" in str(exc)
    else:
        raise AssertionError("Expected bounded report limit failure")


def test_lists_and_reads_managed_reports_with_bounded_rows(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    report_id = "20260101T000000Z-1234abcd"
    report_dir = settings.run_root / "reports" / report_id
    report_dir.mkdir(parents=True)
    payload = {
        "report_id": report_id,
        "report_type": "network_extrema_ranking",
        "created_at": "2026-11-13T15:39:02+00:00",
        "analysis": {
            "run_id": "20261113T120000Z-1234abcd",
            "quantity": "dry_bulb_temperature",
            "rankings": [{"rank": 1}, {"rank": 2}],
        },
        "disclaimer": "test",
    }
    (report_dir / "screening-report.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (report_dir / "screening-report.csv").write_text("rank\n1\n2\n", encoding="utf-8")

    listing = reports.list_screening_reports(settings)
    assert listing["total"] == 1
    assert listing["reports"][0]["report_id"] == report_id
    assert listing["reports"][0]["returned_rows"] == 2

    result = reports.read_screening_report(settings, report_id, row_limit=1)
    assert result["row_count"] == 2
    assert result["returned_rows"] == 1
    assert result["truncated"] is True
    assert len(result["files"]) == 2
    assert all(item["sha256"] for item in result["files"])


def test_rejects_report_id_path_traversal(tmp_path: Path) -> None:
    try:
        reports.read_screening_report(_settings(tmp_path), "../screening-report")
    except ValueError as exc:
        assert "report ID" in str(exc)
    else:
        raise AssertionError("Expected invalid report ID failure")
