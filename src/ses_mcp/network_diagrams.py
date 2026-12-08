from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings
from .input_model import inspect_model


SUPPORTED_SUFFIXES = {".pdf", ".vsd", ".vsdx", ".png", ".jpg", ".jpeg"}
MANAGED_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")


def _inside(path: str | Path, roots: tuple[Path, ...]) -> Path:
    resolved = Path(path).expanduser().resolve(strict=False)
    allowed = tuple(root.expanduser().resolve(strict=False) for root in roots)
    if not any(resolved == root or root in resolved.parents for root in allowed):
        raise ValueError("diagram path is outside configured network diagram roots")
    return resolved


def _pdf_page_count(path: Path) -> int | None:
    # A bounded metadata hint only; rendering remains the authority for visual QA.
    data = path.read_bytes()
    counts = [int(value) for value in re.findall(rb"/Count\s+(\d+)", data)]
    return max(counts) if counts else None


def _entry(path: Path, roots: tuple[Path, ...]) -> dict[str, Any]:
    root_number, relative = next(
        (number, path.relative_to(root.resolve()))
        for number, root in enumerate(roots, start=1)
        if root.resolve() == path or root.resolve() in path.parents
    )
    item: dict[str, Any] = {
        "path": str(path),
        "root_id": f"diagram-root-{root_number}",
        "relative_path": relative.as_posix(),
        "name": path.name,
        "stem": path.stem,
        "format": path.suffix.lower().lstrip("."),
        "size_bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    if path.suffix.lower() == ".pdf":
        item["page_count_hint"] = _pdf_page_count(path)
        item["viewable_directly"] = True
    elif path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        item["viewable_directly"] = True
    else:
        item["viewable_directly"] = False
        item["conversion_required"] = True
    return item


def list_network_diagram_examples(settings: Settings, limit: int = 100) -> dict[str, Any]:
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    roots = tuple(root.resolve(strict=False) for root in settings.network_diagram_roots)
    files = sorted(
        (
            path.resolve()
            for root in roots
            if root.is_dir()
            for path in root.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
        ),
        key=lambda path: str(path).lower(),
    )
    entries = [_entry(path, roots) for path in files[:limit]]
    by_stem: dict[str, list[dict[str, Any]]] = {}
    for item in entries:
        by_stem.setdefault(item["stem"].casefold(), []).append(item)
    paired = [
        {"stem": items[0]["stem"], "formats": sorted(item["format"] for item in items)}
        for items in by_stem.values()
        if len(items) > 1
    ]
    return {
        "roots": [{"path": str(root), "exists": root.is_dir()} for root in roots],
        "total_found": len(files),
        "returned": len(entries),
        "truncated": len(files) > len(entries),
        "format_counts": {
            suffix.lstrip("."): sum(path.suffix.lower() == suffix for path in files)
            for suffix in sorted(SUPPORTED_SUFFIXES)
            if any(path.suffix.lower() == suffix for path in files)
        },
        "paired_exports": paired,
        "files": entries,
    }


def inspect_network_diagram(settings: Settings, diagram_path: str) -> dict[str, Any]:
    path = _inside(diagram_path, settings.network_diagram_roots)
    if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError("diagram must be a supported existing file")
    siblings = [
        candidate.resolve()
        for candidate in path.parent.iterdir()
        if candidate.is_file()
        and candidate.stem.casefold() == path.stem.casefold()
        and candidate.suffix.lower() in SUPPORTED_SUFFIXES
        and candidate.resolve() != path
    ]
    preferred = path
    direct = [candidate for candidate in siblings if candidate.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}]
    if path.suffix.lower() in {".vsd", ".vsdx"} and direct:
        preferred = sorted(direct, key=lambda candidate: candidate.suffix.lower())[0]
    return {
        "source": _entry(path, settings.network_diagram_roots),
        "related_files": [_entry(item, settings.network_diagram_roots) for item in siblings],
        "preferred_visual_source": str(preferred),
        "interpretation_workflow": [
            "Render or view every page of the preferred visual source.",
            "Transcribe nodes, sections, labels, lengths, gradients, portals, stations, shafts, and boundary assumptions.",
            "Call validate_network_diagram_interpretation before using the topology for SES generation.",
            "Retain ambiguous or illegible annotations as explicit review issues; do not guess.",
        ],
        "interpretation_schema": {
            "nodes": [{"id": "positive integer for record generation", "kind": "junction|portal|station|shaft|boundary|fan|damper|other", "label": "optional"}],
            "sections": [{
                "id": "positive integer for record generation",
                "from_node": "node id", "to_node": "node id",
                "kind": "tunnel|station|cross_passage|shaft|other",
                "length_m": "positive number required for generation",
                "area_m2": "optional", "perimeter_m": "optional",
                "roughness_m": "optional", "gradient_percent": "optional evidence",
                "stack_height_m": "optional shaft stack height",
                "grate_area_m2": "optional shaft grate free area",
                "fan_type": "optional positive reviewed template fan type",
                "fan_on_time_seconds": "optional", "fan_off_time_seconds": "optional",
                "fan_direction": "-1 supply, 0 off, or 1 exhaust subject to section orientation review",
            }],
        },
    }


