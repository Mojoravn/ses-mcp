from __future__ import annotations

import hashlib
import html
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings
from .diagram_extraction import load_network_diagram_catalog
from .network_diagrams import (
    build_network_diagram_conversion_plan,
    validate_network_diagram_interpretation,
)


MANAGED_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")


def _gradient(values: dict[str, float] | None, section_id: int) -> float | None:
    if not values:
        return None
    value = values.get(str(section_id), values.get(section_id))
    return None if value is None else float(value)


def _write_svg(
    path: Path, route_a: list[int], route_b: list[int], crosses: list[dict],
    shared_blocks: list[list[int]] | None = None,
) -> None:
    width = max(800, 120 * (max(len(route_a), len(route_b) or 0) + 1))
    height = 260 if route_b else 150
    margin, step = 60, (width - 120) / max(1, max(len(route_a), len(route_b) or 0))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<style>text{font:13px sans-serif}.route{stroke:#174ea6;stroke-width:4}.shared{stroke:#7b1fa2}.cross{stroke:#b3261e;stroke-width:3;stroke-dasharray:6 4}.merge{stroke:#188038;stroke-width:3;stroke-dasharray:5 4}.node{fill:white;stroke:#202124;stroke-width:2}</style>']
    positions: dict[tuple[str, int], tuple[float, float]] = {}
    shared_ids = {section_id for block in (shared_blocks or []) for section_id in block}
    for route_name, route, y in (("A", route_a, 70), ("B", route_b, 190)):
        if not route:
            continue
        for index in range(len(route) + 1):
            positions[(route_name, index)] = (margin + index * step, y)
        parts.append(f'<text x="15" y="{y + 5}">Route {route_name}</text>')
        for index, section_id in enumerate(route):
            x1, _ = positions[(route_name, index)]; x2, _ = positions[(route_name, index + 1)]
            css = "route shared" if section_id in shared_ids else "route"
            parts.append(f'<line class="{css}" x1="{x1}" y1="{y}" x2="{x2}" y2="{y}"/>')
            parts.append(f'<text x="{(x1+x2)/2}" y="{y-12}" text-anchor="middle">{html.escape(str(section_id))}</text>')
        for index in range(len(route) + 1):
            x, _ = positions[(route_name, index)]
            parts.append(f'<circle class="node" cx="{x}" cy="{y}" r="7"/>')
    for item in crosses:
        ia = route_a.index(item["route_a_after_section_id"]) + 1
        ib = route_b.index(item["route_b_after_section_id"]) + 1
        xa, ya = positions[("A", ia)]; xb, yb = positions[("B", ib)]
        parts.append(f'<line class="cross" x1="{xa}" y1="{ya}" x2="{xb}" y2="{yb}"/>')
        parts.append(f'<text x="{(xa+xb)/2+8}" y="{(ya+yb)/2}" fill="#b3261e">{html.escape(str(item["section_id"]))}</text>')
    for block in shared_blocks or []:
        for boundary in (0, 1):
            ia = route_a.index(block[0]) if boundary == 0 else route_a.index(block[-1]) + 1
            ib = route_b.index(block[0]) if boundary == 0 else route_b.index(block[-1]) + 1
            xa, ya = positions[("A", ia)]; xb, yb = positions[("B", ib)]
            parts.append(f'<line class="merge" x1="{xa}" y1="{ya}" x2="{xb}" y2="{yb}"/>')
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def draft_paired_route_topology_from_catalog(
    settings: Settings,
    catalog_id: str,
    project_name: str,
    route_a_section_ids: list[int],
    route_b_section_ids: list[int] | None = None,
    cross_connections: list[dict[str, int]] | None = None,
    gradients_by_section: dict[str, float] | None = None,
) -> dict[str, Any]:
    if not project_name.strip() or not route_a_section_ids:
        raise ValueError("project_name and route_a_section_ids are required")
    route_b = route_b_section_ids or []
    if set(route_a_section_ids) & set(route_b):
        raise ValueError("paired independent routes cannot reuse section IDs; use a reviewed shared topology")
    catalog = load_network_diagram_catalog(settings, catalog_id)
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    requested = [*route_a_section_ids, *route_b, *[item["section_id"] for item in (cross_connections or [])]]
    missing = sorted({section_id for section_id in requested if section_id not in by_id})
    conflicted = sorted({section_id for section_id in requested if section_id in by_id and not by_id[section_id]["consistent"]})
    if missing or conflicted:
        return {
            "state": "topology_draft_blocked", "catalog_id": catalog_id,
            "missing_section_ids": missing, "conflicting_section_ids": conflicted,
            "focused_questions": [
                *( [f"Transcribe missing section IDs: {missing}."] if missing else [] ),
                *( [f"Resolve catalog conflicts for section IDs: {conflicted}."] if conflicted else [] ),
            ],
        }
    total_nodes = len(route_a_section_ids) + 1 + (len(route_b) + 1 if route_b else 0)
    if total_nodes > 999:
        raise ValueError("draft would exceed the SES 1-999 node-ID range")
    nodes = []
    sections = []

    def add_route(route: list[int], start_node: int, route_name: str) -> tuple[list[int], dict[int, int]]:
        route_nodes = list(range(start_node, start_node + len(route) + 1))
        endpoint_after = {}
        for index, section_id in enumerate(route):
            observation = by_id[section_id]["observations"][0]
            item = {
                "id": section_id, "kind": "track", "from_node": route_nodes[index], "to_node": route_nodes[index + 1],
                "length_m": observation["length_ft"] / 3.280839895,
                "area_m2": observation["area_sq_ft"] / 10.7639104167,
                "gradient_percent": _gradient(gradients_by_section, section_id),
                "source_type": "managed_vector_catalog", "source_page": observation["page"],
                "source_label": observation["label"], "topology_confidence": "proposed_from_ordered_route",
            }
            if observation.get("perimeter_ft") is not None:
                item["perimeter_m"] = observation["perimeter_ft"] / 3.280839895
            sections.append(item); endpoint_after[section_id] = route_nodes[index + 1]
        for index, node_id in enumerate(route_nodes):
            nodes.append({
                "id": node_id, "kind": "portal" if index == 0 else ("route_boundary" if index == len(route_nodes)-1 else "route_point"),
                "synthetic_transcription_id": True, "route": route_name,
            })
        return route_nodes, endpoint_after

    _, after_a = add_route(route_a_section_ids, 1, "A")
    after_b = {}
    if route_b:
        _, after_b = add_route(route_b, len(route_a_section_ids) + 2, "B")
    for connection in cross_connections or []:
        sid = connection["section_id"]
        if connection.get("route_a_after_section_id") not in after_a or connection.get("route_b_after_section_id") not in after_b:
            raise ValueError(f"cross connection {sid} references a section outside its ordered route")
        observation = by_id[sid]["observations"][0]
        sections.append({
            "id": sid, "kind": "cross_passage",
            "from_node": after_a[connection["route_a_after_section_id"]],
            "to_node": after_b[connection["route_b_after_section_id"]],
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": observation["area_sq_ft"] / 10.7639104167,
            **({"perimeter_m": observation["perimeter_ft"] / 3.280839895} if observation.get("perimeter_ft") is not None else {}),
            "gradient_percent": _gradient(gradients_by_section, sid) or 0.0,
            "source_type": "managed_vector_catalog", "source_page": observation["page"],
            "source_label": observation["label"], "topology_confidence": "proposed_from_explicit_cross_connection",
        })
    graph = validate_network_diagram_interpretation(nodes, sections)
    missing_gradients = [item["id"] for item in sections if item.get("gradient_percent") is None]
    geometry_blockers = []
    for item in sections:
        area = item["area_m2"] * 10.7639104167
        perimeter = item.get("perimeter_m")
        perimeter_ft = perimeter * 3.280839895 if perimeter is not None else None
        issues = []
        if not 75 <= area <= 10000:
            issues.append("area outside SES 75-10,000 sq ft range")
        if perimeter_ft is not None and not 30 <= perimeter_ft <= 1000:
            issues.append("perimeter outside SES 30-1,000 ft range")
        if perimeter_ft is not None and perimeter_ft**2 < 4 * math.pi * area:
            issues.append("perimeter geometrically inconsistent with area")
        if issues:
            geometry_blockers.append({"section_id": item["id"], "issues": issues})
    relation_blocked = len(nodes) > len(sections) + 1
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-topology-drafts" / draft_id
    root.mkdir(parents=True, exist_ok=False)
    svg_path = root / "topology-preview.svg"
    _write_svg(svg_path, route_a_section_ids, route_b, cross_connections or [])
    routes = [{"name": f"{project_name} route A", "section_sequence": route_a_section_ids, "reference_node_id": 1}]
    if route_b:
        routes.append({"name": f"{project_name} route B", "section_sequence": route_b, "reference_node_id": len(route_a_section_ids) + 2})
    if missing_gradients:
        status = "gradient_review_required"
    elif geometry_blockers or relation_blocked:
        status = "ses_geometry_review_required"
    else:
        status = "ready_for_conversion_plan"
    focused_questions = []
    if missing_gradients:
        focused_questions.append(f"Provide or confirm gradient_percent for sections: {missing_gradients}.")
    if geometry_blockers:
        focused_questions.append(f"Resolve SES geometry blockers: {geometry_blockers}.")
    if relation_blocked:
        focused_questions.append("Connect the proposed components or provide a reviewed boundary/plenum representation; SES node count exceeds sections plus one.")
    manifest = {
        "draft_id": draft_id, "created_at": datetime.now(timezone.utc).isoformat(), "project_name": project_name,
        "status": status, "catalog_id": catalog_id, "catalog_sha256": hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest(),
        "source_pdf": catalog["source_pdf"], "source_pdf_sha256": catalog["source_sha256"],
        "nodes": nodes, "sections": sections, "routes": routes,
        "cross_connections": cross_connections or [], "graph_validation": graph,
        "missing_gradient_section_ids": missing_gradients,
        "ses_geometry_blockers": geometry_blockers,
        "node_section_relation_blocked": relation_blocked,
        "focused_questions": focused_questions,
        "preview_svg_path": str(svg_path),
        "limitations": [
            "Route order and cross-connections are proposals requiring visual review.",
            "Synthetic nodes are not drawing node IDs.",
            "Station merges/shared sections require a reviewed explicit topology.",
        ],
    }
    manifest_path = root / "topology-draft.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "draft_id": draft_id, "status": status, "manifest_path": str(manifest_path),
        "preview_svg_path": str(svg_path), "graph_summary": graph["counts"],
        "route_section_counts": [len(item["section_sequence"]) for item in routes],
        "missing_gradient_section_ids": missing_gradients,
        "ses_geometry_blockers": geometry_blockers,
        "node_section_relation_blocked": relation_blocked,
        "focused_questions": manifest["focused_questions"],
    }


