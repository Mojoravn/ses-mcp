from pathlib import Path
import json

from ses_mcp.config import Settings
from ses_mcp.results import analyze_time_history, compare_partition_extrema, compare_result_sets, compare_time_histories, parse_detailed_results, parse_summary_results, rank_time_history_extrema


SAMPLE = """
SUMMARY OF SIMULATION FROM    270.00 TO    360.00 SECONDS
(TUNNEL) WEST PORTAL TO 1100 FT - ROUTE 1 FROM NODE 1 TO NODE 3
AIR FLOW RATE ( CFM ) 1 - 1 447888. 302.1 26405. 277.7 166309. 0.
AIR VELOCITY ( FPM ) 1 - 1 1493. 302.1 88. 277.7 554. 0.
DRY-BULB TEMPERATURE ( DEG F ) 1 - 1 - 1 93.2 301.3 90.0 270.0 90.3 0.0
"""


def test_parses_summary_quantities_with_provenance() -> None:
    parsed = parse_summary_results(SAMPLE, "normal.PRN")
    assert [item["quantity"] for item in parsed] == [
        "air_flow_rate",
        "air_velocity",
        "dry_bulb_temperature",
    ]
    assert parsed[0]["unit"] == "CFM"
    assert parsed[0]["partition"] == "1-1"
    assert parsed[0]["maximum"] == {"value": 447888.0, "time_seconds": 302.1}
    assert parsed[0]["average"] == {"positive": 166309.0, "negative": 0.0}
    assert parsed[0]["entity"]["description"] == "WEST PORTAL TO 1100 FT - ROUTE 1"
    assert parsed[0]["provenance"]["artifact"] == "normal.PRN"


def test_ignores_incomplete_result_rows() -> None:
    assert parse_summary_results(SAMPLE.replace("166309. 0.", "166309.")) == parse_summary_results(SAMPLE)[1:]


def test_compares_only_exactly_matching_results() -> None:
    baseline = parse_summary_results(SAMPLE)
    candidate = parse_summary_results(SAMPLE.replace("447888.", "500000.").replace("93.2", "95.2"))
    result = compare_result_sets(baseline, candidate)
    assert result["compatible_matches"] == 3
    airflow = result["comparisons"][0]
    assert airflow["metrics"]["maximum"]["absolute_change"] == 52112.0
    assert airflow["metrics"]["maximum"]["percentage_change"] is not None
    temperature = next(item for item in result["comparisons"] if item["quantity"] == "dry_bulb_temperature")
    assert temperature["metrics"]["maximum"]["absolute_change"] == 2.0
    assert temperature["metrics"]["maximum"]["percentage_change"] is None
    assert "Fahrenheit" in temperature["metrics"]["maximum"]["percentage_omitted_reason"]


def test_reports_unmatched_entities_without_comparing_them() -> None:
    baseline = parse_summary_results(SAMPLE)
    candidate = parse_summary_results(SAMPLE.replace("FROM NODE 1 TO NODE 3", "FROM NODE 1 TO NODE 4"))
    result = compare_result_sets(baseline, candidate)
    assert result["compatible_matches"] == 0
    assert result["missing_in_candidate"] == 3
    assert result["missing_in_baseline"] == 3


def test_parses_filtered_detailed_time_history_with_provenance() -> None:
    text = """
TIME     10.00 SECONDS                           2 TRAIN(S) ARE OPERATIONAL
  820.2  313 -314     (TUNNEL)                  Fire tunnel
         313 -314 -  1          10.5           0.0          120.00       40.0     250000.0     625.0
         313 -314 -  2          11.5           0.0          121.00       41.0
TIME     11.00 SECONDS                           2 TRAIN(S) ARE OPERATIONAL
  820.2  313 -314     (TUNNEL)                  Fire tunnel
         313 -314 -  1          12.5           0.0          122.00       42.0     260000.0     650.0
"""
    parsed, total = parse_detailed_results(
        text, "R02.PRN", quantity="dry_bulb_temperature", section_id=313, time_from=11.0, limit=10
    )
    assert total == 1
    assert parsed[0]["value"] == 122.0
    assert parsed[0]["unit"] == "DEG F"
    assert parsed[0]["partition"] == "313-314-1"
    assert parsed[0]["provenance"]["line"] == 8