def validate_network_diagram_interpretation(
    nodes: list[dict[str, Any]], sections: list[dict[str, Any]]
) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    node_ids: list[str] = []
    for index, node in enumerate(nodes):
        node_id = str(node.get("id", "")).strip()
        if not node_id:
            diagnostics.append({"severity": "error", "location": f"nodes[{index}]", "message": "node id is required"})
        node_ids.append(node_id)
    duplicates = sorted({node_id for node_id in node_ids if node_id and node_ids.count(node_id) > 1})
    for node_id in duplicates:
        diagnostics.append({"severity": "error", "location": f"node {node_id}", "message": "duplicate node id"})

    known = set(node_ids) - {""}
    degrees = {node_id: 0 for node_id in known}
    section_ids: list[str] = []
    adjacency = {node_id: set() for node_id in known}
    for index, section in enumerate(sections):
        section_id = str(section.get("id", "")).strip()
        section_ids.append(section_id)
        location = f"sections[{index}]" if not section_id else f"section {section_id}"
        if not section_id:
            diagnostics.append({"severity": "error", "location": location, "message": "section id is required"})
        start = str(section.get("from_node", "")).strip()
        end = str(section.get("to_node", "")).strip()
        for field, endpoint in (("from_node", start), ("to_node", end)):
            if endpoint not in known:
                diagnostics.append({"severity": "error", "location": location, "message": f"{field} references unknown node {endpoint!r}"})
        if start == end and start:
            diagnostics.append({"severity": "error", "location": location, "message": "section endpoints must differ"})
        if start in known and end in known and start != end:
            degrees[start] += 1
            degrees[end] += 1
            adjacency[start].add(end)
            adjacency[end].add(start)
        length = section.get("length_m")
        if length is not None and (not isinstance(length, (int, float)) or isinstance(length, bool) or length <= 0):
            diagnostics.append({"severity": "error", "location": location, "message": "length_m must be positive or null"})
        gradient = section.get("gradient_percent")
        if gradient is not None and (not isinstance(gradient, (int, float)) or isinstance(gradient, bool)):
            diagnostics.append({"severity": "error", "location": location, "message": "gradient_percent must be numeric or null"})
        elif isinstance(gradient, (int, float)) and abs(gradient) > 20:
            diagnostics.append({"severity": "warning", "location": location, "message": "gradient magnitude exceeds 20%; verify transcription and units"})
    for section_id in sorted({value for value in section_ids if value and section_ids.count(value) > 1}):
        diagnostics.append({"severity": "error", "location": f"section {section_id}", "message": "duplicate section id"})

    connected: set[str] = set()
    if known:
        frontier = [next(iter(known))]
        while frontier:
            current = frontier.pop()
            if current in connected:
                continue
            connected.add(current)
            frontier.extend(adjacency[current] - connected)
    disconnected = sorted(known - connected)
    if disconnected:
        diagnostics.append({"severity": "warning", "location": "network", "message": f"disconnected nodes: {', '.join(disconnected[:20])}"})
    orphan_nodes = sorted(node_id for node_id, degree in degrees.items() if degree == 0)
    if orphan_nodes:
        diagnostics.append({"severity": "warning", "location": "network", "message": f"orphan nodes: {', '.join(orphan_nodes[:20])}"})
    errors = sum(item["severity"] == "error" for item in diagnostics)
    warnings = sum(item["severity"] == "warning" for item in diagnostics)
    return {
        "valid": errors == 0,
        "counts": {"nodes": len(nodes), "sections": len(sections), "errors": errors, "warnings": warnings},
        "topology": {"connected_node_count": len(connected), "orphan_nodes": orphan_nodes, "endpoint_node_count": sum(degree == 1 for degree in degrees.values()), "junction_node_count": sum(degree > 2 for degree in degrees.values())},
        "diagnostics": diagnostics,
        "scope": "Static transcription and graph consistency only; not SES record validity or engineering validation.",
    }