def load_topology_draft(settings: Settings, draft_id: str) -> dict[str, Any]:
    if not MANAGED_ID_PATTERN.fullmatch(draft_id):
        raise ValueError("invalid topology draft ID")
    root = (settings.generation_root / "diagram-topology-drafts").resolve()
    path = (root / draft_id / "topology-draft.json").resolve()
    if root not in path.parents or not path.is_file():
        raise FileNotFoundError(f"unknown topology draft {draft_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def extend_topology_draft_with_catalog_sections(
    settings: Settings,
    draft_id: str,
    new_nodes: list[dict[str, Any]],
    section_connections: list[dict[str, Any]],
) -> dict[str, Any]:
    """Create a new immutable draft by attaching reviewed catalog-backed branches."""
    if not section_connections:
        raise ValueError("section_connections is required")
    parent_draft = load_topology_draft(settings, draft_id)
    catalog = load_network_diagram_catalog(settings, parent_draft["catalog_id"])
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    nodes = [dict(item) for item in parent_draft["nodes"]]
    sections = [dict(item) for item in parent_draft["sections"]]
    existing_nodes = {int(item["id"]) for item in nodes}
    existing_sections = {int(item["id"]) for item in sections}
    added_node_ids: set[int] = set()
    for item in new_nodes:
        node_id = int(item.get("id", 0))
        kind = str(item.get("kind", "")).strip()
        if not 1 <= node_id <= 999 or not kind:
            raise ValueError("new node IDs must be 1-999 and kind is required")
        if node_id in existing_nodes or node_id in added_node_ids:
            raise ValueError(f"duplicate or existing node ID {node_id}")
        added_node_ids.add(node_id)
        nodes.append({"id": node_id, "kind": kind, "synthetic_transcription_id": True,
                      "review_note": item.get("review_note")})
    known_nodes = existing_nodes | added_node_ids
    added_section_ids: set[int] = set()
    added_sections = []
    for connection in section_connections:
        section_id = int(connection.get("section_id", 0))
        if section_id in existing_sections or section_id in added_section_ids:
            raise ValueError(f"duplicate or existing section ID {section_id}")
        reviewed_geometry = connection.get("reviewed_geometry")
        if section_id in by_id and reviewed_geometry is None:
            evidence = by_id[section_id]
            if not evidence["consistent"]:
                raise ValueError(f"section {section_id} has conflicting catalog geometry")
            observation = evidence["observations"][0]
            source_type = "managed_vector_catalog"
        elif reviewed_geometry is not None:
            required = {"area_sq_ft", "length_ft", "source_page", "source_label", "review_note"}
            absent = sorted(required - set(reviewed_geometry))
            if absent:
                raise ValueError(f"reviewed geometry for section {section_id} is missing fields: {absent}")
            if not str(reviewed_geometry["review_note"]).strip():
                raise ValueError("reviewed geometry requires a non-empty review_note")
            observation = {
                "section_id": section_id, "area_sq_ft": float(reviewed_geometry["area_sq_ft"]),
                "length_ft": float(reviewed_geometry["length_ft"]),
                "perimeter_ft": reviewed_geometry.get("perimeter_ft"),
                "page": int(reviewed_geometry["source_page"]),
                "label": str(reviewed_geometry["source_label"]),
                "source": "reviewed_visual_geometry",
                "review_note": str(reviewed_geometry["review_note"]),
            }
            if observation["area_sq_ft"] <= 0 or observation["length_ft"] <= 0:
                raise ValueError("reviewed visual geometry must be positive")
            if observation["perimeter_ft"] is not None:
                observation["perimeter_ft"] = float(observation["perimeter_ft"])
            source_type = "reviewed_visual_geometry"
        else:
            raise ValueError(f"section {section_id} is missing from the catalog and requires reviewed_geometry")
        start, end = int(connection.get("from_node", 0)), int(connection.get("to_node", 0))
        if start not in known_nodes or end not in known_nodes or start == end:
            raise ValueError(f"section {section_id} must connect two different known nodes")
        gradient = connection.get("gradient_percent")
        if gradient is None:
            raise ValueError(f"section {section_id} requires reviewed gradient_percent")
        section = {
            "id": section_id, "kind": str(connection.get("kind", "other")),
            "from_node": start, "to_node": end,
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": observation["area_sq_ft"] / 10.7639104167,
            "gradient_percent": float(gradient), "source_type": source_type,
            "source_page": observation["page"], "source_label": observation["label"],
            "topology_confidence": "reviewed_catalog_branch_attachment",
            "review_note": connection.get("review_note"),
        }
        if reviewed_geometry is not None:
            section["reviewed_geometry"] = observation
        if observation.get("perimeter_ft") is not None:
            section["perimeter_m"] = observation["perimeter_ft"] / 3.280839895
        for field in ("stack_height_m", "grate_area_m2", "roughness_m"):
            if connection.get(field) is not None:
                section[field] = float(connection[field])
        sections.append(section); added_sections.append(section); added_section_ids.add(section_id)
    graph = validate_network_diagram_interpretation(nodes, sections)
    relation_blocked = len(nodes) > len(sections) + 1
    focused = []
    if not graph["valid"] or graph["counts"]["warnings"]:
        focused.append(f"Resolve topology graph diagnostics: {graph['diagnostics']}.")
    if relation_blocked:
        focused.append("SES node count exceeds sections plus one.")
    status = "ready_for_conversion_plan" if not focused else "topology_review_required"
    new_draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-topology-drafts" / new_draft_id
    root.mkdir(parents=True, exist_ok=False)
    svg_path = root / "ancillary-preview.svg"
    width, height = 900, 80 + 70 * len(added_sections)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
           '<rect width="100%" height="100%" fill="white"/><style>text{font:14px sans-serif}.s{stroke:#174ea6;stroke-width:4}.n{fill:white;stroke:#202124;stroke-width:2}</style>',
           f'<text x="20" y="28">Ancillary extension of topology draft {html.escape(draft_id)}</text>']
    for index, section in enumerate(added_sections):
        y = 70 + index * 70
        svg.extend([f'<circle class="n" cx="170" cy="{y}" r="8"/>', f'<circle class="n" cx="730" cy="{y}" r="8"/>',
                    f'<line class="s" x1="178" y1="{y}" x2="722" y2="{y}"/>',
                    f'<text x="125" y="{y+5}">node {section["from_node"]}</text>',
                    f'<text x="740" y="{y+5}">node {section["to_node"]}</text>',
                    f'<text x="450" y="{y-10}" text-anchor="middle">section {section["id"]} ({html.escape(section["kind"])})</text>'])
    svg.append('</svg>'); svg_path.write_text("\n".join(svg), encoding="utf-8")
    manifest = {
        **{key: value for key, value in parent_draft.items() if key not in {"draft_id", "created_at", "status", "nodes", "sections", "graph_validation", "focused_questions", "preview_svg_path"}},
        "draft_id": new_draft_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "status": status, "parent_topology_draft_id": draft_id,
        "nodes": nodes, "sections": sections, "graph_validation": graph,
        "added_node_ids": sorted(added_node_ids), "added_section_ids": sorted(added_section_ids),
        "node_section_relation_blocked": relation_blocked, "focused_questions": focused,
        "preview_svg_path": str(svg_path),
    }
    manifest_path = root / "topology-draft.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"draft_id": new_draft_id, "status": status, "parent_topology_draft_id": draft_id,
            "manifest_path": str(manifest_path), "preview_svg_path": str(svg_path),
            "graph_summary": graph["counts"], "added_node_ids": sorted(added_node_ids),
            "added_section_ids": sorted(added_section_ids), "focused_questions": focused}


