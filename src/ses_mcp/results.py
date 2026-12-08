from __future__ import annotations

import json
import re
from pathlib import Path

from .config import Settings

_RUN_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
_WINDOW = re.compile(r"SUMMARY OF SIMULATION FROM\s+([-+0-9.EeDd]+)\s+TO\s+([-+0-9.EeDd]+)\s+SECONDS", re.I)
_ENTITY = re.compile(r"^\(([^)]+)\)\s+(.+?)\s+FROM NODE\s+(\d+)\s+TO NODE\s+(\d+)\s*$", re.I)
_RESULT = re.compile(
    r"^(AIR FLOW RATE|AIR VELOCITY|DRY-BULB TEMPERATURE)\s+"
    r"\(\s*([^)]+?)\s*\)\s+((?:\d+\s*-\s*){1,2}\d+)\s+(.+?)\s*$",
    re.I,
)
_NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][-+]?\d+)?")
_TIME_ROW = re.compile(r"^TIME\s+([-+0-9.EeDd]+)\s+SECONDS", re.I)
_DETAIL_ENTITY = re.compile(r"^\s*([-+0-9.EeDd]+)\s+(\d+)\s*-\s*(\d+)\s+\(([^)]+)\)\s+(.+?)\s*$")
_DETAIL_PARTITION = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*-\s*(\d+)\s+(.+?)\s*$")

_QUANTITY = {
    "AIR FLOW RATE": "air_flow_rate",
    "AIR VELOCITY": "air_velocity",
    "DRY-BULB TEMPERATURE": "dry_bulb_temperature",
}


def _number(value: str) -> float:
    return float(value.replace("D", "E").replace("d", "e"))


def parse_summary_results(text: str, artifact_name: str = "output.PRN") -> list[dict]:
    results: list[dict] = []
    window: tuple[float, float] | None = None
    entity: dict | None = None
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if match := _WINDOW.search(line):
            window = (_number(match.group(1)), _number(match.group(2)))
            entity = None
            continue
        if match := _ENTITY.match(line):
            entity = {
                "type": match.group(1).strip().lower(),
                "description": match.group(2).strip(),
                "from_node": int(match.group(3)),
                "to_node": int(match.group(4)),
            }
            continue
        match = _RESULT.match(line)
        if not match or window is None or entity is None:
            continue
        values = [_number(item) for item in _NUMBER.findall(match.group(4))]
        if len(values) != 6:
            continue
        quantity = _QUANTITY[match.group(1).upper()]
        partition = re.sub(r"\s+", "", match.group(3))
        results.append({
            "quantity": quantity,
            "unit": match.group(2).strip().upper(),
            "partition": partition,
            "entity": entity.copy(),
            "summary_window_seconds": {"from": window[0], "to": window[1]},
            "maximum": {"value": values[0], "time_seconds": values[1]},
            "minimum": {"value": values[2], "time_seconds": values[3]},
            "average": {"positive": values[4], "negative": values[5]},
            "provenance": {"artifact": artifact_name, "line": line_number},
        })
    return results