def assess_network_diagram_ancillaries(ancillaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Report evidence gaps for diagram shafts, entrances, fans, and dampers."""
    requirements = {
        "passive_shaft": {
            "blocking": ("section_id", "internal_node_id", "boundary_node_id", "length_m", "area_m2"),
            "review": ("perimeter_m", "grate_area_m2", "stack_height_m", "boundary_condition"),
        },
        "powered_shaft": {
            "blocking": (
                "section_id", "internal_node_id", "boundary_node_id", "length_m", "area_m2",
                "fan_curve_source", "operating_direction", "on_time_seconds", "off_time_seconds",
            ),
            "review": ("perimeter_m", "grate_area_m2", "stack_height_m", "boundary_condition"),
        },
        "station_entrance": {
            "blocking": ("section_ids", "internal_node_ids", "boundary_node_id", "boundary_condition"),
            "review": ("open_area_m2", "loss_coefficient", "schedule"),
        },
        "ventilation_duct": {
            "blocking": ("section_ids", "connected_node_ids", "section_geometry", "equipment_connections"),
            "review": ("perimeter_m", "roughness_m", "loss_coefficient"),
        },
        "fan": {
            "blocking": (
                "connected_node_ids", "fan_curve_source", "operating_direction",
                "on_time_seconds", "off_time_seconds",
            ),
            "review": ("control_basis", "failure_state"),
        },
        "damper": {
            "blocking": ("connected_node_ids", "normal_state", "control_basis"),
            "review": ("open_area_m2", "loss_coefficient", "failure_state", "schedule"),
        },
    }

    def absent(value: Any) -> bool:
        return value is None or value == "" or value == [] or value == {}

    items = []
    seen_ids: set[str] = set()
    diagnostics = []
    for index, ancillary in enumerate(ancillaries):
        item_id = str(ancillary.get("id", "")).strip()
        kind = str(ancillary.get("kind", "")).strip().lower()
        location = f"ancillaries[{index}]"
        if not item_id:
            diagnostics.append({"severity": "error", "location": location, "message": "id is required"})
        elif item_id in seen_ids:
            diagnostics.append({"severity": "error", "location": location, "message": f"duplicate ancillary id {item_id}"})
        seen_ids.add(item_id)
        if kind not in requirements:
            diagnostics.append({
                "severity": "error", "location": location,
                "message": f"kind must be one of {', '.join(requirements)}",
            })
            items.append({"id": item_id or None, "kind": kind or None, "status": "invalid_kind"})
            continue
        rule = requirements[kind]
        missing_blocking = [field for field in rule["blocking"] if absent(ancillary.get(field))]
        missing_review = [field for field in rule["review"] if absent(ancillary.get(field))]
        status = "blocked" if missing_blocking else ("ready_with_review" if missing_review else "ready")
        items.append({
            "id": item_id or None, "kind": kind, "status": status,
            "missing_blocking_fields": missing_blocking,
            "missing_review_fields": missing_review,
            "provided_fields": sorted(key for key, value in ancillary.items() if not absent(value)),
        })
    errors = sum(item["severity"] == "error" for item in diagnostics)
    blocked = sum(item.get("status") in {"blocked", "invalid_kind"} for item in items)
    return {
        "valid_request": errors == 0,
        "generation_ready": errors == 0 and blocked == 0,
        "counts": {
            "ancillaries": len(ancillaries), "ready": sum(item.get("status") == "ready" for item in items),
            "ready_with_review": sum(item.get("status") == "ready_with_review" for item in items),
            "blocked": blocked, "errors": errors,
        },
        "items": items,
        "diagnostics": diagnostics,
        "policy": (
            "Topology, active-device curves/states and operating schedules are blockers. "
            "Passive geometry defaults may be proposed only as explicit review items."
        ),
        "scope": "Evidence-completeness screening only; not SES record or engineering validation.",
    }


def build_network_diagram_conversion_plan(
    settings: Settings,
    diagram_path: str,
    project_name: str,
    nodes: list[dict[str, Any]] | None = None,
    sections: list[dict[str, Any]] | None = None,
    routes: list[dict[str, Any]] | None = None,
    ancillaries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a managed readiness plan from diagram evidence to SES generation."""
    if not project_name.strip():
        raise ValueError("project_name is required")
    diagram = _inside(diagram_path, settings.network_diagram_roots)
    if not diagram.is_file():
        raise FileNotFoundError(diagram)
    inspection = inspect_network_diagram(settings, str(diagram))
    supplied_nodes = nodes or []
    supplied_sections = sections or []
    graph = (
        validate_network_diagram_interpretation(supplied_nodes, supplied_sections)
        if supplied_nodes or supplied_sections else None
    )

    route_results = []
    route_errors = []
    section_by_id = {str(item.get("id")): item for item in supplied_sections}
    node_ids = {str(item.get("id")) for item in supplied_nodes}
    for index, route in enumerate(routes or []):
        name = str(route.get("name") or f"route-{index + 1}")
        sequence = route.get("section_sequence") or []
        reference = str(route.get("reference_node_id", ""))
        issues = []
        if not sequence:
            issues.append("section_sequence is required")
        if reference not in node_ids:
            issues.append("reference_node_id must identify a transcribed node")
        current = reference
        for position, section_id in enumerate(sequence):
            section = section_by_id.get(str(abs(int(section_id))))
            if section is None:
                issues.append(f"section {section_id} is not transcribed")
                break
            if section.get("length_m") is None:
                issues.append(f"section {section_id} lacks length_m")
                break
            if section.get("gradient_percent") is None:
                issues.append(f"section {section_id} lacks gradient_percent")
                break
            start, end = str(section.get("from_node")), str(section.get("to_node"))
            if current not in {start, end}:
                issues.append(f"section {section_id} is not continuous at route position {position + 1}")
                break
            current = end if current == start else start
        route_result = {
            "name": name, "valid": not issues, "section_count": len(sequence),
            "reference_node_id": route.get("reference_node_id"), "issues": issues,
        }
        route_results.append(route_result)
        route_errors.extend(f"{name}: {issue}" for issue in issues)

    ancillary_assessment = assess_network_diagram_ancillaries(ancillaries or [])
    questions = []
    if not supplied_nodes or not supplied_sections:
        questions.append("Transcribe or review the diagram nodes, section endpoints, lengths and geometry.")
    elif graph and not graph["valid"]:
        questions.extend(item["message"] for item in graph["diagnostics"] if item["severity"] == "error")
    if not routes:
        questions.append("Identify each directional route, its ordered section sequence and reference node.")
    else:
        questions.extend(route_errors)
    for item in ancillary_assessment["items"]:
        if item.get("missing_blocking_fields"):
            questions.append(
                f"Provide {', '.join(item['missing_blocking_fields'])} for ancillary {item.get('id')}."
            )

    graph_ready = graph is not None and graph["valid"]
    routes_ready = bool(route_results) and all(item["valid"] for item in route_results)
    route_core_ready = graph_ready and routes_ready
    if not graph:
        status = "visual_interpretation_required"
    elif not graph_ready:
        status = "topology_blocked"
    elif not routes_ready:
        status = "route_definition_required"
    elif not ancillary_assessment["generation_ready"] and ancillaries:
        status = "route_core_ready_active_equipment_blocked"
    else:
        status = "ready_for_record_preview"

    plan_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-conversions" / plan_id
    root.mkdir(parents=True, exist_ok=False)
    manifest = {
        "plan_id": plan_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "project_name": project_name, "status": status,
        "diagram": {
            "path": str(diagram), "sha256": hashlib.sha256(diagram.read_bytes()).hexdigest(),
            "inspection": inspection,
        },
        "inputs": {"nodes": supplied_nodes, "sections": supplied_sections, "routes": routes or [], "ancillaries": ancillaries or []},
        "graph_validation": graph, "route_validation": route_results,
        "ancillary_assessment": ancillary_assessment,
        "readiness": {
            "route_core_ready": route_core_ready,
            "active_equipment_ready": ancillary_assessment["generation_ready"],
            "ready_for_record_preview": status == "ready_for_record_preview",
        },
        "focused_questions": questions,
        "next_tools": (
            ["validate_network_diagram_interpretation"] if not graph_ready else
            (["preview_train_routes_from_diagram_profile"] if not routes_ready else
             ["preview_network_from_diagram_interpretation", "preview_train_routes_from_diagram_profile"])
        ),
        "limitations": [
            "The plan does not infer topology from pixels or prove engineering validity.",
            "Active fan/damper data is never defaulted.",
            "A successful record preview still requires static validation and SES verification.",
        ],
    }
    manifest_path = root / "conversion-plan.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "plan_id": plan_id, "status": status, "manifest_path": str(manifest_path),
        "readiness": manifest["readiness"], "graph_summary": graph["counts"] if graph else None,
        "route_validation": route_results, "ancillary_summary": ancillary_assessment["counts"],
        "focused_questions": questions, "next_tools": manifest["next_tools"],
        "engineering_validity_assessed": False,
    }