def orient_topology_draft_routes(
    settings: Settings,
    draft_id: str,
    route_directions: list[str],
    negate_route_gradients: bool = False,
    review_note: str = "",
) -> dict[str, Any]:
    """Create an immutable draft with reviewed route travel and gradient directions."""
    draft = load_topology_draft(settings, draft_id)
    routes = [dict(item) for item in draft["routes"]]
    if len(route_directions) != len(routes) or any(value not in {"as_drawn", "reverse"} for value in route_directions):
        raise ValueError("route_directions must provide as_drawn or reverse for every route")
    if not review_note.strip():
        raise ValueError("review_note is required for route orientation")
    sections = [dict(item) for item in draft["sections"]]
    by_id = {int(item["id"]): item for item in sections}
    route_section_ids = {int(value) for route in routes for value in route["section_sequence"]}
    if negate_route_gradients:
        for section_id in route_section_ids:
            gradient = by_id[section_id].get("gradient_percent")
            if gradient is None:
                raise ValueError(f"route section {section_id} has no gradient to orient")
            by_id[section_id]["gradient_percent"] = -float(gradient)
            by_id[section_id]["gradient_orientation_review"] = review_note
    oriented = []
    for route, direction in zip(routes, route_directions):
        sequence = [int(value) for value in route["section_sequence"]]
        current = int(route["reference_node_id"])
        for section_id in sequence:
            section = by_id[section_id]
            start, end = int(section["from_node"]), int(section["to_node"])
            if current == start:
                current = end
            elif current == end:
                current = start
            else:
                raise ValueError(f"route {route['name']} is not contiguous at section {section_id}")
        if direction == "reverse":
            route["section_sequence"] = list(reversed(sequence))
            route["reference_node_id"] = current
        route["travel_direction"] = direction
        route["orientation_review_note"] = review_note
        oriented.append(route)
    validation_plan = build_network_diagram_conversion_plan(
        settings, draft["source_pdf"], draft["project_name"], draft["nodes"], sections, oriented, None,
    )
    focused = validation_plan.get("focused_questions", [])
    status = "ready_for_conversion_plan" if validation_plan.get("readiness", {}).get("route_core_ready") else "topology_review_required"
    new_draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-topology-drafts" / new_draft_id
    root.mkdir(parents=True, exist_ok=False)
    svg_path = root / "route-orientation.svg"
    arrows = []
    for index, route in enumerate(oriented):
        y = 70 + index * 80; reversed_route = route["travel_direction"] == "reverse"
        x1, x2 = (760, 140) if reversed_route else (140, 760)
        arrows.extend([f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#174ea6" stroke-width="5" marker-end="url(#a)"/>',
                       f'<text x="450" y="{y-15}" text-anchor="middle">{html.escape(route["name"])}</text>'])
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="250">',
           '<defs><marker id="a" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#174ea6"/></marker></defs>',
           '<rect width="100%" height="100%" fill="white"/><style>text{font:14px sans-serif}</style>',
           *arrows, '</svg>']
    svg_path.write_text("\n".join(svg), encoding="utf-8")
    manifest = {
        **{key: value for key, value in draft.items() if key not in {"draft_id", "created_at", "status", "sections", "routes", "focused_questions", "preview_svg_path"}},
        "draft_id": new_draft_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "status": status, "parent_topology_draft_id": draft_id, "sections": sections,
        "routes": oriented, "route_orientation_review": {"route_directions": route_directions,
        "negate_route_gradients": negate_route_gradients, "review_note": review_note},
        "focused_questions": focused, "preview_svg_path": str(svg_path),
    }
    manifest_path = root / "topology-draft.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"draft_id": new_draft_id, "status": status, "parent_topology_draft_id": draft_id,
            "manifest_path": str(manifest_path), "preview_svg_path": str(svg_path),
            "routes": oriented, "focused_questions": focused}