def parse_detailed_results(
    text: str,
    artifact_name: str = "output.PRN",
    quantity: str | None = None,
    section_id: int | None = None,
    partition: str | None = None,
    time_from: float | None = None,
    time_to: float | None = None,
    limit: int = 1000,
) -> tuple[list[dict], int]:
    quantities = {
        "sensible_heat_load": (0, "BTU/SEC"),
        "latent_heat_load": (1, "BTU/SEC"),
        "dry_bulb_temperature": (2, "DEG F"),
        "relative_humidity": (3, "PERCENT"),
        "air_flow_rate": (4, "CFM"),
        "air_velocity": (5, "FPM"),
    }
    thermo_quantities = {
        "effective_air_volume": (0, "FT3"),
        "backward_end_air_flow": (1, "FT3/SEC"),
        "forward_end_air_flow": (2, "FT3/SEC"),
        "sensible_heat_load": (4, "BTU/SEC"),
        "latent_heat_load": (5, "BTU/SEC"),
        "reynolds_number": (6, "DIMENSIONLESS"),
        "dry_bulb_temperature": (7, "DEG F"),
        "humidity_ratio": (8, "LB/LB"),
    }
    if quantity is not None and quantity not in quantities | thermo_quantities:
        raise ValueError(f"Unsupported detailed quantity: {quantity}")
    normalized_partition = re.sub(r"\s+", "", partition) if partition else None
    current_time = None
    entity = None
    thermo_mode = False
    returned: list[dict] = []
    total = 0
    for line_number, line in enumerate(text.splitlines(), 1):
        if match := _TIME_ROW.match(line):
            current_time = _number(match.group(1))
            entity = None
            thermo_mode = False
            continue
        if "INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT" in line:
            thermo_mode = True
            entity = None
            continue
        if match := _DETAIL_ENTITY.match(line):
            entity = {
                "length_ft": _number(match.group(1)),
                "from_node": int(match.group(2)),
                "to_node": int(match.group(3)),
                "type": match.group(4).strip().lower(),
                "description": match.group(5).strip(),
            }
            continue
        match = _DETAIL_PARTITION.match(line)
        if not match or current_time is None:
            continue
        values = [_number(item) for item in _NUMBER.findall(match.group(4))]
        if thermo_mode and len(values) == 9:
            row_partition = f"{int(match.group(1))}-{int(match.group(2))}-{int(match.group(3))}"
            if section_id is not None and int(match.group(1)) != section_id:
                continue
            if normalized_partition and row_partition != normalized_partition:
                continue
            if time_from is not None and current_time < time_from or time_to is not None and current_time > time_to:
                continue
            selected = thermo_quantities.items() if quantity is None else ([(quantity, thermo_quantities[quantity])] if quantity in thermo_quantities else [])
            for name, (value_index, unit) in selected:
                total += 1
                if len(returned) < limit:
                    returned.append({
                        "time_seconds": current_time, "quantity": name, "unit": unit,
                        "value": values[value_index], "partition": row_partition,
                        "entity": {"section_id": int(match.group(1)), "type": "subsegment"},
                        "source_table": "instantaneous_thermodynamic_characteristics",
                        "provenance": {"artifact": artifact_name, "line": line_number},
                    })
            continue
        if entity is None or len(values) not in {4, 6}:
            continue
        row_partition = f"{int(match.group(1))}-{int(match.group(2))}-{int(match.group(3))}"
        if section_id is not None and int(match.group(1)) != section_id:
            continue
        if normalized_partition and row_partition != normalized_partition:
            continue
        if time_from is not None and current_time < time_from:
            continue
        if time_to is not None and current_time > time_to:
            continue
        selected = quantities.items() if quantity is None else [(quantity, quantities[quantity])]
        for name, (value_index, unit) in selected:
            if value_index >= len(values):
                continue
            total += 1
            if len(returned) < limit:
                returned.append({
                    "time_seconds": current_time,
                    "quantity": name,
                    "unit": unit,
                    "value": values[value_index],
                    "partition": row_partition,
                    "entity": entity.copy(),
                    "source_table": "instantaneous_section_characteristics",
                    "provenance": {"artifact": artifact_name, "line": line_number},
                })
    return returned, total


def read_run_results(
    settings: Settings,
    run_id: str,
    quantity: str | None = None,
    partition: str | None = None,
    limit: int = 100,
) -> dict:
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid run ID")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    run_dir = (settings.run_root / run_id).resolve()
    if settings.run_root.resolve() not in run_dir.parents or not run_dir.is_dir():
        raise FileNotFoundError("Run not found")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    prn_names = [item["name"] for item in manifest.get("artifacts", []) if Path(item["name"]).suffix.upper() == ".PRN"]
    if not prn_names:
        raise FileNotFoundError("Run has no formatted .PRN result artifact")
    prn = run_dir / prn_names[0]
    parsed = parse_summary_results(prn.read_text(encoding="windows-1252", errors="replace"), prn.name)
    if quantity:
        parsed = [item for item in parsed if item["quantity"] == quantity]
    if partition:
        normalized = re.sub(r"\s+", "", partition)
        parsed = [item for item in parsed if item["partition"] == normalized]
    total = len(parsed)
    return {
        "run_id": run_id,
        "run_state": manifest["state"],
        "supported_quantities": sorted(set(_QUANTITY.values())),
        "total_matching": total,
        "returned": min(total, limit),
        "truncated": total > limit,
        "results": parsed[:limit],
        "warnings": [
            "Only SES summary-table values are parsed; detailed time-series output is not yet supported.",
            "Original SES units and sign conventions are preserved without conversion.",
        ],
    }


