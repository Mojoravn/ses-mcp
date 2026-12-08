"""Build a conservative catalog-backed Baltimore network fragment from PDF page 1."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


TRACK_100 = list(range(100, 118, 2))
TRACK_200 = list(range(200, 218, 2))
CROSS_PASSAGES = {800: 1, 801: 2, 802: 4, 803: 5, 807: 7}
GRADIENTS = {
    100: -4.0, 102: -4.0, 104: -4.0,
    106: -3.0, 108: -3.0, 110: -3.0,
    112: 2.0, 114: 2.0, 116: -0.35,
    200: -4.0, 202: -4.0, 204: -4.0,
    206: -3.0, 208: -3.0, 210: -3.0,
    212: 2.0, 214: 2.0, 216: -0.35,
    800: 0.0, 801: 0.0, 802: 0.0, 803: 0.0, 807: 0.0,
}


def build(catalog: dict) -> dict:
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    nodes: dict[int, dict] = {}
    sections = []

    def add_node(node_id: int) -> None:
        nodes.setdefault(node_id, {"id": node_id, "kind": "route_point", "synthetic_transcription_id": True})

    def add_section(section_id: int, start: int, end: int, kind: str) -> None:
        entry = by_id.get(section_id)
        if entry is None or not entry["consistent"]:
            raise ValueError(f"Section {section_id} lacks one consistent catalog geometry")
        observations = [item for item in entry["observations"] if item["page"] == 1]
        if not observations:
            raise ValueError(f"Section {section_id} lacks page-1 geometry")
        observation = observations[0]
        add_node(start); add_node(end)
        sections.append({
            "id": section_id, "kind": kind, "from_node": start, "to_node": end,
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": observation["area_sq_ft"] / 10.7639104167,
            "perimeter_m": observation["perimeter_ft"] / 3.280839895,
            "gradient_percent": GRADIENTS[section_id],
            "gradient_source": "page_1_chainage_zone_interpretation",
            "source_type": "vector_text", "source_page": 1,
            "source_label": observation["label"],
        })

    lower_nodes = list(range(1, 11))
    upper_nodes = list(range(101, 111))
    for position, section_id in enumerate(TRACK_100):
        add_section(section_id, lower_nodes[position], lower_nodes[position + 1], "track")
    for position, section_id in enumerate(TRACK_200):
        add_section(section_id, upper_nodes[position], upper_nodes[position + 1], "track")
    for section_id, node_position in CROSS_PASSAGES.items():
        add_section(section_id, lower_nodes[node_position], upper_nodes[node_position], "cross_passage")

    degrees = {node_id: 0 for node_id in nodes}
    for section in sections:
        degrees[section["from_node"]] += 1
        degrees[section["to_node"]] += 1
    for node_id, node in nodes.items():
        if degrees[node_id] == 1:
            node["kind"] = "portal" if node_id in {1, 101} else "route_boundary"
        elif degrees[node_id] > 2:
            node["kind"] = "junction"

    annotations = catalog["page_annotations"][0]
    solver_sections = [dict(item) for item in sections if item["id"] not in CROSS_PASSAGES]
    for item in solver_sections:
        if item["id"] == 200:
            item["from_node"] = 1
    solver_sections.append({
        "id": 799, "kind": "conceptual_portal_plenum", "from_node": 99, "to_node": 1,
        "length_m": 10 / 3.280839895, "area_m2": 197 / 10.7639104167,
        "perimeter_m": 55 / 3.280839895, "gradient_percent": 0.0,
        "source_type": "explicit_solver_boundary_assumption",
        "source_note": "Conceptual common atmospheric plenum; not a drawing section",
    })
    solver_node_ids = sorted({
        endpoint for item in solver_sections for endpoint in (item["from_node"], item["to_node"])
    })
    solver_degrees = {node_id: 0 for node_id in solver_node_ids}
    for item in solver_sections:
        solver_degrees[item["from_node"]] += 1
        solver_degrees[item["to_node"]] += 1
    solver_nodes = []
    for node_id in solver_node_ids:
        kind = "route_point"
        if node_id == 99:
            kind = "portal"
        elif solver_degrees[node_id] > 2:
            kind = "junction"
        elif solver_degrees[node_id] == 1:
            kind = "route_boundary"
        solver_nodes.append({"id": node_id, "kind": kind, "synthetic_transcription_id": True})
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "page_1_draft_topology_requires_visual_review",
        "source_pdf": catalog["source_pdf"], "source_pdf_sha256": catalog["source_sha256"],
        "source_page": 1,
        "routes": [
            {"name": "100-series track; operating direction unassigned", "section_sequence": TRACK_100, "reference_node_id": 1},
            {"name": "200-series track; operating direction unassigned", "section_sequence": TRACK_200, "reference_node_id": 101},
        ],
        "nodes": sorted(nodes.values(), key=lambda item: item["id"]),
        "sections": sorted(sections, key=lambda item: item["id"]),
        "solver_candidate": {
            "status": "boundary_simplification_cross_passages_omitted",
            "nodes": solver_nodes,
            "sections": sorted(solver_sections, key=lambda item: item["id"]),
            "routes": [
                {"name": "100-series track", "section_sequence": TRACK_100, "reference_node_id": 1},
                {"name": "200-series track", "section_sequence": TRACK_200, "reference_node_id": 1},
            ],
            "omitted_sections": sorted(CROSS_PASSAGES),
            "conceptual_sections": [799],
            "boundary_assumption": "Conceptual section 799 connects one atmospheric portal to a junction feeding both drawn track portals.",
            "scope": "Experimental SES record acceptance only; not the complete drawn topology.",
        },
        "page_evidence": {
            "chainages": annotations["chainages"], "grades_percent": annotations["grades_percent"],
            "features": annotations["feature_counts"], "stations": annotations["station_text"],
            "fan_capacity_notes": annotations["fan_capacity_notes"],
        },
        "quarantined": [
            {"section_ids": [900, 901], "reason": "active fan branches require curve, direction and schedule review"},
        ],
        "review_items": [
            "Confirm both track orders and the page-1/page-2 boundary after sections 116/216.",
            "Grade-zone boundaries reconcile exactly to section lengths; confirm the adopted from-node/to-node signs.",
            "Confirm cross-passage open/closed states for 800/801/802/803/807.",
            "Do not attach fan branches 900/901 until their curves, schedules and directions are reviewed.",
            "Synthetic node IDs are transcription IDs, not drawing node labels.",
            "The solver candidate omits undersized cross-passages rather than changing their drawing dimensions.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(json.loads(args.catalog.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": result["status"], "nodes": len(result["nodes"]),
        "sections": len(result["sections"]),
        "route_lengths_ft": {
            route["name"]: sum(
                next(item["length_m"] for item in result["sections"] if item["id"] == section_id)
                for section_id in route["section_sequence"]
            ) * 3.280839895 for route in result["routes"]
        },
    }, indent=2))


if __name__ == "__main__":
    main()