def load_network_diagram_conversion_plan(settings: Settings, plan_id: str) -> dict[str, Any]:
    if not MANAGED_ID_PATTERN.fullmatch(plan_id):
        raise ValueError("invalid conversion plan ID")
    root = (settings.generation_root / "diagram-conversions").resolve()
    path = (root / plan_id / "conversion-plan.json").resolve()
    if root not in path.parents or not path.is_file():
        raise FileNotFoundError(f"unknown conversion plan {plan_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_network_diagram_conversion_plans(settings: Settings, limit: int = 50) -> dict[str, Any]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = settings.generation_root / "diagram-conversions"
    items = []
    if root.is_dir():
        for path in sorted(root.glob("*/conversion-plan.json"), reverse=True):
            try:
                manifest = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            items.append({
                "plan_id": manifest.get("plan_id"), "created_at": manifest.get("created_at"),
                "project_name": manifest.get("project_name"), "status": manifest.get("status"),
                "diagram_path": manifest.get("diagram", {}).get("path"),
                "readiness": manifest.get("readiness"),
                "focused_question_count": len(manifest.get("focused_questions", [])),
            })
    return {"plans": items[:limit], "total": len(items), "returned": min(limit, len(items)), "truncated": len(items) > limit}


def read_network_diagram_conversion_plan(
    settings: Settings, plan_id: str, include_inputs: bool = False, entity_limit: int = 100
) -> dict[str, Any]:
    if not 1 <= entity_limit <= 500:
        raise ValueError("entity_limit must be between 1 and 500")
    manifest = load_network_diagram_conversion_plan(settings, plan_id)
    result = {key: value for key, value in manifest.items() if key != "inputs"}
    if include_inputs:
        inputs = manifest.get("inputs", {})
        result["inputs"] = {
            "nodes": inputs.get("nodes", [])[:entity_limit],
            "sections": inputs.get("sections", [])[:entity_limit],
            "routes": inputs.get("routes", [])[:entity_limit],
            "ancillaries": inputs.get("ancillaries", [])[:entity_limit],
            "truncated": any(len(inputs.get(key, [])) > entity_limit for key in ("nodes", "sections", "routes", "ancillaries")),
        }
    return result


def resolve_network_diagram_elevations(
    nodes: list[dict[str, Any]],
    sections: list[dict[str, Any]],
    reference_node_id: int | str,
    reference_elevation_m: float = 0.0,
    positive_gradient_direction: str = "from_node_to_node_rise",
    consistency_tolerance_m: float = 0.05,
    route_section_ids: list[int | str] | None = None,
) -> dict[str, Any]:
    """Propagate diagram gradients into signed section rises and node elevations."""
    validation = validate_network_diagram_interpretation(nodes, sections)
    if not validation["valid"]:
        return {"valid": False, "interpretation_validation": validation, "diagnostics": validation["diagnostics"]}
    if positive_gradient_direction not in {"from_node_to_node_rise", "from_node_to_node_fall"}:
        raise ValueError("positive_gradient_direction must be from_node_to_node_rise or from_node_to_node_fall")
    if consistency_tolerance_m <= 0:
        raise ValueError("consistency_tolerance_m must be positive")
    reference = str(reference_node_id)
    known_nodes = {str(node["id"]) for node in nodes}
    if reference not in known_nodes:
        raise ValueError("reference_node_id is not present in nodes")
    sign = 1.0 if positive_gradient_direction == "from_node_to_node_rise" else -1.0
    adjacency: dict[str, list[tuple[str, str, float]]] = {node_id: [] for node_id in known_nodes}
    section_results: list[dict[str, Any]] = []
    missing_gradient_sections: list[str] = []
    excessive_grade_sections: list[str] = []
    for section in sections:
        section_id = str(section["id"])
        gradient = section.get("gradient_percent")
        length = section.get("length_m")
        if gradient is None or length is None:
            missing_gradient_sections.append(section_id)
            continue
        gradient = float(gradient)
        rise = float(length) * gradient / 100.0 * sign
        start, end = str(section["from_node"]), str(section["to_node"])
        adjacency[start].append((end, section_id, rise))
        adjacency[end].append((start, section_id, -rise))
        if abs(gradient) > 10:
            excessive_grade_sections.append(section_id)
        section_results.append({
            "section_id": section["id"], "from_node": section["from_node"],
            "to_node": section["to_node"], "length_m": float(length),
            "gradient_percent": gradient, "stack_height_m": rise,
        })
    elevations = {reference: float(reference_elevation_m)}
    conflicts: list[dict[str, Any]] = []
    frontier = [reference]
    while frontier:
        current = frontier.pop()
        for neighbour, section_id, rise in adjacency[current]:
            candidate = elevations[current] + rise
            if neighbour not in elevations:
                elevations[neighbour] = candidate
                frontier.append(neighbour)
            elif abs(elevations[neighbour] - candidate) > consistency_tolerance_m:
                conflicts.append({
                    "section_id": section_id, "node_id": neighbour,
                    "existing_elevation_m": elevations[neighbour],
                    "candidate_elevation_m": candidate,
                    "difference_m": candidate - elevations[neighbour],
                })
    route_profile = []
    if route_section_ids:
        by_id = {str(item["section_id"]): item for item in section_results}
        chainage = 0.0
        current_node: str | None = reference
        for position, requested_id in enumerate(route_section_ids):
            item = by_id.get(str(requested_id))
            if item is None:
                raise ValueError(f"route section {requested_id!r} lacks length/gradient data")
            start, end = str(item["from_node"]), str(item["to_node"])
            if current_node == start:
                next_node, rise, signed_id = end, item["stack_height_m"], item["section_id"]
            elif current_node == end:
                next_node, rise, signed_id = start, -item["stack_height_m"], f"-{item['section_id']}"
            else:
                raise ValueError(f"route section {requested_id!r} is not contiguous at position {position + 1}")
            chainage += item["length_m"]
            route_profile.append({
                "section_id": signed_id, "end_node": next_node,
                "end_chainage_m": chainage,
                "grade_percent": rise / item["length_m"] * 100.0,
                "end_elevation_m": elevations.get(next_node),
            })
            current_node = next_node
    diagnostics = []
    if conflicts:
        diagnostics.append({"severity": "error", "message": "gradient loop produces inconsistent node elevations", "details": conflicts})
    if missing_gradient_sections:
        diagnostics.append({"severity": "warning", "message": "sections without complete length/gradient data were not propagated", "section_ids": missing_gradient_sections})
    if excessive_grade_sections:
        diagnostics.append({"severity": "warning", "message": "grade exceeds the SES train-route ±10% input range", "section_ids": excessive_grade_sections})
    unresolved_nodes = sorted(known_nodes - set(elevations))
    if unresolved_nodes:
        diagnostics.append({"severity": "warning", "message": "node elevation is unresolved from the selected reference", "node_ids": unresolved_nodes})
    return {
        "valid": not conflicts,
        "convention": positive_gradient_direction,
        "reference": {"node_id": reference_node_id, "elevation_m": float(reference_elevation_m)},
        "node_elevations": [{"node_id": node["id"], "elevation_m": elevations.get(str(node["id"]))} for node in nodes],
        "sections": section_results,
        "route_profile": route_profile,
        "diagnostics": diagnostics,
        "consistency_tolerance_m": consistency_tolerance_m,
    }


def build_diagram_model_crosscheck_manifest(
    settings: Settings,
    diagram_path: str,
    model_path: str,
    project_name: str = "Diagram/model cross-check",
    visual_observations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a managed, hashed diagram interpretation from a parsed SES companion model."""
    diagram = _inside(diagram_path, settings.network_diagram_roots)
    if not diagram.is_file() or diagram.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError("diagram must be a supported existing file")
    model = inspect_model(settings, model_path)
    network = model["network"]
    line_geometry = {item["segment_id"]: item for item in network["line_segments"]}
    shaft_geometry = {item["shaft_id"]: item for item in network["ventilation_shaft_details"]}
    all_connections = [*network["line_sections"], *network["ventilation_shafts"]]
    degrees: dict[int, int] = {item["node_id"]: 0 for item in network["nodes"]}
    for item in all_connections:
        degrees[item["from_node"]] = degrees.get(item["from_node"], 0) + 1
        degrees[item["to_node"]] = degrees.get(item["to_node"], 0) + 1
    node_details = {item["node_id"]: item for item in network["nodes"]}
    nodes = []
    for node_id in sorted(degrees):
        detail = node_details.get(node_id, {})
        aerodynamic_type = detail.get("aerodynamic_type")
        thermodynamic_type = detail.get("thermodynamic_type")
        if aerodynamic_type == 0 or thermodynamic_type == 3 or degrees[node_id] == 1:
            kind = "portal"
        elif degrees[node_id] > 2:
            kind = "junction"
        else:
            kind = "other"
        nodes.append({
            "id": node_id, "kind": kind, "degree": degrees[node_id],
            "aerodynamic_type": aerodynamic_type,
            "thermodynamic_type": thermodynamic_type,
            "model_source": detail.get("source"),
        })
    sections = []
    for connection in network["line_sections"]:
        geometry = line_geometry.get(connection["section_id"])
        item = {
            "id": connection["section_id"], "kind": "line",
            "from_node": connection["from_node"], "to_node": connection["to_node"],
            "segment_count": connection["segment_count"],
            "model_source": connection["source"],
        }
        if geometry:
            length_m = geometry["length_ft"] / 3.280839895
            item.update({
                "title": geometry["title"], "length_m": length_m,
                "area_m2": geometry["area_sq_ft"] / 10.7639104167,
                "stack_height_m": geometry["stack_height_ft"] / 3.280839895,
                "gradient_percent": geometry["stack_height_ft"] / geometry["length_ft"] * 100.0,
                "perimeters_m": [value / 3.280839895 for value in geometry["perimeters_ft"]],
                "roughness_m": [value / 3.280839895 for value in geometry["roughness_ft"]],
                "geometry_source": geometry["source"],
            })
        sections.append(item)
    for connection in network["ventilation_shafts"]:
        detail = shaft_geometry.get(connection["section_id"])
        item = {
            "id": connection["section_id"], "kind": "shaft",
            "from_node": connection["from_node"], "to_node": connection["to_node"],
            "model_source": connection["source"],
        }
        if detail:
            segment_values = detail["segments"][0]["values"] if detail["segments"] else []
            item.update({
                "title": detail["title"], "shaft_type": detail["shaft_type"],
                "length_m": sum(segment["values"][0] for segment in detail["segments"]) / 3.280839895,
                "area_m2": segment_values[1] / 10.7639104167 if len(segment_values) > 1 else None,
                "perimeter_m": segment_values[2] / 3.280839895 if len(segment_values) > 2 else None,
                "grate_area_m2": detail["grate_area_sq_ft"] / 10.7639104167,
                "stack_height_m": detail["stack_height_ft"] / 3.280839895,
                "fan": detail["fan"], "geometry_source": detail["source"],
            })
        sections.append(item)
    graph_validation = validate_network_diagram_interpretation(nodes, sections)
    route_summaries = [{
        "route": index + 1, "title": route["title"],
        "section_sequence": route["section_sequence"],
        "scheduled_stops": route["scheduled_stops"],
        "track_sections": route["track_sections"],
        "source": route["source"],
    } for index, route in enumerate(model["train_routes"])]
    visual_checks = []
    sections_by_id = {item["id"]: item for item in sections}
    nodes_by_id = {item["id"]: item for item in nodes}
    for index, observation in enumerate(visual_observations or []):
        entity_type = str(observation.get("entity_type", "section")).lower()
        entity_id = observation.get("id")
        if entity_type not in {"section", "node"}:
            raise ValueError(f"visual_observations[{index}].entity_type must be section or node")
        candidate = (sections_by_id if entity_type == "section" else nodes_by_id).get(entity_id)
        checks = []
        for observed_field, model_field, tolerance in (
            ("length_ft", "length_m", 0.11),
            ("area_sq_ft", "area_m2", 0.11),
        ):
            if observed_field not in observation or candidate is None or model_field not in candidate:
                continue
            model_value = candidate[model_field] * (3.280839895 if model_field == "length_m" else 10.7639104167)
            observed_value = float(observation[observed_field])
            checks.append({
                "field": observed_field, "observed": observed_value,
                "model": model_value, "difference": model_value - observed_value,
                "matches_tolerance": abs(model_value - observed_value) <= tolerance,
            })
        visual_checks.append({
            "sheet": observation.get("sheet"), "entity_type": entity_type,
            "id": entity_id, "present_in_model": candidate is not None,
            "field_checks": checks,
            "matches": candidate is not None and all(check["matches_tolerance"] for check in checks),
            "note": observation.get("note"),
        })
    manifest_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-crosschecks" / manifest_id
    root.mkdir(parents=True, exist_ok=False)
    manifest = {
        "manifest_id": manifest_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "project_name": project_name,
        "status": "model_derived_requires_visual_crosscheck",
        "diagram": {"path": str(diagram), "sha256": hashlib.sha256(diagram.read_bytes()).hexdigest()},
        "companion_model": {"path": model["source"], "sha256": hashlib.sha256(Path(model["source"]).read_bytes()).hexdigest()},
        "counts": {
            "nodes": len(nodes), "line_sections": len(network["line_sections"]),
            "ventilation_shafts": len(network["ventilation_shafts"]),
            "routes": len(route_summaries), "fan_types": len(model["fan_types"]),
            "train_types": len(model["train_types"]),
        },
        "nodes": nodes, "sections": sections, "routes": route_summaries,
        "fan_types": model["fan_types"],
        "graph_validation": graph_validation,
        "visual_checks": visual_checks,
        "visual_check_summary": {
            "total": len(visual_checks),
            "matches": sum(item["matches"] for item in visual_checks),
            "missing_entities": sum(not item["present_in_model"] for item in visual_checks),
            "field_mismatches": sum(
                item["present_in_model"] and not item["matches"] for item in visual_checks
            ),
        },
        "review_items": [
            "Confirm that the companion model revision and diagram revision describe the same design state.",
            "Visually check every sheet boundary, station fan/shaft, crossover and cross-passage against the extracted IDs.",
            "Resolve diagram symbols for open/closed cross-passages, fan operation and dampers before scenario generation.",
            "Do not treat model-derived values as independently transcribed diagram evidence.",
        ],
    }
    manifest_path = root / "crosscheck-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "manifest_id": manifest_id, "status": manifest["status"],
        "manifest_path": str(manifest_path), "counts": manifest["counts"],
        "graph_validation": {
            "valid": graph_validation["valid"],
            "errors": graph_validation["counts"]["errors"],
            "warnings": graph_validation["counts"]["warnings"],
        },
        "visual_check_summary": manifest["visual_check_summary"],
        "review_items": manifest["review_items"],
    }
