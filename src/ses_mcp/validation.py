from __future__ import annotations

from collections import Counter
import math

from .config import Settings
from .input_model import inspect_model


def _diagnostic(severity: str, code: str, message: str, source: dict | None = None) -> dict:
    item = {"severity": severity, "code": code, "message": message}
    if source:
        item["source"] = source
    return item


def _duplicates(values: list[int]) -> list[int]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def validate_model_data(model: dict) -> dict:
    """Apply bounded, static consistency checks to a parsed SES model."""
    diagnostics: list[dict] = []

    def error(code: str, message: str, source: dict | None = None) -> None:
        diagnostics.append(_diagnostic("error", code, message, source))

    def warning(code: str, message: str, source: dict | None = None) -> None:
        diagnostics.append(_diagnostic("warning", code, message, source))

    counts = model["counts"]
    network = model["network"]
    entity_sets = {
        "line segment": [item["segment_id"] for item in network["line_segments"]],
        "ventilation shaft": [item["shaft_id"] for item in network["ventilation_shaft_details"]],
        "node": [item["node_id"] for item in network["nodes"]],
        "section": [item["section_id"] for item in network["line_sections"] + network["ventilation_shafts"]],
    }
    for label, identifiers in entity_sets.items():
        duplicate_ids = _duplicates(identifiers)
        if duplicate_ids:
            error("DUPLICATE_ID", f"Duplicate {label} IDs: {duplicate_ids}")
    invalid_section_ids = sorted(value for value in entity_sets["section"] if not 1 <= value <= 999)
    if invalid_section_ids:
        error("SECTION_ID_OUT_OF_RANGE", f"Section IDs must be between 1 and 999: {invalid_section_ids}")

    actual_counts = {
        "line_segments": len(network["line_segments"]),
        "line_sections": len(network["line_sections"]),
        "ventilation_shafts": len(network["ventilation_shaft_details"]),
        "nodes": len(network["nodes"]),
        "fan_types": len(model["fan_types"]),
        "train_routes": len(model["train_routes"]),
        "train_types": len(model["train_types"]),
        "initial_trains": len(model["initial_trains"]),
        "environmental_control_zones": len(model["environmental_control_zones"]),
    }
    for name, actual in actual_counts.items():
        if counts[name] != actual:
            error("COUNT_MISMATCH", f"Declared {name} count is {counts[name]}, but {actual} records were parsed")

    node_ids = set(entity_sets["node"])
    for section in network["line_sections"] + network["ventilation_shafts"]:
        for endpoint in ("from_node", "to_node"):
            if section[endpoint] not in node_ids:
                error(
                    "UNKNOWN_NODE_REFERENCE",
                    f"Section {section['section_id']} references unknown node {section[endpoint]}",
                    section["source"],
                )

    declared_segments = sum(section["segment_count"] for section in network["line_sections"])
    if declared_segments != counts["line_segments"]:
        error(
            "SEGMENT_COUNT_MISMATCH",
            f"Line sections declare {declared_segments} segments, but Form 1 declares {counts['line_segments']}",
        )
    if counts["nodes"] < 2 or counts["nodes"] > counts["sections_total"] + 1:
        error(
            "INVALID_NODE_SECTION_RELATION",
            "Node count must be at least 2 and no greater than total section count plus 1",
        )

    for segment in network["line_segments"]:
        if not 75 <= segment["area_sq_ft"] <= 10000:
            error(
                "LINE_SEGMENT_AREA_OUT_OF_RANGE",
                f"Line segment {segment['segment_id']} area must be between 75 and 10,000 sq ft",
                segment["source"],
            )
        total_perimeter = sum(segment["perimeters_ft"])
        if not 30 <= total_perimeter <= 1000:
            error(
                "LINE_SEGMENT_PERIMETER_OUT_OF_RANGE",
                f"Line segment {segment['segment_id']} total perimeter must be between 30 and 1,000 ft",
                segment["source"],
            )
        if total_perimeter**2 < 4 * math.pi * segment["area_sq_ft"]:
            error(
                "LINE_SEGMENT_AREA_PERIMETER_INCONSISTENT",
                f"Line segment {segment['segment_id']} perimeter is geometrically inconsistent with its area",
                segment["source"],
            )

    route_ids = set(range(1, counts["train_routes"] + 1))
    train_type_ids = set(range(1, counts["train_types"] + 1))
    section_ids = set(entity_sets["section"])
    for route in model["train_routes"]:
        for group in route["groups"]:
            if group["train_type"] not in train_type_ids:
                error(
                    "UNKNOWN_TRAIN_TYPE",
                    f"Route {route['route']} group {group['group']} references train type {group['train_type']}",
                    group["source"],
                )
        for section_id in route["section_sequence"]:
            if abs(section_id) not in section_ids:
                error(
                    "UNKNOWN_ROUTE_SECTION",
                    f"Route {route['route']} references unknown section {section_id}",
                    route["source"],
                )

    for train in model["initial_trains"]:
        if train["route"] not in route_ids:
            error("UNKNOWN_TRAIN_ROUTE", f"Initial train {train['train']} references route {train['route']}", train["source"])
        if train["train_type"] not in train_type_ids:
            error(
                "UNKNOWN_TRAIN_TYPE",
                f"Initial train {train['train']} references train type {train['train_type']}",
                train["source"],
            )

    segment_ids = set(entity_sets["line segment"]) | set(entity_sets["ventilation shaft"])
    assigned_zone_segments: list[int] = []
    for zone in model["environmental_control_zones"]:
        assigned_zone_segments.extend(zone["segment_ids"])
        for segment_id in zone["segment_ids"]:
            if segment_id not in segment_ids:
                error(
                    "UNKNOWN_ZONE_SEGMENT",
                    f"Environmental zone {zone['zone']} references unknown segment or shaft {segment_id}",
                    zone["source"],
                )
    duplicated_zone_segments = _duplicates(assigned_zone_segments)
    if duplicated_zone_segments:
        error("DUPLICATE_ZONE_ASSIGNMENT", f"Segments assigned to multiple zones: {duplicated_zone_segments}")

    for shaft in network["ventilation_shaft_details"]:
        fan = shaft["fan"]
        if not fan or fan["fan_type"] == 0:
            continue
        if not 1 <= fan["fan_type"] <= counts["fan_types"]:
            error("UNKNOWN_FAN_TYPE", f"Shaft {shaft['shaft_id']} references fan type {fan['fan_type']}", fan["source"])
        if shaft["shaft_type"] == 2:
            error("FAN_ON_TYPE_2_SHAFT", f"Shaft {shaft['shaft_id']} is type 2 and cannot carry an ordinary fan", fan["source"])
        if fan["direction"] not in {-1, 1}:
            error("INVALID_FAN_DIRECTION", f"Shaft {shaft['shaft_id']} fan direction must be -1 or 1 when enabled", fan["source"])
        if fan["on_time_seconds"] is None or fan["off_time_seconds"] is None or fan["on_time_seconds"] > fan["off_time_seconds"]:
            error("INVALID_FAN_TIMES", f"Shaft {shaft['shaft_id']} fan on time must not exceed off time", fan["source"])

    for index, source in enumerate(model["unsteady_heat_sources"], 1):
        if source["sensible_heat_btu_per_hr"] < 0 or source["fire_area_sq_ft"] < 0:
            error("INVALID_FIRE_SOURCE", f"Unsteady heat source {index} has negative heat release or fire area", source["data_source"])
        if source["on_time_seconds"] < 0 or source["on_time_seconds"] > source["off_time_seconds"]:
            error("INVALID_FIRE_TIMES", f"Unsteady heat source {index} on time must be non-negative and not exceed off time", source["data_source"])
    if model["options"].get("fire_simulation") and counts["unsteady_heat_sources"] == 0:
        error("FIRE_OPTION_WITHOUT_SOURCE", "Fire simulation is enabled but no unsteady heat source is declared")

    design = model["design_conditions"]
    if not 1 <= design["month"] <= 12:
        error("INVALID_MONTH", f"Design month must be 1 through 12, got {design['month']}", design["source"])
    if not 0 <= design["hour"] <= 23 or not 0 <= design["minute"] <= 59:
        error("INVALID_TIME", f"Invalid design time {design['hour']:02d}:{design['minute']:02d}", design["source"])
    if design["ambient_wet_bulb_deg_f"] > design["ambient_dry_bulb_deg_f"]:
        error("WET_BULB_ABOVE_DRY_BULB", "Ambient wet-bulb temperature exceeds dry-bulb temperature", design["source"])

    controls = model["program_control"]
    if controls and controls["integration_time_step_seconds"] <= 0:
        error("INVALID_TIME_STEP", "Integration time step must be greater than zero", controls["source"])
    if controls and controls["maximum_simulation_time_seconds"] <= 0:
        error("INVALID_MAXIMUM_TIME", "Maximum simulation time must be greater than zero", controls["source"])
    temperature_increment = model["print_control"].get("temperature_tabulation_increment_deg_f")
    if temperature_increment is not None and not -10 <= temperature_increment <= 10:
        error(
            "INVALID_TEMPERATURE_TABULATION_INCREMENT",
            "Form 12 temperature tabulation increment must be between -10 and 10 deg F",
            model["print_control"]["source"],
        )

    if not model["coverage"]["complete"]:
        warning("INCOMPLETE_STATIC_COVERAGE", "Static validation covers only the forms parsed by inspect_model")

    severity_counts = Counter(item["severity"] for item in diagnostics)
    return {
        "source": model["source"],
        "valid": severity_counts["error"] == 0,
        "diagnostics": diagnostics,
        "summary": {
            "errors": severity_counts["error"],
            "warnings": severity_counts["warning"],
            "checks_performed": [
                "declared record counts",
                "duplicate entity IDs",
                "section-to-node references",
                "line-section segment totals",
                "SES section ID range and node/section relation",
                "SES line-segment area and total-perimeter ranges",
                "line-segment area/perimeter geometric consistency",
                "route, train, and train-type references",
                "environmental-zone membership",
                "shaft fan references, direction, and timing",
                "unsteady fire-source heat, area, and timing",
                "fire-option/source consistency",
                "design time and ambient temperatures",
                "program time controls",
                "Form 12 temperature tabulation increment",
            ],
        },
        "coverage": {
            "kind": "static",
            "input_forms": model["coverage"],
            "solver_validation_performed": False,
            "engineering_validity_assessed": False,
        },
    }


def validate_input(settings: Settings, model_path: str) -> dict:
    return validate_model_data(inspect_model(settings, model_path))
