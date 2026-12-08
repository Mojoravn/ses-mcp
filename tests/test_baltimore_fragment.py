import importlib.util
from pathlib import Path

from ses_mcp.network_diagrams import validate_network_diagram_interpretation


SCRIPT = Path("scripts/build_baltimore_page1_fragment.py").resolve()
SPEC = importlib.util.spec_from_file_location("baltimore_fragment", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_builds_connected_page1_twin_track_fragment() -> None:
    ids = [*MODULE.TRACK_100, *MODULE.TRACK_200, *MODULE.CROSS_PASSAGES]
    catalog = {
        "source_pdf": "baltimore.pdf", "source_sha256": "abc",
        "sections": [{
            "section_id": section_id, "consistent": True,
            "observations": [{
                "page": 1, "label": str(section_id), "length_ft": 100.0,
                "area_sq_ft": 200.0, "perimeter_ft": 50.0,
            }],
        } for section_id in ids],
        "page_annotations": [{
            "chainages": [], "grades_percent": [4.0, 3.0, 2.0, 0.35],
            "feature_counts": {"Cross Passage": 5}, "station_text": [],
            "fan_capacity_notes": [],
        }],
    }
    result = MODULE.build(catalog)
    assert len(result["nodes"]) == 20
    assert len(result["sections"]) == 23
    assert [len(route["section_sequence"]) for route in result["routes"]] == [9, 9]
    assert [item["gradient_percent"] for item in result["sections"] if item["id"] in {100, 102, 104}] == [-4.0, -4.0, -4.0]
    assert len(result["solver_candidate"]["nodes"]) == 20
    assert len(result["solver_candidate"]["sections"]) == 19
    assert result["solver_candidate"]["omitted_sections"] == [800, 801, 802, 803, 807]
    assert result["solver_candidate"]["conceptual_sections"] == [799]
    validation = validate_network_diagram_interpretation(result["nodes"], result["sections"])
    assert validation["valid"] is True
    assert validation["counts"]["warnings"] == 0
