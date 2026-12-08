"""Build the catalog-backed Baltimore route core across PDF pages 1 and 2."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from build_baltimore_page1_fragment import CROSS_PASSAGES, TRACK_100, TRACK_200, build as build_page1


STATION_CORE = [500, 502, 503, 504, 506, 507, 510, 512]
ROUTE_100_EXTENSION = [118, *STATION_CORE, 120, 122]
ROUTE_200_EXTENSION = [218, *STATION_CORE, 220, 222]


def build(catalog: dict) -> dict:
    page1 = build_page1(catalog)
    by_id = {item["section_id"]: item for item in catalog["sections"]}
    sections = [dict(item) for item in page1["sections"]]

    def add(section_id: int, start: int, end: int, kind: str) -> None:
        observations = [
            item for item in by_id.get(section_id, {}).get("observations", [])
            if item["page"] == 2
        ]
        variants = {
            (item["area_sq_ft"], item["perimeter_ft"], item["length_ft"])
            for item in observations
        }
        if len(variants) != 1:
            raise ValueError(f"Section {section_id} lacks one page-2 geometry")
        observation = observations[0]
        sections.append({
            "id": section_id, "kind": kind, "from_node": start, "to_node": end,
            "length_m": observation["length_ft"] / 3.280839895,
            "area_m2": observation["area_sq_ft"] / 10.7639104167,
            "perimeter_m": observation["perimeter_ft"] / 3.280839895,
            "gradient_percent": -0.35,
            "gradient_source": "page_2_chainage_zone_interpretation",
            "source_type": "vector_text", "source_page": 2,
            "source_label": observation["label"],
        })

    add(118, 10, 500, "station_transition")
    add(218, 110, 500, "station_transition")
    station_nodes = [500, 501, 502, 503, 504, 505, 506, 507, 513]
    for section_id, start, end in zip(STATION_CORE, station_nodes, station_nodes[1:]):
        add(section_id, start, end, "station")
    add(120, 513, 11, "station_transition")
    add(122, 11, 12, "track")
    add(220, 513, 111, "station_transition")
    add(222, 111, 112, "track")

    def classified_nodes(selected_sections: list[dict]) -> list[dict]:
        node_ids = sorted({
            endpoint for item in selected_sections for endpoint in (item["from_node"], item["to_node"])
        })
        degrees = {node_id: 0 for node_id in node_ids}
        for item in selected_sections:
            degrees[item["from_node"]] += 1
            degrees[item["to_node"]] += 1
        result = []
        for node_id in node_ids:
            kind = "route_point"
            if node_id in {1, 101}:
                kind = "portal"
            elif degrees[node_id] == 1:
                kind = "route_boundary"
            elif degrees[node_id] > 2:
                kind = "junction"
            result.append({"id": node_id, "kind": kind, "synthetic_transcription_id": True})
        return result

    routes = [
        {"name": "100-series track through Mondawmin", "section_sequence": [*TRACK_100, *ROUTE_100_EXTENSION], "reference_node_id": 1},
        {"name": "200-series track through Mondawmin", "section_sequence": [*TRACK_200, *ROUTE_200_EXTENSION], "reference_node_id": 101},
    ]
    solver_sections = []
    for item in sections:
        if item["id"] in CROSS_PASSAGES:
            continue
        candidate = dict(item)
        if item["id"] in STATION_CORE:
            candidate["drawing_perimeter_m"] = candidate.pop("perimeter_m")
            candidate["perimeter_policy"] = "reviewable_generated_minimum_due_to_drawing_area_perimeter_inconsistency"
        solver_sections.append(candidate)
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "pages_1_2_route_core_requires_visual_review",
        "source_pdf": catalog["source_pdf"], "source_pdf_sha256": catalog["source_sha256"],
        "source_pages": [1, 2], "routes": routes,
        "nodes": classified_nodes(sections),
        "sections": sorted(sections, key=lambda item: item["id"]),
        "solver_candidate": {
            "status": "catalog_backed_route_core_cross_passages_omitted",
            "nodes": classified_nodes(solver_sections),
            "sections": sorted(solver_sections, key=lambda item: item["id"]),
            "routes": routes, "omitted_sections": sorted(CROSS_PASSAGES),
            "conceptual_sections": [],
            "perimeter_default_sections": STATION_CORE,
            "scope": "Experimental route-core SES record acceptance; active station systems excluded.",
        },
        "quarantined": [
            {"section_ids": sorted(CROSS_PASSAGES), "reason": "drawn dimensions fall below SES Form 3 minimums"},
            {"section_ids": [808, 809, 811, 812, 903, 905, 906, 907, 908, 910], "reason": "fresh-air and active fan topology requires equipment review"},
            {"section_ids": [515, 516, 517, 518, 519, 520, 521, 522, 525], "reason": "station ancillary/entrance branches excluded from route-core increment"},
        ],
        "page_2_evidence": catalog["page_annotations"][1],
        "review_items": [
            "Confirm the page-1/page-2 connections at sections 116/216 to 118/218.",
            "Confirm the shared-station merge at node 500 and split at node 513.",
            "The page-wide 0.35% grade is assigned as -0.35% in route order; confirm sign.",
            "Station-core area 806 sq ft and perimeter 89 ft are geometrically inconsistent; review topology preserves both while solver subset defaults perimeter.",
            "Review entrance, fresh-air, fan and station ancillary topology separately.",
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
        "solver_nodes": len(result["solver_candidate"]["nodes"]),
        "solver_sections": len(result["solver_candidate"]["sections"]),
        "route_lengths_ft": {
            route["name"]: sum(
                next(item["length_m"] for item in result["sections"] if item["id"] == section_id)
                for section_id in route["section_sequence"]
            ) * 3.280839895 for route in result["routes"]
        },
    }, indent=2))


if __name__ == "__main__":
    main()
