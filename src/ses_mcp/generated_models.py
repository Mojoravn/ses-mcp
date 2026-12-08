from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings
from .input_model import parse_model_text
from .network_records import (
    fixed_record,
    preview_train_type_record_block,
    preview_twin_bore_network_records,
    preview_network_from_diagram_with_reviewed_fans,
    preview_train_routes_from_diagram_profile,
)
from .validation import validate_model_data
from .network_diagrams import load_network_diagram_conversion_plan


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate_experimental_metro_input(
    settings: Settings,
    train_template_model_path: str,
    project_name: str,
    route_length_km: float,
    station_spacing_km: float,
    headway_seconds: float,
    maximum_speed_kmh: float,
    tunnel_internal_diameter_m: float = 5.8,
    station_length_m: float = 150.0,
    station_dwell_time_seconds: float = 30.0,
    maximum_simulation_time_seconds: float = 1800.0,
) -> dict:
    """Assemble a statically checked experimental SES input; does not run the solver."""
    if not project_name.strip():
        raise ValueError("project_name is required")
    if maximum_simulation_time_seconds <= 0:
        raise ValueError("maximum_simulation_time_seconds must be positive")
    network = preview_twin_bore_network_records(
        route_length_km=route_length_km,
        station_spacing_km=station_spacing_km,
        tunnel_internal_diameter_m=tunnel_internal_diameter_m,
        maximum_subsegment_length_m=75.0,
        headway_seconds=headway_seconds,
        maximum_speed_kmh=maximum_speed_kmh,
        dwell_time_seconds=station_dwell_time_seconds,
        station_length_m=station_length_m,
        station_area_sq_ft=700.0,
        preview_record_limit=1000,
    )
    if network["records_truncated"]:
        raise ValueError("Generated network exceeds the internal assembly record bound")
    component_records = [item["text"] for item in network["record_preview"]]
    form_1d = component_records[0]
    forms_2_to_8 = component_records[1:]
    train = preview_train_type_record_block(settings, train_template_model_path, 1)

    route_length_ft = route_length_km * 3280.839895
    titles = [
        project_name[:80].ljust(80),
        "EXPERIMENTAL MCP-GENERATED TWIN-BORE METRO MODEL".ljust(80),
        "NOT FOR DESIGN OR COMPLIANCE USE - REVIEW ALL ASSUMPTIONS".ljust(80),
    ]
    records = [
        *titles,
        fixed_record([12, 7, 2026]),
        fixed_record([1, 2, 3, 0, 0, 5, 0, 0]),
        form_1d,
        fixed_record([2, 1, 0, 2, 2, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([59, 0, 0, 0, 0, 0, 0, 0.67]),
        *forms_2_to_8,
        *train["records"],
        fixed_record([100, 0, 1, 1, 100, 100, -1, 0]),
        fixed_record([route_length_ft + 100, 0, 2, 1, 100, 100, -1, 0]),
        fixed_record([5, 1]),
        fixed_record([60, 30, 60, 0, 1, 1]),
        fixed_record([10, maximum_simulation_time_seconds, 1, 1]),
    ]
    raw = ("\r\n".join(records) + "\r\n").encode("windows-1252", errors="strict")
    parsed = parse_model_text(raw.decode("windows-1252"), "experimental-metro.inp")
    validation = validate_model_data(parsed)
    if not parsed["coverage"]["complete"]:
        raise ValueError("Generated experimental model did not parse through all expected Forms")
    if not validation["valid"]:
        raise ValueError(f"Generated experimental model failed static validation: {validation['diagnostics']}")

    draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    draft_dir = settings.generation_root / draft_id
    draft_dir.mkdir(parents=True, exist_ok=False)
    model_path = draft_dir / "experimental-metro.inp"
    model_path.write_bytes(raw)
    manifest = {
        "draft_id": draft_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "state": "statically_valid_experimental_draft",
        "model_path": str(model_path),
        "model_sha256": _sha256(raw),
        "train_template_model": train["template_model"],
        "train_template_block_sha256": train["record_block_sha256"],
        "inputs": {
            "project_name": project_name,
            "route_length_km": route_length_km,
            "station_spacing_km": station_spacing_km,
            "headway_seconds": headway_seconds,
            "maximum_speed_kmh": maximum_speed_kmh,
            "tunnel_internal_diameter_m": tunnel_internal_diameter_m,
            "station_length_m": station_length_m,
            "station_dwell_time_seconds": station_dwell_time_seconds,
            "maximum_simulation_time_seconds": maximum_simulation_time_seconds,
        },
        "parsed_counts": parsed["counts"],
        "static_validation": validation,
        "solver_input_verification_performed": False,
        "engineering_validity_assessed": False,
        "warnings": [
            "Experimental generated input; not for design or compliance use.",
            "Station trackway volumes use illustrative geometry derived from the supplied normal-operation sample.",
            "Only one conceptual cross-passage is included; no shafts, platform volumes, or emergency systems are modeled.",
            "The preserved R02 train block requires project-specific engineering review.",
        ],
    }
    manifest_path = draft_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "draft_id": draft_id,
        "state": manifest["state"],
        "model_path": str(model_path),
        "model_sha256": manifest["model_sha256"],
        "manifest_path": str(manifest_path),
        "record_count": len(records),
        "parsed_counts": parsed["counts"],
        "static_validation": {
            "valid": validation["valid"],
            "errors": validation["summary"]["errors"],
            "warnings": validation["summary"]["warnings"],
        },
        "solver_input_verification_performed": False,
        "engineering_validity_assessed": False,
        "warnings": manifest["warnings"],
    }


def generate_experimental_diagram_input(
    settings: Settings,
    train_template_model_path: str,
    project_name: str,
    nodes: list[dict],
    sections: list[dict],
    forward_section_ids: list[int],
    reference_node_id: int,
    station_node_ids: list[int] | None = None,
    reference_elevation_m: float = 0.0,
    positive_gradient_direction: str = "from_node_to_node_rise",
    maximum_speed_kmh: float = 100.0,
    headway_seconds: float = 90.0,
    dwell_time_seconds: float = 30.0,
    default_tunnel_internal_diameter_m: float = 5.8,
    fan_template_model_path: str | None = None,
    maximum_simulation_time_seconds: float = 1800.0,
    reverse_section_ids: list[int] | None = None,
    reverse_reference_node_id: int | None = None,
    reverse_station_node_ids: list[int] | None = None,
) -> dict:
    """Assemble a complete experimental SES input from a reviewed diagram interpretation."""
    if not project_name.strip():
        raise ValueError("project_name is required")
    if maximum_simulation_time_seconds <= 0:
        raise ValueError("maximum_simulation_time_seconds must be positive")
    network = preview_network_from_diagram_with_reviewed_fans(
        settings, nodes, sections, default_tunnel_internal_diameter_m, 75.0, 1000,
        fan_template_model_path, positive_gradient_direction, reference_node_id,
        reference_elevation_m,
    )
    if not network.get("ready_for_record_preview"):
        return {
            "state": "generation_blocked", "stage": "network",
            "blocking_issues": network.get("blocking_issues", []),
            "network_preview": network,
        }
    if network["records_truncated"]:
        raise ValueError("Diagram network exceeds the internal assembly record bound")
    routes = preview_train_routes_from_diagram_profile(
        nodes, sections, forward_section_ids, reference_node_id, station_node_ids,
        reference_elevation_m, positive_gradient_direction, maximum_speed_kmh,
        headway_seconds, dwell_time_seconds, 1, 1000,
        reverse_section_ids, reverse_reference_node_id, reverse_station_node_ids,
    )
    if not routes.get("ready_for_route_preview"):
        return {
            "state": "generation_blocked", "stage": "routes",
            "blocking_issues": routes.get("blocking_issues", []),
            "route_preview": routes,
        }
    if routes["records_truncated"]:
        raise ValueError("Diagram routes exceed the internal assembly record bound")
    network_records = [item["text"] for item in network["record_preview"]]
    route_records = [item["text"] for item in routes["record_preview"]]
    form_1d, forms_2_to_7 = network_records[0], network_records[1:]
    train = preview_train_type_record_block(settings, train_template_model_path, 1)
    route_length_ft = routes["elevation_profile"]["route_profile"][-1]["end_chainage_m"] * 3.280839895
    initial_offset_ft = min(100.0, route_length_ft * 0.1)
    records = [
        project_name[:80].ljust(80),
        "EXPERIMENTAL MCP DIAGRAM-DERIVED SES MODEL".ljust(80),
        "NOT FOR DESIGN OR COMPLIANCE USE - REVIEW ALL ASSUMPTIONS".ljust(80),
        fixed_record([12, 7, 2026]),                                      # Form 1B
        fixed_record([1, 2, 3, 0, 0, 5, 0, 0]),                         # Form 1C
        form_1d,                                                         # Form 1D
        fixed_record([2, 1, 0, 2, 2, 0, 0, 0]),                         # Form 1E
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),               # Form 1F
        fixed_record([59, 0, 0, 0, 0, 0, 0, 0.67]),                     # Form 1G
        *forms_2_to_7,
        *route_records,                                                  # Form 8
        *train["records"],                                              # Form 9
        fixed_record([initial_offset_ft, 0, 1, 1, 100, 100, -1, 0]),    # Form 10
        fixed_record([route_length_ft + initial_offset_ft, 0, 2, 1, 100, 100, -1, 0]),
        # Form 11 has zero zones in Form 1E; therefore no positional records.
        fixed_record([5, 1]),                                           # Form 12 header
        fixed_record([60, 30, 60, 0, 1, 1]),                            # Form 12 group
        fixed_record([10, maximum_simulation_time_seconds, 1, 1]),      # Form 13
        # Form 14 is absent because Form 1E restart-read is zero.
    ]
    raw = ("\r\n".join(records) + "\r\n").encode("windows-1252", errors="strict")
    parsed = parse_model_text(raw.decode("windows-1252"), "experimental-diagram.inp")
    validation = validate_model_data(parsed)
    if not parsed["coverage"]["complete"]:
        raise ValueError("Generated diagram model did not parse through all expected Forms")
    if not validation["valid"]:
        return {
            "state": "generation_blocked", "stage": "static_validation",
            "blocking_issues": validation["diagnostics"],
            "parsed_counts": parsed["counts"],
        }
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    draft_dir = settings.generation_root / draft_id
    draft_dir.mkdir(parents=True, exist_ok=False)
    model_path = draft_dir / "experimental-diagram.inp"
    model_path.write_bytes(raw)
    form_coverage = {
        "1": "generated options, counts, weather and design conditions",
        "2": "generated connectivity from reviewed diagram",
        "3": "generated line-segment geometry and initial conditions",
        "4": "zero unsteady heat sources",
        "5": "generated shaft records where interpreted",
        "6": "generated portal and junction nodes",
        "7": "byte-preserved reviewed fan blocks where referenced",
        "8": "generated forward and reverse routes from reviewed path",
        "9": "byte-preserved reviewed train type block",
        "10": "generated initial trains, one per route",
        "11": "zero environmental-control zones",
        "12": "generated bounded print controls",
        "13": "generated program controls",
        "14": "not present; restart-read disabled",
    }
    manifest = {
        "draft_id": draft_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "state": "statically_valid_experimental_diagram_draft",
        "model_path": str(model_path), "model_sha256": _sha256(raw),
        "record_count": len(records), "form_coverage": form_coverage,
        "inputs": {
            "project_name": project_name, "nodes": nodes, "sections": sections,
            "forward_section_ids": forward_section_ids,
            "reverse_section_ids": reverse_section_ids,
            "station_node_ids": station_node_ids or [],
            "reverse_station_node_ids": reverse_station_node_ids or [],
            "reference_node_id": reference_node_id,
            "reverse_reference_node_id": reverse_reference_node_id,
            "reference_elevation_m": reference_elevation_m,
            "positive_gradient_direction": positive_gradient_direction,
            "maximum_speed_kmh": maximum_speed_kmh,
            "headway_seconds": headway_seconds, "dwell_time_seconds": dwell_time_seconds,
            "fan_template_model_path": fan_template_model_path,
        },
        "network_record_sha256": network["complete_record_sha256"],
        "route_record_sha256": routes["complete_record_sha256"],
        "train_template_model": train["template_model"],
        "train_template_block_sha256": train["record_block_sha256"],
        "fan_provenance": network.get("fan_provenance", []),
        "elevation_profile": routes["elevation_profile"],
        "parsed_counts": parsed["counts"], "static_validation": validation,
        "solver_input_verification_performed": False,
        "engineering_validity_assessed": False,
        "warnings": [
            "Experimental diagram-derived input; not for design or compliance use.",
            "Forms with zero counts are structurally valid but do not model omitted fire or environmental-control systems.",
            "Junction type 7, geometry defaults, fan selection, train definition, initial trains, and controls require review.",
            "Run SES input verification separately before interpreting any result.",
        ],
    }
    manifest_path = draft_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "draft_id": draft_id, "state": manifest["state"],
        "model_path": str(model_path), "model_sha256": manifest["model_sha256"],
        "manifest_path": str(manifest_path), "record_count": len(records),
        "form_coverage": form_coverage, "parsed_counts": parsed["counts"],
        "static_validation": {
            "valid": validation["valid"], "errors": validation["summary"]["errors"],
            "warnings": validation["summary"]["warnings"],
        },
        "solver_input_verification_performed": False,
        "engineering_validity_assessed": False, "warnings": manifest["warnings"],
    }


