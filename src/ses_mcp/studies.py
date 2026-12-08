from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings
from .input_model import inspect_model
from .runner import get_run_status, run_simulation
from .scenarios import create_scenario
from .results import analyze_time_history

_STUDY_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def _write(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _study_worker(
    settings: Settings,
    manifest_path: Path,
    manifest: dict,
    baseline_model_path: str,
    values: list[float],
    maximum_simulation_time_seconds: float | None,
    parameter: str = "integration_time_step_seconds",
    heat_source_index: int | None = None,
) -> None:
    any_failed = False
    try:
        for index, value in enumerate(values):
            case = manifest["cases"][index]
            case["state"] = "creating_scenario"
            _write(manifest_path, manifest)
            try:
                scenario = create_scenario(settings, baseline_model_path, **(
                    {"integration_time_step_seconds": value, "maximum_simulation_time_seconds": maximum_simulation_time_seconds}
                    if parameter == "integration_time_step_seconds"
                    else {"heat_source_index": heat_source_index, "fire_sensible_heat_btu_per_hr": value}
                ))
                case["scenario_id"] = scenario["scenario_id"]
                case["scenario_model"] = scenario["scenario_model"]
                case["state"] = "starting_run"
                _write(manifest_path, manifest)
                run = run_simulation(settings, scenario["scenario_model"])
                case["run_id"] = run["run_id"]
                case["state"] = run["state"]
                _write(manifest_path, manifest)
                while True:
                    status = get_run_status(settings, run["run_id"], 0)
                    case["state"] = status["state"]
                    case["elapsed_seconds"] = status["elapsed_seconds"]
                    _write(manifest_path, manifest)
                    if status["terminal"]:
                        break
                    time.sleep(0.25)
                if status["state"] != "succeeded":
                    any_failed = True
                    case["error"] = status.get("error")
            except Exception as exc:
                any_failed = True
                case["state"] = "failed"
                case["error"] = str(exc)
                _write(manifest_path, manifest)
        manifest["state"] = "completed_with_failures" if any_failed else "completed"
    except Exception as exc:
        manifest["state"] = "failed"
        manifest["error"] = str(exc)
    finally:
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        _write(manifest_path, manifest)


def run_parameter_study(
    settings: Settings,
    baseline_model_path: str,
    integration_time_steps_seconds: list[float],
    maximum_simulation_time_seconds: float | None = None,
) -> dict:
    if not 2 <= len(integration_time_steps_seconds) <= 10:
        raise ValueError("integration_time_steps_seconds must contain between 2 and 10 values")
    if len(set(integration_time_steps_seconds)) != len(integration_time_steps_seconds):
        raise ValueError("Parameter-study values must be unique")
    for value in integration_time_steps_seconds:
        hundredths = round(value * 100)
        if value <= 0 or abs(value * 100 - hundredths) > 1e-8:
            raise ValueError("Every integration timestep must be positive and expressible in hundredths of a second")
    if maximum_simulation_time_seconds is not None and maximum_simulation_time_seconds <= 0:
        raise ValueError("maximum_simulation_time_seconds must be greater than zero")
    baseline = inspect_model(settings, baseline_model_path)
    study_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    study_dir = settings.run_root / "studies" / study_id
    study_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = study_dir / "study.json"
    manifest = {
        "study_id": study_id,
        "state": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "baseline_model": baseline["source"],
        "parameter": "integration_time_step_seconds",
        "maximum_simulation_time_seconds": maximum_simulation_time_seconds,
        "execution_policy": "sequential",
        "cases": [
            {"case": index + 1, "value": value, "state": "queued", "scenario_id": None, "run_id": None}
            for index, value in enumerate(integration_time_steps_seconds)
        ],
    }
    _write(manifest_path, manifest)
    threading.Thread(
        target=_study_worker,
        args=(settings, manifest_path, manifest, baseline["source"], list(integration_time_steps_seconds), maximum_simulation_time_seconds),
        name=f"ses-study-{study_id}",
        daemon=True,
    ).start()
    return json.loads(json.dumps(manifest))


def run_fire_parameter_study(
    settings: Settings,
    baseline_model_path: str,
    heat_source_index: int,
    heat_release_rates_btu_per_hr: list[float],
) -> dict:
    if not 2 <= len(heat_release_rates_btu_per_hr) <= 10:
        raise ValueError("heat_release_rates_btu_per_hr must contain between 2 and 10 values")
    if len(set(heat_release_rates_btu_per_hr)) != len(heat_release_rates_btu_per_hr):
        raise ValueError("Fire-study values must be unique")
    if any(value < 0 for value in heat_release_rates_btu_per_hr):
        raise ValueError("Fire heat-release rates must be non-negative")
    baseline = inspect_model(settings, baseline_model_path)
    if not 1 <= heat_source_index <= len(baseline["unsteady_heat_sources"]):
        raise ValueError(f"heat_source_index must be between 1 and {len(baseline['unsteady_heat_sources'])}")
    study_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    study_dir = settings.run_root / "studies" / study_id
    study_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = study_dir / "study.json"
    manifest = {
        "study_id": study_id, "state": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "baseline_model": baseline["source"],
        "parameter": "fire_sensible_heat_btu_per_hr",
        "heat_source_index": heat_source_index,
        "execution_policy": "sequential",
        "cases": [
            {"case": index + 1, "value": value, "state": "queued", "scenario_id": None, "run_id": None}
            for index, value in enumerate(heat_release_rates_btu_per_hr)
        ],
    }
    _write(manifest_path, manifest)
    threading.Thread(
        target=_study_worker,
        args=(settings, manifest_path, manifest, baseline["source"], list(heat_release_rates_btu_per_hr), None,
              "fire_sensible_heat_btu_per_hr", heat_source_index),
        name=f"ses-fire-study-{study_id}", daemon=True,
    ).start()
    return json.loads(json.dumps(manifest))


def get_parameter_study_status(settings: Settings, study_id: str) -> dict:
    if not _STUDY_ID.fullmatch(study_id):
        raise ValueError("Invalid study ID")
    root = (settings.run_root / "studies").resolve()
    study_dir = (root / study_id).resolve()
    if root not in study_dir.parents or not study_dir.is_dir():
        raise FileNotFoundError("Parameter study not found")
    path = study_dir / "study.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Parameter-study manifest is unreadable: {exc}") from exc
    manifest["terminal"] = manifest["state"] in {"completed", "completed_with_failures", "failed"}
    manifest["completed_cases"] = sum(case["state"] in {"succeeded", "failed", "timed_out", "cancelled"} for case in manifest["cases"])
    return manifest