def read_time_history(
    settings: Settings,
    run_id: str,
    quantity: str | None = None,
    section_id: int | None = None,
    partition: str | None = None,
    time_from: float | None = None,
    time_to: float | None = None,
    limit: int = 1000,
) -> dict:
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid run ID")
    if not 1 <= limit <= 10000:
        raise ValueError("limit must be between 1 and 10000")
    if time_from is not None and time_to is not None and time_from > time_to:
        raise ValueError("time_from must not exceed time_to")
    run_dir = (settings.run_root / run_id).resolve()
    if settings.run_root.resolve() not in run_dir.parents or not run_dir.is_dir():
        raise FileNotFoundError("Run not found")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("state") != "succeeded":
        raise ValueError("Detailed results are available only for succeeded runs")
    names = [item["name"] for item in manifest.get("artifacts", []) if Path(item["name"]).suffix.upper() == ".PRN"]
    if not names:
        raise FileNotFoundError("Run has no formatted .PRN result artifact")
    artifact = run_dir / names[0]
    results, total = parse_detailed_results(
        artifact.read_text(encoding="windows-1252", errors="replace"), artifact.name,
        quantity, section_id, partition, time_from, time_to, limit,
    )
    return {
        "run_id": run_id,
        "total_matching": total,
        "returned": len(results),
        "truncated": total > len(results),
        "results": results,
        "warnings": ["Detailed rows are reported in original SES units without interpolation or conversion."],
        "sign_convention": {
            "backward_end_air_flow": "Positive values leave the subsegment through its backward end; negative values enter.",
            "forward_end_air_flow": "Positive values leave the subsegment through its forward end; negative values enter.",
        },
    }