def test_detailed_airflow_exists_only_on_rows_that_print_it() -> None:
    text = """
TIME      1.00 SECONDS
  820.2  313 -314     (TUNNEL)                  Fire tunnel
         313 -314 -  1          10.5           0.0          120.00       40.0     250000.0     625.0
         313 -314 -  2          11.5           0.0          121.00       41.0
"""
    parsed, total = parse_detailed_results(text, quantity="air_flow_rate")
    assert total == 1
    assert parsed[0]["value"] == 250000.0


def test_parses_instantaneous_thermodynamic_subsegment_history() -> None:
    text = """
TIME     10.00 SECONDS
INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT
313 -313 -  5  9049.  0.02  0.02  0.0000182  2.704  0.000  0.23664E+03  503.99  0.010350
"""
    parsed, total = parse_detailed_results(text, quantity="dry_bulb_temperature", section_id=313)
    assert total == 1
    assert parsed[0]["value"] == 503.99
    assert parsed[0]["partition"] == "313-313-5"
    backward, count = parse_detailed_results(text, quantity="backward_end_air_flow", section_id=313)
    assert count == 1
    assert backward[0]["value"] == 0.02
    assert backward[0]["unit"] == "FT3/SEC"


def test_analyzes_extrema_and_first_threshold_time(tmp_path: Path) -> None:
    run_id = "20261113T120000Z-1234abcd"
    run_dir = tmp_path / "runs" / run_id
    run_dir.mkdir(parents=True)
    rows = []
    for time, temperature in ((10, 100), (11, 150), (12, 220)):
        rows.extend([
            f"TIME {time}.00 SECONDS",
            "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT",
            f"313 -313 - 5 9049. 1. 1. 0.001 2. 0. 1000. {temperature}. 0.01",
        ])
    (run_dir / "x.PRN").write_text("\n".join(rows), encoding="windows-1252")
    (run_dir / "manifest.json").write_text(json.dumps({
        "state": "succeeded", "artifacts": [{"name": "x.PRN"}],
    }), encoding="utf-8")
    result = analyze_time_history(
        Settings(tmp_path, tmp_path / "runs", (tmp_path,)), run_id,
        "dry_bulb_temperature", 313, "313-313-5", threshold=200,
    )
    assert result["maximum"]["value"] == 220
    assert result["maximum"]["time_seconds"] == 12
    assert result["threshold"]["first_time_seconds"] == 12