def draft_shared_route_topology_from_catalog(
    settings: Settings,
    catalog_id: str,
    project_name: str,
    route_a_section_ids: list[int],
    route_b_section_ids: list[int],
    gradients_by_section: dict[str, float] | None = None,
    station_area_threshold_sq_ft: float = 500.0,
    reviewed_section_overrides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not project_name.strip() or not route_a_section_ids or not route_b_section_ids:
        raise ValueError("project_name and both route section lists are required")
    if len(set(route_a_section_ids)) != len(route_a_section_ids) or len(set(route_b_section_ids)) != len(route_b_section_ids):
        raise ValueError("section IDs may appear only once within each route")
    if station_area_threshold_sq_ft <= 0:
        raise ValueError("station_area_threshold_sq_ft must be positive")
    shared = set(route_a_section_ids) & set(route_b_section_ids)
    shared_a = [value for value in route_a_section_ids if value in shared]
    shared_b = [value for value in route_b_section_ids if value in shared]
    if not shared:
        return {"state": "shared_topology_not_applicable", "message": "No shared section IDs; use draft_paired_route_topology_from_catalog."}
    if shared_a != shared_b:
        return {
            "state": "topology_draft_blocked",
            "focused_questions": ["Shared section IDs occur in different orders; provide an explicit reviewed topology."],
            "route_a_shared_order": shared_a, "route_b_shared_order": shared_b,
        }
    catalog = load_network_diagram_catalog(settings, catalog_id)
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    requested = set(route_a_section_ids) | set(route_b_section_ids)
    reviewed_corrections = []
    override_ids: set[int] = set()
    for override in reviewed_section_overrides or []:
        required = {"section_id", "area_sq_ft", "length_ft", "source_page", "source_label", "review_note"}
        absent = sorted(required - set(override))
        if absent:
            raise ValueError(f"reviewed section override is missing fields: {absent}")
        section_id = int(override["section_id"])
        if section_id not in requested:
            raise ValueError(f"reviewed override section {section_id} is not used by either route")
        if section_id in override_ids:
            raise ValueError(f"duplicate reviewed override for section {section_id}")
        if not str(override["review_note"]).strip():
            raise ValueError("review_note must explain every source correction")
        area, length = float(override["area_sq_ft"]), float(override["length_ft"])
        perimeter = override.get("perimeter_ft")
        perimeter = None if perimeter is None else float(perimeter)
        if area <= 0 or length <= 0 or (perimeter is not None and perimeter <= 0):
            raise ValueError("reviewed override geometry must be positive")
        observation = {
            "section_id": section_id, "label": str(override["source_label"]),
            "area_sq_ft": area, "perimeter_ft": perimeter, "length_ft": length,
            "page": int(override["source_page"]), "source": "reviewed_source_correction",
            "review_note": str(override["review_note"]),
        }
        by_id[section_id] = {
            "section_id": section_id, "observations": [observation],
            "variant_count": 1, "consistent": True, "reviewed_override": True,
        }
        override_ids.add(section_id)
        reviewed_corrections.append(observation)
    missing = sorted(requested - set(by_id))
    conflicted = sorted(section_id for section_id in requested if section_id in by_id and not by_id[section_id]["consistent"])
    if missing or conflicted:
        return {
            "state": "topology_draft_blocked", "missing_section_ids": missing,
            "conflicting_section_ids": conflicted,
            "focused_questions": [
                *( [f"Transcribe missing section IDs: {missing}."] if missing else [] ),
                *( [f"Resolve catalog conflicts for section IDs: {conflicted}."] if conflicted else [] ),
            ],
        }

    parent: dict[int, int] = {}
    next_raw = 1
    edges: dict[int, tuple[int, int]] = {}

    def new_node() -> int:
        nonlocal next_raw
        value = next_raw; next_raw += 1; parent[value] = value
        return value

    def find(value: int) -> int:
        while parent[value] != value:
            parent[value] = parent[parent[value]]; value = parent[value]
        return value

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    start_a = new_node(); current = start_a
    for section_id in route_a_section_ids:
        end = new_node(); edges[section_id] = (current, end); current = end
    end_a = current
    start_b = new_node(); current = start_b
    for section_id in route_b_section_ids:
        if section_id in edges:
            start, end = edges[section_id]
            union(current, start); current = end
        else:
            end = new_node(); edges[section_id] = (current, end); current = end
    end_b = current
    representatives = sorted({find(value) for value in parent})
    canonical = {value: index + 1 for index, value in enumerate(representatives)}

    blocks: list[list[int]] = []
    previous_shared_index: int | None = None
    for index, section_id in enumerate(route_a_section_ids):
        if section_id in shared:
            if blocks and previous_shared_index == index - 1:
                blocks[-1].append(section_id)
            else:
                blocks.append([section_id])
            previous_shared_index = index

    sections = []
    for section_id in dict.fromkeys([*route_a_section_ids, *route_b_section_ids]):
        observation = by_id[section_id]["observations"][0]
        start, end = edges[section_id]
        area = observation["area_sq_ft"]
        item = {
            "id": section_id,
            "kind": "station" if section_id in shared and area >= station_area_threshold_sq_ft else ("shared_track" if section_id in shared else "track"),
            "from_node": canonical[find(start)], "to_node": canonical[find(end)],
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": area / 10.7639104167,
            "gradient_percent": _gradient(gradients_by_section, section_id),
            "source_type": observation.get("source", "managed_vector_catalog"), "source_page": observation["page"],
            "source_label": observation["label"],
            "topology_confidence": "proposed_shared_id_reuse" if section_id in shared else "proposed_from_ordered_route",
        }
        if observation.get("perimeter_ft") is not None:
            item["perimeter_m"] = observation["perimeter_ft"] / 3.280839895
        sections.append(item)
    node_ids = sorted({item[endpoint] for item in sections for endpoint in ("from_node", "to_node")})
    degrees = {node_id: 0 for node_id in node_ids}
    for item in sections:
        degrees[item["from_node"]] += 1; degrees[item["to_node"]] += 1
    start_ids = {canonical[find(start_a)], canonical[find(start_b)]}
    end_ids = {canonical[find(end_a)], canonical[find(end_b)]}
    nodes = [{
        "id": node_id,
        "kind": "portal" if node_id in start_ids else ("route_boundary" if node_id in end_ids else ("junction" if degrees[node_id] > 2 else "route_point")),
        "synthetic_transcription_id": True,
    } for node_id in node_ids]
    graph = validate_network_diagram_interpretation(nodes, sections)
    missing_gradients = [item["id"] for item in sections if item["gradient_percent"] is None]
    geometry_blockers = []
    for item in sections:
        area = item["area_m2"] * 10.7639104167
        perimeter_ft = item.get("perimeter_m", 0) * 3.280839895 if item.get("perimeter_m") is not None else None
        issues = []
        if not 75 <= area <= 10000: issues.append("area outside SES 75-10,000 sq ft range")
        if perimeter_ft is not None and not 30 <= perimeter_ft <= 1000: issues.append("perimeter outside SES 30-1,000 ft range")
        if perimeter_ft is not None and perimeter_ft**2 < 4 * math.pi * area: issues.append("perimeter geometrically inconsistent with area")
        if issues: geometry_blockers.append({"section_id": item["id"], "issues": issues})
    focused = []
    if missing_gradients: focused.append(f"Provide or confirm gradient_percent for sections: {missing_gradients}.")
    if geometry_blockers: focused.append(f"Resolve SES geometry blockers: {geometry_blockers}.")
    if not graph["valid"]: focused.append(f"Resolve topology graph errors: {graph['issues']}.")
    status = "ready_for_conversion_plan" if not focused else ("gradient_review_required" if missing_gradients else ("ses_geometry_review_required" if geometry_blockers else "topology_review_required"))
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-topology-drafts" / draft_id; root.mkdir(parents=True, exist_ok=False)
    svg_path = root / "topology-preview.svg"; _write_svg(svg_path, route_a_section_ids, route_b_section_ids, [], blocks)
    routes = [
        {"name": f"{project_name} route A", "section_sequence": route_a_section_ids, "reference_node_id": canonical[find(start_a)]},
        {"name": f"{project_name} route B", "section_sequence": route_b_section_ids, "reference_node_id": canonical[find(start_b)]},
    ]
    block_summaries = []
    for block in blocks:
        areas = [next(item["area_m2"] for item in sections if item["id"] == sid) * 10.7639104167 for sid in block]
        block_summaries.append({
            "section_ids": block, "proposed_kind": "station_volume" if sum(areas)/len(areas) >= station_area_threshold_sq_ft else "shared_track_or_crossover",
            "average_area_sq_ft": round(sum(areas)/len(areas), 6), "confidence": "proposal_requires_visual_review",
        })
    manifest = {
        "draft_id": draft_id, "created_at": datetime.now(timezone.utc).isoformat(), "project_name": project_name,
        "status": status, "catalog_id": catalog_id, "source_pdf": catalog["source_pdf"], "source_pdf_sha256": catalog["source_sha256"],
        "nodes": nodes, "sections": sections, "routes": routes, "shared_blocks": block_summaries,
        "reviewed_section_corrections": reviewed_corrections,
        "graph_validation": graph, "missing_gradient_section_ids": missing_gradients,
        "ses_geometry_blockers": geometry_blockers, "focused_questions": focused,
        "preview_svg_path": str(svg_path),
        "limitations": ["Shared-ID reuse is proposed from ordered routes and requires visual approval.", "Reversed shared-section order requires explicit topology."],
    }
    manifest_path = root / "topology-draft.json"; manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "draft_id": draft_id, "status": status, "manifest_path": str(manifest_path), "preview_svg_path": str(svg_path),
        "graph_summary": graph["counts"], "shared_blocks": block_summaries,
        "reviewed_section_corrections": reviewed_corrections,
        "missing_gradient_section_ids": missing_gradients, "ses_geometry_blockers": geometry_blockers,
        "focused_questions": focused,
    }


def approve_topology_draft_to_conversion_plan(
    settings: Settings, draft_id: str, ancillaries: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    draft = load_topology_draft(settings, draft_id)
    if draft["status"] != "ready_for_conversion_plan":
        return {"state": "approval_blocked", "draft_id": draft_id, "blocking_issues": draft["focused_questions"]}
    result = build_network_diagram_conversion_plan(
        settings, draft["source_pdf"], draft["project_name"],
        draft["nodes"], draft["sections"], draft["routes"], ancillaries,
    )
    result["topology_draft_id"] = draft_id
    return result
