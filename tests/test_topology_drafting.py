import json
from pathlib import Path

import pymupdf as fitz

from ses_mcp.config import Settings
from ses_mcp.diagram_extraction import extract_network_diagram_pdf_evidence
from ses_mcp.topology_drafting import (
    approve_topology_draft_to_conversion_plan,
    draft_paired_route_topology_from_catalog,
    draft_shared_route_topology_from_catalog,
    extend_topology_draft_with_catalog_sections,
    orient_topology_draft_routes,
)


def test_drafts_svg_and_approves_paired_topology(tmp_path: Path) -> None:
    diagrams = tmp_path / "diagrams"; diagrams.mkdir()
    pdf = diagrams / "network.pdf"
    document = fitz.open(); page = document.new_page()
    page.insert_text((72, 72), "Seg 10/20:\nA=197ft2\nP=55ft\nL=625ft\nSeg 90:\nA=90ft2\nP=38ft\nL=20ft")
    document.save(pdf); document.close()
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,), network_diagram_roots=(diagrams,))
    catalog = extract_network_diagram_pdf_evidence(settings, str(pdf))
    draft = draft_paired_route_topology_from_catalog(
        settings, catalog["catalog_id"], "Paired test", [10], [20],
        [{"section_id": 90, "route_a_after_section_id": 10, "route_b_after_section_id": 20}],
        {"10": 0, "20": 0, "90": 0},
    )
    assert draft["status"] == "ready_for_conversion_plan"
    assert Path(draft["preview_svg_path"]).is_file()
    assert draft["graph_summary"]["errors"] == 0
    plan = approve_topology_draft_to_conversion_plan(settings, draft["draft_id"])
    assert plan["status"] == "ready_for_record_preview"
    assert plan["topology_draft_id"] == draft["draft_id"]


def test_blocks_draft_when_selected_catalog_id_is_missing(tmp_path: Path) -> None:
    diagrams = tmp_path / "diagrams"; diagrams.mkdir()
    pdf = diagrams / "network.pdf"
    document = fitz.open(); page = document.new_page(); page.insert_text((72, 72), "No sections")
    document.save(pdf); document.close()
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,), network_diagram_roots=(diagrams,))
    catalog = extract_network_diagram_pdf_evidence(settings, str(pdf))
    result = draft_paired_route_topology_from_catalog(settings, catalog["catalog_id"], "Missing", [999])
    assert result["state"] == "topology_draft_blocked"
    assert result["missing_section_ids"] == [999]


def test_drafts_shared_station_merge_and_split_topology(tmp_path: Path) -> None:
    diagrams = tmp_path / "diagrams"; diagrams.mkdir()
    pdf = diagrams / "shared-network.pdf"
    document = fitz.open(); page = document.new_page()
    labels = [
        "Seg 10:\nA=197ft2\nP=55ft\nL=100ft",
        "Seg 30:\nA=197ft2\nP=55ft\nL=100ft",
        "Seg 50/52:\nA=800ft2\nP=110ft\nL=50ft",
        "Seg 20:\nA=197ft2\nP=55ft\nL=100ft",
        "Seg 60/61:\nA=100ft2\nP=40ft\nL=25ft",
    ]
    page.insert_text((72, 72), "\n".join(labels))
    document.save(pdf); document.close()
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,), network_diagram_roots=(diagrams,))
    catalog = extract_network_diagram_pdf_evidence(settings, str(pdf))
    gradients = {str(section_id): 0.0 for section_id in (10, 20, 30, 40, 50, 52)}
    draft = draft_shared_route_topology_from_catalog(
        settings, catalog["catalog_id"], "Shared test",
        [10, 50, 52, 20], [30, 50, 52, 40], gradients,
        reviewed_section_overrides=[{
            "section_id": 40, "area_sq_ft": 197, "perimeter_ft": 55,
            "length_ft": 100, "source_page": 1, "source_label": "Seg 30 (corrected to 40)",
            "review_note": "Reviewed drawing label correction for the paired route.",
        }],
    )
    assert draft["status"] == "ready_for_conversion_plan"
    assert draft["graph_summary"]["nodes"] == 7
    assert draft["graph_summary"]["sections"] == 6
    assert draft["shared_blocks"] == [{
        "section_ids": [50, 52], "proposed_kind": "station_volume",
        "average_area_sq_ft": 800.0, "confidence": "proposal_requires_visual_review",
    }]
    assert Path(draft["preview_svg_path"]).is_file()
    assert draft["reviewed_section_corrections"][0]["source"] == "reviewed_source_correction"
    manifest = json.loads(Path(draft["manifest_path"]).read_text(encoding="utf-8"))
    corrected = next(item for item in manifest["sections"] if item["id"] == 40)
    assert corrected["source_type"] == "reviewed_source_correction"
    extension = extend_topology_draft_with_catalog_sections(
        settings, draft["draft_id"],
        [{"id": 8, "kind": "junction"}, {"id": 9, "kind": "shaft"}],
        [
            {"section_id": 60, "from_node": 1, "to_node": 8, "kind": "station_entrance", "gradient_percent": 0},
            {"section_id": 61, "from_node": 8, "to_node": 9, "kind": "shaft", "gradient_percent": 0},
        ],
    )
    assert extension["status"] == "ready_for_conversion_plan"
    assert extension["added_section_ids"] == [60, 61]
    assert Path(extension["preview_svg_path"]).is_file()
    visual_extension = extend_topology_draft_with_catalog_sections(
        settings, extension["draft_id"], [], [{
            "section_id": 62, "from_node": 2, "to_node": 5, "kind": "shaft",
            "gradient_percent": 0,
            "reviewed_geometry": {
                "area_sq_ft": 100, "length_ft": 25, "source_page": 1,
                "source_label": "CP TYP", "review_note": "Reviewed visual generic geometry.",
            },
        }],
    )
    assert visual_extension["status"] == "ready_for_conversion_plan"
    visual_manifest = json.loads(Path(visual_extension["manifest_path"]).read_text(encoding="utf-8"))
    assert next(item for item in visual_manifest["sections"] if item["id"] == 62)["source_type"] == "reviewed_visual_geometry"
    oriented = orient_topology_draft_routes(
        settings, visual_extension["draft_id"], ["as_drawn", "reverse"], True,
        "Right-hand running; source grades follow the opposite chainage direction.",
    )
    assert oriented["status"] == "ready_for_conversion_plan"
    assert oriented["routes"][1]["section_sequence"] == [40, 52, 50, 30]
    assert oriented["routes"][1]["reference_node_id"] != manifest["routes"][1]["reference_node_id"]
    plan = approve_topology_draft_to_conversion_plan(settings, draft["draft_id"])
    assert plan["status"] == "ready_for_record_preview"


def test_blocks_shared_topology_when_shared_order_is_reversed(tmp_path: Path) -> None:
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    result = draft_shared_route_topology_from_catalog(
        settings, "unused", "Reversed", [10, 50, 52, 20], [30, 52, 50, 40]
    )
    assert result["state"] == "topology_draft_blocked"
    assert result["route_a_shared_order"] == [50, 52]
    assert result["route_b_shared_order"] == [52, 50]