def test_compares_exact_detailed_samples_and_threshold_timing(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    run_ids = ("20261113T120000Z-1234abcd", "20261113T120100Z-1234abce")
    series = ((100, 210, 300), (90, 150, 250))
    for run_id, temperatures in zip(run_ids, series):
        run_dir = settings.run_root / run_id
        run_dir.mkdir(parents=True)
        rows = []
        for sample_time, temperature in zip((10, 11, 12), temperatures):
            rows.extend([
                f"TIME {sample_time}.00 SECONDS",
                "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT",
                f"313 -313 - 5 9049. 1. 1. 0.001 2. 0. 1000. {temperature}. 0.01",
            ])
        (run_dir / "x.PRN").write_text("\n".join(rows), encoding="windows-1252")
        (run_dir / "manifest.json").write_text(json.dumps({
            "state": "succeeded", "artifacts": [{"name": "x.PRN"}],
        }), encoding="utf-8")
    result = compare_time_histories(
        settings, run_ids[0], run_ids[1], "dry_bulb_temperature",
        313, "313-313-5", threshold=200,
    )
    assert result["matched_sample_count"] == 3
    assert result["largest_absolute_change"]["absolute_change"] == -60
    assert result["threshold_comparison"]["time_change_seconds"] == 1
    assert "no interpolation" in result["comparison_method"].lower()


def test_ranks_partition_extrema_with_provenance(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    run_id = "20261113T120000Z-1234abcd"
    run_dir = settings.run_root / run_id
    run_dir.mkdir(parents=True)
    rows = []
    for sample_time, first, second in ((10, 100, 300), (11, 250, 200)):
        rows.extend([
            f"TIME {sample_time}.00 SECONDS",
            "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT",
            f"313 -313 - 1 9049. 1. 1. 0.001 2. 0. 1000. {first}. 0.01",
            f"314 -314 - 1 9049. 1. 1. 0.001 2. 0. 1000. {second}. 0.01",
        ])
    (run_dir / "x.PRN").write_text("\n".join(rows), encoding="windows-1252")
    (run_dir / "manifest.json").write_text(json.dumps({
        "state": "succeeded", "artifacts": [{"name": "x.PRN"}],
    }), encoding="utf-8")
    result = rank_time_history_extrema(
        settings, run_id, "dry_bulb_temperature", limit=2,
    )
    assert result["partition_count"] == 2
    assert result["rankings"][0]["partition"] == "314-314-1"
    assert result["rankings"][0]["value"] == 300
    assert result["rankings"][0]["time_seconds"] == 10
    assert result["rankings"][0]["provenance"]["artifact"] == "x.PRN"


def test_rejects_invalid_network_ranking_direction(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    run_id = "20261113T120000Z-1234abcd"
    run_dir = settings.run_root / run_id
    run_dir.mkdir(parents=True)
    rows = ["TIME 1.00 SECONDS", "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT"]
    (run_dir / "x.PRN").write_text("\n".join(rows), encoding="windows-1252")
    (run_dir / "manifest.json").write_text(json.dumps({
        "state": "succeeded", "artifacts": [{"name": "x.PRN"}],
    }), encoding="utf-8")
    try:
        rank_time_history_extrema(settings, run_id, "dry_bulb_temperature", "largest")
    except ValueError as exc:
        assert "direction" in str(exc)
    else:
        raise AssertionError("Expected bounded ranking failure")


def test_ranks_changes_in_partition_extrema(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    run_ids = ("20261113T120000Z-1234abcd", "20261113T120100Z-1234abce")
    values = (((100, 200), (150, 250)), ((110, 260), (400, 300)))
    for run_id, run_values in zip(run_ids, values):
        run_dir = settings.run_root / run_id
        run_dir.mkdir(parents=True)
        rows = []
        for sample_time, temperatures in zip((10, 11), run_values):
            rows.extend([
                f"TIME {sample_time}.00 SECONDS",
                "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT",
                f"313 -313 - 1 1. 1. 1. 0. 0. 0. 1. {temperatures[0]}. 0.01",
                f"314 -314 - 1 1. 1. 1. 0. 0. 0. 1. {temperatures[1]}. 0.01",
            ])
        (run_dir / "x.PRN").write_text("\n".join(rows), encoding="windows-1252")
        (run_dir / "manifest.json").write_text(json.dumps({
            "state": "succeeded", "artifacts": [{"name": "x.PRN"}],
        }), encoding="utf-8")
    result = compare_partition_extrema(
        settings, run_ids[0], run_ids[1], "dry_bulb_temperature", limit=2,
    )
    assert result["compatible_partitions"] == 2
    assert result["rankings"][0]["partition"] == "313-313-1"
    assert result["rankings"][0]["absolute_change"] == 250
    assert result["rankings"][0]["baseline"]["value"] == 150
    assert result["rankings"][0]["candidate"]["value"] == 400
    assert "need not occur at the same time" in result["comparison_method"]
