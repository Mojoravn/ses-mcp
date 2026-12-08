"""Build a conservative PL3 route skeleton from the extracted vector catalog.

The skeleton uses synthetic transcription nodes. It does not claim that those IDs are
SES node numbers and it intentionally excludes ambiguous crossover branches.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


BL_ROUTE = [
    100, 102, 104, 106, 108, 110,
    500, 502, 504, 506, 508, 510,
    111, 112, 114, 117, 118, 120,
    122, 124, 126, 127,
]

BR_ROUTE = [
    200, 202, 204, 106, 208, 210,
    500, 502, 504, 506, 508, 510,
    211, 212, 217, 218, 220,
    222, 224, 226, 227,
]

SHEET_1_GRADIENTS = {
    100: 0.20, 200: 0.20,
    102: 0.0, 202: 0.0, 104: 0.0, 204: 0.0,
    106: 0.0, 108: 0.0, 208: 0.0, 110: 0.0, 210: 0.0,
    500: 0.0, 502: 0.0, 504: 0.0, 506: 0.0, 508: 0.0, 510: 0.0,
    111: 0.0, 211: 0.0, 112: 0.0, 212: 0.0, 114: 0.0,
    117: 0.0, 217: 0.0, 118: 0.0, 218: 0.0,
    120: -1.01, 220: -1.01,
    122: -1.01, 222: -1.01, 124: -1.01, 224: -1.01,
    126: 0.0, 226: 0.0, 127: 0.0, 227: 0.0,
}


def build(catalog: dict) -> dict:
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    sections_by_id = {}
    nodes_by_id = {}
    endpoints = {}
    unresolved = []

    def node(node_id: int) -> None:
        nodes_by_id.setdefault(node_id, {
            "id": node_id, "kind": "route_point", "synthetic_transcription_id": True,
        })

    def section(section_id: int, start: int, end: int) -> None:
        entry = by_id.get(section_id)
        if entry is None:
            raise ValueError(f"Section {section_id} is missing from the vector catalog")
        if not entry["consistent"]:
            unresolved.append({
                "section_id": section_id,
                "issue": "conflicting geometry variants",
                "observations": entry["observations"],
            })
            return
        observation = entry["observations"][0]
        node(start); node(end)
        candidate = {
            "id": section_id,
            "kind": "station" if 500 <= section_id <= 510 else "track",
            "from_node": start, "to_node": end,
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": observation["area_sq_ft"] / 10.7639104167,
            "gradient_percent": SHEET_1_GRADIENTS.get(section_id),
            "source_page": observation["page"],
            "source_label": observation["label"],
        }
        existing = sections_by_id.get(section_id)
        if existing and (existing["from_node"], existing["to_node"]) != (start, end):
            raise ValueError(f"Shared section {section_id} has inconsistent synthetic endpoints")
        sections_by_id[section_id] = candidate
        endpoints[section_id] = (start, end)

    # BL establishes the shared crossover/station spine.
    sheet_1_bl = BL_ROUTE[:18]
    for position, section_id in enumerate(sheet_1_bl):
        section(section_id, 1 + position, 2 + position)

    # BR joins the already established shared sections rather than duplicating them.
    section(200, 101, 102)
    section(202, 102, 103)
    section(204, 103, endpoints[106][0])
    section(208, endpoints[106][1], 104)
    section(210, 104, endpoints[500][0])
    section(211, endpoints[510][1], 105)
    section(212, 105, 106)
    section(217, 106, 107)
    section(218, 107, 108)
    section(220, 108, 109)
    section(122, endpoints[120][1], 20)
    section(124, 20, 21)
    section(126, 21, 22)
    section(127, 22, 23)
    section(222, endpoints[220][1], 110)
    section(224, 110, 111)
    section(226, 111, 112)
    section(227, 112, 113)
    degrees = {node_id: 0 for node_id in nodes_by_id}
    for item in sections_by_id.values():
        degrees[item["from_node"]] += 1; degrees[item["to_node"]] += 1
    for node_id, item in nodes_by_id.items():
        if degrees[node_id] == 1:
            item["kind"] = "route_boundary"
        elif degrees[node_id] > 2:
            item["kind"] = "junction"
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "partial_twin_track_through_sheet_2_conflict_boundary",
        "source_pdf": catalog["source_pdf"],
        "source_pdf_sha256": catalog["source_sha256"],
        "catalog_conflicts": catalog["conflicts"],
        "routes": [
            {"name": "PL3 BL through section 127", "section_sequence": BL_ROUTE, "reference_node_id": 1},
            {"name": "PL3 BR through section 227", "section_sequence": BR_ROUTE, "reference_node_id": 101},
        ],
        "nodes": sorted(nodes_by_id.values(), key=lambda item: item["id"]),
        "sections": sorted(sections_by_id.values(), key=lambda item: item["id"]),
        "unresolved": unresolved,
        "review_items": [
            "Synthetic node IDs describe route order only and are not asserted SES node IDs.",
            "Confirm the path through both No. 9 double-crossover areas.",
            "Confirm the gradient sign against the diagram chainage arrow before SES generation.",
            "Confirm BR merge/split connectivity at shared section 106 and station sections 500-510.",
            "Add station branches, entrances, fans, shafts and cross-passages separately.",
            "Do not extend through sections 128/228 until their conflicting labels are resolved.",
            "The current route boundaries intentionally stop immediately before 128/228.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    result = build(catalog)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": result["status"],
        "node_count": len(result["nodes"]),
        "section_count": len(result["sections"]),
        "route_lengths_ft": {
            route["name"]: sum(
                next(item["length_m"] for item in result["sections"] if item["id"] == section_id)
                for section_id in route["section_sequence"]
            ) * 3.280839895
            for route in result["routes"]
        },
        "unresolved_count": len(result["unresolved"]),
    }, indent=2))


if __name__ == "__main__":
    main()