def generate_experimental_input_from_conversion_plan(
    settings: Settings,
    plan_id: str,
    train_template_model_path: str,
    station_node_ids: list[int] | None = None,
    reverse_station_node_ids: list[int] | None = None,
    maximum_speed_kmh: float = 100.0,
    headway_seconds: float = 90.0,
    dwell_time_seconds: float = 30.0,
    fan_template_model_path: str | None = None,
    maximum_simulation_time_seconds: float = 1800.0,
) -> dict:
    """Generate an experimental SES input directly from a managed ready route-core plan."""
    plan = load_network_diagram_conversion_plan(settings, plan_id)
    if not plan.get("readiness", {}).get("route_core_ready"):
        return {
            "state": "generation_blocked", "stage": "conversion_plan",
            "conversion_plan_id": plan_id,
            "blocking_issues": plan.get("focused_questions", []),
        }
    inputs = plan.get("inputs", {})
    routes = inputs.get("routes", [])
    if not routes:
        raise ValueError("conversion plan has no routes")
    forward = routes[0]
    reverse = routes[1] if len(routes) > 1 else None
    result = generate_experimental_diagram_input(
        settings, train_template_model_path, plan["project_name"],
        inputs.get("nodes", []), inputs.get("sections", []),
        forward["section_sequence"], forward["reference_node_id"], station_node_ids,
        maximum_speed_kmh=maximum_speed_kmh, headway_seconds=headway_seconds,
        dwell_time_seconds=dwell_time_seconds,
        fan_template_model_path=fan_template_model_path,
        maximum_simulation_time_seconds=maximum_simulation_time_seconds,
        reverse_section_ids=reverse["section_sequence"] if reverse else None,
        reverse_reference_node_id=reverse["reference_node_id"] if reverse else None,
        reverse_station_node_ids=reverse_station_node_ids,
    )
    result["conversion_plan_id"] = plan_id
    manifest_path = result.get("manifest_path")
    if manifest_path:
        path = Path(manifest_path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["conversion_plan"] = {
            "plan_id": plan_id,
            "manifest_path": str((settings.generation_root / "diagram-conversions" / plan_id / "conversion-plan.json").resolve()),
            "diagram_sha256": plan["diagram"]["sha256"],
        }
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return result