def summarize_parameter_study(
    settings: Settings,
    study_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    study = get_parameter_study_status(settings, study_id)
    if not study["terminal"]:
        raise ValueError("Parameter study is not complete")
    cases = []
    peak_pairs = []
    for case in study["cases"]:
        item = {
            "case": case["case"], "parameter_value": case["value"],
            "state": case["state"], "scenario_id": case.get("scenario_id"),
            "run_id": case.get("run_id"), "error": case.get("error"),
        }
        if case["state"] == "succeeded":
            analysis = analyze_time_history(
                settings, case["run_id"], quantity, section_id, partition,
                time_from, time_to, threshold, threshold_direction,
            )
            item.update({
                "maximum": analysis["maximum"], "minimum": analysis["minimum"],
                "threshold": analysis["threshold"], "sample_count": analysis["sample_count"],
            })
            peak_pairs.append((case["value"], analysis["maximum"]["value"]))
        cases.append(item)
    ordered = sorted(peak_pairs)
    differences = [ordered[index + 1][1] - ordered[index][1] for index in range(len(ordered) - 1)]
    trend = (
        "insufficient_data" if len(ordered) < 2 else
        "nondecreasing" if all(value >= 0 for value in differences) else
        "nonincreasing" if all(value <= 0 for value in differences) else "mixed"
    )
    return {
        "study_id": study_id,
        "study_state": study["state"],
        "parameter": study["parameter"],
        "quantity": quantity,
        "section_id": section_id,
        "partition": partition,
        "successful_cases": sum(case["state"] == "succeeded" for case in cases),
        "failed_cases": sum(case["state"] != "succeeded" for case in cases),
        "maximum_trend_by_parameter": trend,
        "cases": cases,
        "comparison_method": "Per-case detailed SES history; no interpolation or unit conversion",
        "engineering_validity_assessed": False,
    }
