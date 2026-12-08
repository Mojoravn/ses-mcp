from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings
from .input_model import inspect_model
from .installation import sha256_file
from .validation import validate_model_data
from .fixed_width import replace_fixed_width_field


def _replace_fixed_field(line: str, index: int, value: str) -> str:
    return replace_fixed_width_field(line, index, value)


def create_scenario(
    settings: Settings,
    baseline_model_path: str,
    integration_time_step_seconds: float | None = None,
    maximum_simulation_time_seconds: float | None = None,
    shaft_id: int | None = None,
    fan_type: int | None = None,
    fan_on_time_seconds: float | None = None,
    fan_off_time_seconds: float | None = None,
    fan_direction: int | None = None,
    heat_source_index: int | None = None,
    fire_sensible_heat_btu_per_hr: float | None = None,
    fire_on_time_seconds: float | None = None,
    fire_off_time_seconds: float | None = None,
    fire_flame_temperature_deg_f: float | None = None,
    fire_area_sq_ft: float | None = None,
) -> dict:
    fan_change_requested = any(value is not None for value in (fan_type, fan_on_time_seconds, fan_off_time_seconds, fan_direction))
    fire_change_requested = any(value is not None for value in (fire_sensible_heat_btu_per_hr, fire_on_time_seconds, fire_off_time_seconds, fire_flame_temperature_deg_f, fire_area_sq_ft))
    if integration_time_step_seconds is None and maximum_simulation_time_seconds is None and not fan_change_requested and not fire_change_requested:
        raise ValueError("At least one supported Form 4B, Form 5C, or Form 13 change must be supplied")
    if fan_change_requested and shaft_id is None:
        raise ValueError("shaft_id is required for Form 5C fan changes")
    if shaft_id is not None and not fan_change_requested:
        raise ValueError("At least one fan control value is required when shaft_id is supplied")
    if fire_change_requested and heat_source_index is None:
        raise ValueError("heat_source_index is required for Form 4B fire changes")
    if integration_time_step_seconds is not None:
        hundredths = round(integration_time_step_seconds * 100)
        if integration_time_step_seconds <= 0 or abs(integration_time_step_seconds * 100 - hundredths) > 1e-8:
            raise ValueError("integration_time_step_seconds must be positive and expressible in hundredths of a second")
    if maximum_simulation_time_seconds is not None and maximum_simulation_time_seconds <= 0:
        raise ValueError("maximum_simulation_time_seconds must be greater than zero")

    baseline_path = Path(baseline_model_path).expanduser().resolve(strict=True)
    baseline = inspect_model(settings, str(baseline_path))
    baseline_hash = sha256_file(baseline_path)
    control_line = baseline["program_control"]["source"]["line"]
    raw = baseline_path.read_bytes()
    text = raw.decode("windows-1252", errors="strict")
    lines = text.splitlines(keepends=True)
    if control_line < 1 or control_line > len(lines):
        raise ValueError("Parsed Form 13 source line is outside the input file")

    changed_line = lines[control_line - 1]
    changes = []
    if integration_time_step_seconds is not None:
        old = baseline["program_control"]["integration_time_step_seconds"]
        changed_line = _replace_fixed_field(changed_line, 0, str(round(integration_time_step_seconds * 100)))
        changes.append({"field": "integration_time_step_seconds", "before": old, "after": integration_time_step_seconds})
    if maximum_simulation_time_seconds is not None:
        old = baseline["program_control"]["maximum_simulation_time_seconds"]
        changed_line = _replace_fixed_field(changed_line, 1, f"{maximum_simulation_time_seconds:g}")
        changes.append({"field": "maximum_simulation_time_seconds", "before": old, "after": maximum_simulation_time_seconds})
    lines[control_line - 1] = changed_line

    changed_sources = [{"line": control_line, "form": "13"}] if changes else []
    if shaft_id is not None:
        matches = [item for item in baseline["network"]["ventilation_shaft_details"] if item["shaft_id"] == shaft_id]
        if not matches:
            raise ValueError(f"Unknown ventilation shaft ID {shaft_id}")
        shaft = matches[0]
        if shaft["fan"] is None:
            raise ValueError("This model has no ordinary fan types, so Form 5C is absent")
        current = shaft["fan"]
        resulting_type = fan_type if fan_type is not None else current["fan_type"]
        resulting_on = fan_on_time_seconds if fan_on_time_seconds is not None else (current["on_time_seconds"] or 0.0)
        resulting_off = fan_off_time_seconds if fan_off_time_seconds is not None else (current["off_time_seconds"] or 0.0)
        resulting_direction = fan_direction if fan_direction is not None else (current["direction"] or 0)
        if resulting_direction not in {-1, 0, 1}:
            raise ValueError("fan_direction must be -1, 0, or 1")
        if resulting_on < 0 or resulting_off < 0 or resulting_on > resulting_off:
            raise ValueError("Fan times must be non-negative and on time must not exceed off time")
        if resulting_direction == 0:
            resulting_type = 0
            resulting_on = 0.0
            resulting_off = 0.0
        elif not 1 <= resulting_type <= baseline["counts"]["fan_types"]:
            raise ValueError(f"fan_type must be between 1 and {baseline['counts']['fan_types']} when the fan is on")
        if resulting_direction != 0 and shaft["shaft_type"] == 2:
            raise ValueError("SES does not allow an ordinary fan on a type 2 ventilation shaft")
        fan_line = current["source"]["line"]
        if not 1 <= fan_line <= len(lines):
            raise ValueError("Parsed Form 5C source line is outside the input file")
        fan_record = lines[fan_line - 1]
        for field_index, value in enumerate((resulting_type, resulting_on, resulting_off, resulting_direction)):
            fan_record = _replace_fixed_field(fan_record, field_index, f"{value:g}")
        lines[fan_line - 1] = fan_record
        for field, before, after in (
            ("fan_type", current["fan_type"], resulting_type),
            ("fan_on_time_seconds", current["on_time_seconds"], resulting_on),
            ("fan_off_time_seconds", current["off_time_seconds"], resulting_off),
            ("fan_direction", current["direction"], resulting_direction),
        ):
            if before != after:
                changes.append({"field": field, "shaft_id": shaft_id, "before": before, "after": after})
        changed_sources.append({"line": fan_line, "form": "5C"})

    if heat_source_index is not None:
        if not fire_change_requested:
            raise ValueError("At least one fire control value is required when heat_source_index is supplied")
        if not 1 <= heat_source_index <= len(baseline["unsteady_heat_sources"]):
            raise ValueError(f"heat_source_index must be between 1 and {len(baseline['unsteady_heat_sources'])}")
        source = baseline["unsteady_heat_sources"][heat_source_index - 1]
        resulting = [
            fire_sensible_heat_btu_per_hr if fire_sensible_heat_btu_per_hr is not None else source["sensible_heat_btu_per_hr"],
            source["latent_heat_btu_per_hr"],
            fire_on_time_seconds if fire_on_time_seconds is not None else source["on_time_seconds"],
            fire_off_time_seconds if fire_off_time_seconds is not None else source["off_time_seconds"],
            fire_flame_temperature_deg_f if fire_flame_temperature_deg_f is not None else source["flame_temperature_deg_f"],
            fire_area_sq_ft if fire_area_sq_ft is not None else source["fire_area_sq_ft"],
        ]
        if resulting[0] < 0 or resulting[2] < 0 or resulting[2] > resulting[3] or resulting[4] < 0 or resulting[5] < 0:
            raise ValueError("Fire heat, temperature, and area must be non-negative, and on time must not exceed off time")
        fire_line = source["data_source"]["line"]
        fire_record = lines[fire_line - 1]
        for field_index, value in enumerate(resulting):
            fire_record = _replace_fixed_field(fire_record, field_index, f"{value:g}")
        lines[fire_line - 1] = fire_record
        names = ("fire_sensible_heat_btu_per_hr", "fire_latent_heat_btu_per_hr", "fire_on_time_seconds", "fire_off_time_seconds", "fire_flame_temperature_deg_f", "fire_area_sq_ft")
        before_values = (source["sensible_heat_btu_per_hr"], source["latent_heat_btu_per_hr"], source["on_time_seconds"], source["off_time_seconds"], source["flame_temperature_deg_f"], source["fire_area_sq_ft"])
        for field, before, after in zip(names, before_values, resulting):
            if before != after:
                changes.append({"field": field, "heat_source_index": heat_source_index, "before": before, "after": after})
        changed_sources.append({"line": fire_line, "form": "4B"})

    scenario_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    scenario_dir = settings.scenario_root / scenario_id
    scenario_dir.mkdir(parents=True, exist_ok=False)
    output_path = scenario_dir / baseline_path.name
    output_path.write_bytes("".join(lines).encode("windows-1252"))
    generated = inspect_model(settings, str(output_path))
    validation = validate_model_data(generated)
    if not validation["valid"]:
        raise ValueError(f"Generated scenario failed static validation: {validation['diagnostics']}")
    return {
        "scenario_id": scenario_id,
        "baseline_model": str(baseline_path),
        "baseline_sha256": baseline_hash,
        "scenario_model": str(output_path),
        "scenario_sha256": sha256_file(output_path),
        "changes": changes,
        "changed_sources": changed_sources,
        "validation": {
            "valid": validation["valid"],
            "errors": validation["summary"]["errors"],
            "warnings": validation["summary"]["warnings"],
            "solver_validation_performed": False,
        },
        "baseline_preserved": sha256_file(baseline_path) == baseline_hash,
    }