def analyze_time_history(
    settings: Settings,
    run_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    if threshold_direction not in {"above", "below"}:
        raise ValueError("threshold_direction must be 'above' or 'below'")
    history = read_time_history(
        settings, run_id, quantity, section_id, partition, time_from, time_to, 10000
    )
    if history["truncated"]:
        raise ValueError("More than 10000 samples match; narrow the time range")
    samples = history["results"]
    if not samples:
        raise ValueError("No detailed samples matched the requested quantity and location")
    maximum = max(samples, key=lambda item: item["value"])
    minimum = min(samples, key=lambda item: item["value"])
    threshold_result = None
    if threshold is not None:
        predicate = ((lambda value: value >= threshold) if threshold_direction == "above"
                     else (lambda value: value <= threshold))
        matches = [item for item in samples if predicate(item["value"])]
        threshold_result = {
            "threshold": threshold,
            "direction": threshold_direction,
            "reached": bool(matches),
            "first_time_seconds": matches[0]["time_seconds"] if matches else None,
            "first_value": matches[0]["value"] if matches else None,
            "matching_sample_count": len(matches),
        }
    return {
        "run_id": run_id,
        "quantity": quantity,
        "unit": samples[0]["unit"],
        "section_id": section_id,
        "partition": samples[0]["partition"],
        "sample_count": len(samples),
        "time_range_seconds": {"from": samples[0]["time_seconds"], "to": samples[-1]["time_seconds"]},
        "maximum": {"value": maximum["value"], "time_seconds": maximum["time_seconds"], "provenance": maximum["provenance"]},
        "minimum": {"value": minimum["value"], "time_seconds": minimum["time_seconds"], "provenance": minimum["provenance"]},
        "threshold": threshold_result,
        "engineering_validity_assessed": False,
    }


def _ranking_samples(
    settings: Settings,
    run_id: str,
    quantity: str,
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
) -> tuple[list[dict], str]:
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid run ID")
    if time_from is not None and time_to is not None and time_from > time_to:
        raise ValueError("time_from must not exceed time_to")
    run_dir = (settings.run_root / run_id).resolve()
    if settings.run_root.resolve() not in run_dir.parents or not run_dir.is_dir():
        raise FileNotFoundError("Run not found")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("state") != "succeeded":
        raise ValueError("Detailed results are available only for succeeded runs")
    names = [
        item["name"] for item in manifest.get("artifacts", [])
        if Path(item["name"]).suffix.upper() == ".PRN"
    ]
    if not names:
        raise FileNotFoundError("Run has no formatted .PRN result artifact")
    artifact = run_dir / names[0]
    samples, total = parse_detailed_results(
        artifact.read_text(encoding="windows-1252", errors="replace"),
        artifact.name, quantity, section_id, None, time_from, time_to, 1_000_000,
    )
    if total > len(samples):
        raise ValueError(
            "More than 1000000 detailed samples match; narrow the time range or section"
        )
    if not samples:
        raise ValueError("No detailed samples matched the requested quantity and scope")
    source_tables = {sample["source_table"] for sample in samples}
    if "instantaneous_thermodynamic_characteristics" in source_tables:
        samples = [
            sample for sample in samples
            if sample["source_table"] == "instantaneous_thermodynamic_characteristics"
        ]
        selected_source_table = "instantaneous_thermodynamic_characteristics"
    else:
        selected_source_table = "instantaneous_section_characteristics"
    return samples, selected_source_table


def _partition_extrema(samples: list[dict], direction: str) -> dict[str, dict]:
    grouped: dict[str, list[dict]] = {}
    for sample in samples:
        grouped.setdefault(sample["partition"], []).append(sample)
    selector = max if direction == "maximum" else min
    extrema = {}
    for partition, partition_samples in grouped.items():
        selected = selector(partition_samples, key=lambda item: item["value"])
        extrema[partition] = {
            "section_id": selected["entity"].get(
                "section_id", int(partition.split("-", 1)[0])
            ),
            "partition": partition,
            "value": selected["value"],
            "time_seconds": selected["time_seconds"],
            "sample_count": len(partition_samples),
            "unit": selected["unit"],
            "provenance": selected["provenance"],
        }
    return extrema


def rank_time_history_extrema(
    settings: Settings,
    run_id: str,
    quantity: str,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 10,
) -> dict:
    """Rank partitions by their sampled extrema over a selected time window."""
    if direction not in {"maximum", "minimum"}:
        raise ValueError("direction must be 'maximum' or 'minimum'")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    samples, selected_source_table = _ranking_samples(
        settings, run_id, quantity, time_from, time_to, section_id
    )
    units = {sample["unit"] for sample in samples}
    if len(units) != 1:
        raise ValueError("Detailed results use incompatible units")
    extrema = list(_partition_extrema(samples, direction).values())
    extrema.sort(key=lambda item: item["value"], reverse=direction == "maximum")
    ranked = extrema[:limit]
    for index, item in enumerate(ranked, 1):
        item["rank"] = index
    return {
        "run_id": run_id,
        "quantity": quantity,
        "unit": units.pop(),
        "direction": direction,
        "time_range_seconds": {"from": time_from, "to": time_to},
        "section_filter": section_id,
        "source_table": selected_source_table,
        "partition_count": len(extrema),
        "returned": len(ranked),
        "rankings": ranked,
        "method": "Per-partition extrema from sampled SES detailed output; no interpolation or unit conversion",
        "engineering_validity_assessed": False,
    }


def compare_partition_extrema(
    settings: Settings,
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 10,
) -> dict:
    """Rank changes in compatible per-partition extrema between two runs."""
    if direction not in {"maximum", "minimum"}:
        raise ValueError("direction must be 'maximum' or 'minimum'")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    baseline_samples, baseline_table = _ranking_samples(
        settings, baseline_run_id, quantity, time_from, time_to, section_id
    )
    candidate_samples, candidate_table = _ranking_samples(
        settings, candidate_run_id, quantity, time_from, time_to, section_id
    )
    if baseline_table != candidate_table:
        raise ValueError("Runs use incompatible detailed result tables")
    baseline = _partition_extrema(baseline_samples, direction)
    candidate = _partition_extrema(candidate_samples, direction)
    common = sorted(baseline.keys() & candidate.keys())
    comparisons = []
    for partition in common:
        before, after = baseline[partition], candidate[partition]
        if before["unit"] != after["unit"]:
            raise ValueError(f"Incompatible units at partition {partition}")
        comparisons.append({
            "rank": 0,
            "section_id": before["section_id"],
            "partition": partition,
            "unit": before["unit"],
            "baseline": {
                "value": before["value"], "time_seconds": before["time_seconds"],
                "sample_count": before["sample_count"], "provenance": before["provenance"],
            },
            "candidate": {
                "value": after["value"], "time_seconds": after["time_seconds"],
                "sample_count": after["sample_count"], "provenance": after["provenance"],
            },
            "absolute_change": round(after["value"] - before["value"], 12),
        })
    comparisons.sort(key=lambda item: abs(item["absolute_change"]), reverse=True)
    ranked = comparisons[:limit]
    for index, item in enumerate(ranked, 1):
        item["rank"] = index
    return {
        "baseline_run_id": baseline_run_id,
        "candidate_run_id": candidate_run_id,
        "quantity": quantity,
        "direction": direction,
        "time_range_seconds": {"from": time_from, "to": time_to},
        "section_filter": section_id,
        "source_table": baseline_table,
        "compatible_partitions": len(common),
        "missing_in_candidate": sorted(baseline.keys() - candidate.keys()),
        "missing_in_baseline": sorted(candidate.keys() - baseline.keys()),
        "returned": len(ranked),
        "rankings": ranked,
        "comparison_method": "Difference between each run's sampled per-partition extremum; extrema need not occur at the same time; no interpolation or unit conversion",
        "engineering_validity_assessed": False,
    }


def compare_time_histories(
    settings: Settings,
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    baseline = read_time_history(
        settings, baseline_run_id, quantity, section_id, partition, time_from, time_to, 10000
    )
    candidate = read_time_history(
        settings, candidate_run_id, quantity, section_id, partition, time_from, time_to, 10000
    )
    if baseline["truncated"] or candidate["truncated"]:
        raise ValueError("More than 10000 samples match; narrow the time range")
    before = {item["time_seconds"]: item for item in baseline["results"]}
    after = {item["time_seconds"]: item for item in candidate["results"]}
    common_times = sorted(before.keys() & after.keys())
    if not common_times:
        raise ValueError("The runs have no exactly matching sampled times for this location")
    units = {before[time]["unit"] for time in common_times} | {after[time]["unit"] for time in common_times}
    if len(units) != 1:
        raise ValueError("Detailed histories use incompatible units")
    changes = [
        {
            "time_seconds": sample_time,
            "baseline": before[sample_time]["value"],
            "candidate": after[sample_time]["value"],
            "absolute_change": after[sample_time]["value"] - before[sample_time]["value"],
        }
        for sample_time in common_times
    ]
    largest = max(changes, key=lambda item: abs(item["absolute_change"]))
    baseline_analysis = analyze_time_history(
        settings, baseline_run_id, quantity, section_id, partition,
        time_from, time_to, threshold, threshold_direction,
    )
    candidate_analysis = analyze_time_history(
        settings, candidate_run_id, quantity, section_id, partition,
        time_from, time_to, threshold, threshold_direction,
    )
    threshold_comparison = None
    if threshold is not None:
        baseline_time = baseline_analysis["threshold"]["first_time_seconds"]
        candidate_time = candidate_analysis["threshold"]["first_time_seconds"]
        threshold_comparison = {
            "threshold": threshold,
            "direction": threshold_direction,
            "baseline_first_time_seconds": baseline_time,
            "candidate_first_time_seconds": candidate_time,
            "time_change_seconds": candidate_time - baseline_time if baseline_time is not None and candidate_time is not None else None,
        }
    return {
        "baseline_run_id": baseline_run_id,
        "candidate_run_id": candidate_run_id,
        "quantity": quantity,
        "unit": units.pop(),
        "section_id": section_id,
        "partition": baseline_analysis["partition"],
        "matched_sample_count": len(common_times),
        "unmatched_baseline_samples": len(before.keys() - after.keys()),
        "unmatched_candidate_samples": len(after.keys() - before.keys()),
        "largest_absolute_change": largest,
        "baseline_maximum": baseline_analysis["maximum"],
        "candidate_maximum": candidate_analysis["maximum"],
        "threshold_comparison": threshold_comparison,
        "comparison_method": "Exact sampled-time match; no interpolation or unit conversion",
        "engineering_validity_assessed": False,
    }


def _result_key(item: dict) -> tuple:
    entity = item["entity"]
    window = item["summary_window_seconds"]
    return (
        item["quantity"],
        item["unit"],
        item["partition"],
        entity["type"],
        entity["description"],
        entity["from_node"],
        entity["to_node"],
        window["from"],
        window["to"],
    )


def compare_result_sets(baseline: list[dict], candidate: list[dict], limit: int = 100) -> dict:
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    baseline_map = {_result_key(item): item for item in baseline}
    candidate_map = {_result_key(item): item for item in candidate}
    common_keys = sorted(baseline_map.keys() & candidate_map.keys())
    comparisons = []
    for key in common_keys:
        before = baseline_map[key]
        after = candidate_map[key]
        metrics = {}
        for label, before_value, after_value in (
            ("maximum", before["maximum"]["value"], after["maximum"]["value"]),
            ("minimum", before["minimum"]["value"], after["minimum"]["value"]),
            ("average_positive", before["average"]["positive"], after["average"]["positive"]),
            ("average_negative", before["average"]["negative"], after["average"]["negative"]),
        ):
            delta = after_value - before_value
            percentage = None
            percentage_reason = None
            if before["quantity"] == "dry_bulb_temperature":
                percentage_reason = "Percentage change is not meaningful for Fahrenheit temperatures"
            elif before_value == 0:
                percentage_reason = "Baseline value is zero"
            else:
                percentage = delta / abs(before_value) * 100.0
            metrics[label] = {
                "baseline": before_value,
                "candidate": after_value,
                "absolute_change": delta,
                "percentage_change": percentage,
                "percentage_omitted_reason": percentage_reason,
            }
        metrics["maximum_time_seconds"] = {
            "baseline": before["maximum"]["time_seconds"],
            "candidate": after["maximum"]["time_seconds"],
            "absolute_change": after["maximum"]["time_seconds"] - before["maximum"]["time_seconds"],
        }
        metrics["minimum_time_seconds"] = {
            "baseline": before["minimum"]["time_seconds"],
            "candidate": after["minimum"]["time_seconds"],
            "absolute_change": after["minimum"]["time_seconds"] - before["minimum"]["time_seconds"],
        }
        comparisons.append({
            "quantity": before["quantity"],
            "unit": before["unit"],
            "partition": before["partition"],
            "entity": before["entity"],
            "summary_window_seconds": before["summary_window_seconds"],
            "metrics": metrics,
            "provenance": {"baseline": before["provenance"], "candidate": after["provenance"]},
        })
    missing_in_candidate = sorted(baseline_map.keys() - candidate_map.keys())
    missing_in_baseline = sorted(candidate_map.keys() - baseline_map.keys())
    total = len(comparisons)
    return {
        "compatible_matches": total,
        "returned": min(total, limit),
        "truncated": total > limit,
        "missing_in_candidate": len(missing_in_candidate),
        "missing_in_baseline": len(missing_in_baseline),
        "comparisons": comparisons[:limit],
        "percentage_convention": "(candidate - baseline) / abs(baseline) * 100",
    }


def compare_runs(
    settings: Settings,
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str | None = None,
    partition: str | None = None,
    limit: int = 100,
) -> dict:
    baseline = read_run_results(settings, baseline_run_id, quantity, partition, 1000)
    candidate = read_run_results(settings, candidate_run_id, quantity, partition, 1000)
    if baseline["run_state"] != "succeeded" or candidate["run_state"] != "succeeded":
        raise ValueError("Both runs must have succeeded before their results can be compared")
    if baseline["truncated"] or candidate["truncated"]:
        raise ValueError("A run contains more than 1000 matching results; narrow the quantity or partition")
    result = compare_result_sets(baseline["results"], candidate["results"], limit)
    result.update({
        "baseline_run_id": baseline_run_id,
        "candidate_run_id": candidate_run_id,
        "quantity_filter": quantity,
        "partition_filter": re.sub(r"\s+", "", partition) if partition else None,
        "warnings": [
            "Only exactly matched quantity, unit, partition, entity, nodes, and summary window records are compared.",
            "No interpolation or unit conversion is performed.",
        ],
    })
    return result

