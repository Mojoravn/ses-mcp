import json
from pathlib import Path

import pytest

from ses_mcp.config import Settings
from ses_mcp.network_diagrams import (
    inspect_network_diagram,
    list_network_diagram_examples,
    validate_network_diagram_interpretation,
    assess_network_diagram_ancillaries,
    build_network_diagram_conversion_plan,
    list_network_diagram_conversion_plans,
    read_network_diagram_conversion_plan,
    resolve_network_diagram_elevations,
    build_diagram_model_crosscheck_manifest,
)


def settings_for(tmp_path: Path, diagram_root: Path) -> Settings:
    return Settings(tmp_path, tmp_path / "runs", (tmp_path,), network_diagram_roots=(diagram_root,))


def test_lists_diagrams_and_pairs_visio_with_pdf(tmp_path: Path) -> None:
    root = tmp_path / "diagrams"; root.mkdir()
    (root / "Network.vsd").write_bytes(b"visio")
    (root / "Network.pdf").write_bytes(b"%PDF-1.4\n/Count 3\n")
    result = list_network_diagram_examples(settings_for(tmp_path, root))
    assert result["total_found"] == 2
    assert result["format_counts"] == {"pdf": 1, "vsd": 1}
    assert result["paired_exports"] == [{"stem": "Network", "formats": ["pdf", "vsd"]}]


def test_prefers_pdf_export_for_legacy_visio(tmp_path: Path) -> None:
    root = tmp_path / "diagrams"; root.mkdir()
    source = root / "Network.vsd"; source.write_bytes(b"visio")
    exported = root / "Network.pdf"; exported.write_bytes(b"%PDF-1.4")
    result = inspect_network_diagram(settings_for(tmp_path, root), str(source))
    assert result["preferred_visual_source"] == str(exported.resolve())


def test_rejects_diagram_outside_configured_root(tmp_path: Path) -> None:
    root = tmp_path / "diagrams"; root.mkdir()
    outside = tmp_path / "outside.pdf"; outside.write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="outside"):
        inspect_network_diagram(settings_for(tmp_path, root), str(outside))


def test_validates_connected_transcription() -> None:
    result = validate_network_diagram_interpretation(
        [{"id": 100, "kind": "portal"}, {"id": 200, "kind": "junction"}, {"id": 300, "kind": "station"}],
        [{"id": 100, "from_node": 100, "to_node": 200, "length_m": 450}, {"id": 200, "from_node": 200, "to_node": 300, "length_m": 750, "gradient_percent": 0.5}],
    )
    assert result["valid"] is True
    assert result["counts"]["warnings"] == 0
    assert result["topology"]["endpoint_node_count"] == 2


def test_reports_unknown_endpoint_and_invalid_length() -> None:
    result = validate_network_diagram_interpretation(
        [{"id": "A"}], [{"id": "S1", "from_node": "A", "to_node": "B", "length_m": 0}]
    )
    assert result["valid"] is False
    assert result["counts"]["errors"] == 2


def test_assesses_ancillary_evidence_without_defaulting_active_equipment() -> None:
    result = assess_network_diagram_ancillaries([
        {
            "id": "entrance-595", "kind": "passive_shaft", "section_id": 595,
            "internal_node_id": 592, "boundary_node_id": 595,
            "length_m": 76.2, "area_m2": 55.74,
        },
        {
            "id": "fan-926", "kind": "fan", "connected_node_ids": [960, 926],
            "operating_direction": "exhaust",
        },
    ])
    assert result["valid_request"] is True
    assert result["generation_ready"] is False
    assert result["counts"] == {
        "ancillaries": 2, "ready": 0, "ready_with_review": 1, "blocked": 1, "errors": 0,
    }
    assert result["items"][0]["missing_blocking_fields"] == []
    assert result["items"][1]["missing_blocking_fields"] == [
        "fan_curve_source", "on_time_seconds", "off_time_seconds",
    ]


def test_rejects_unknown_or_duplicate_ancillary_items() -> None:
    result = assess_network_diagram_ancillaries([
        {"id": "A", "kind": "fan"}, {"id": "A", "kind": "mystery"},
    ])
    assert result["valid_request"] is False
    assert result["counts"]["errors"] == 2


def test_creates_managed_conversion_plan_with_focused_first_question(tmp_path: Path) -> None:
    root = tmp_path / "diagrams"; root.mkdir()
    diagram = root / "network.pdf"; diagram.write_bytes(b"%PDF-1.4\n/Count 2\n")
    result = build_network_diagram_conversion_plan(
        settings_for(tmp_path, root), str(diagram), "Test conversion"
    )
    assert result["status"] == "visual_interpretation_required"
    assert result["readiness"]["route_core_ready"] is False
    assert "Transcribe or review" in result["focused_questions"][0]
    assert Path(result["manifest_path"]).is_file()


def test_conversion_plan_separates_ready_route_core_from_blocked_fan(tmp_path: Path) -> None:
    root = tmp_path / "diagrams"; root.mkdir()
    diagram = root / "network.pdf"; diagram.write_bytes(b"%PDF-1.4\n/Count 1\n")
    result = build_network_diagram_conversion_plan(
        settings_for(tmp_path, root), str(diagram), "Reviewed route",
        nodes=[{"id": 1}, {"id": 2}, {"id": 3}],
        sections=[
            {"id": 10, "from_node": 1, "to_node": 2, "length_m": 100, "gradient_percent": 0},
            {"id": 20, "from_node": 2, "to_node": 3, "length_m": 100, "gradient_percent": 0},
        ],
        routes=[{"name": "main", "section_sequence": [10, 20], "reference_node_id": 1}],
        ancillaries=[{"id": "fan-a", "kind": "fan", "connected_node_ids": [2, 3]}],
    )
    assert result["status"] == "route_core_ready_active_equipment_blocked"
    assert result["readiness"]["route_core_ready"] is True
    assert result["readiness"]["active_equipment_ready"] is False
    assert any("fan_curve_source" in question for question in result["focused_questions"])
    listed = list_network_diagram_conversion_plans(settings_for(tmp_path, root))
    assert listed["total"] == 1
    read = read_network_diagram_conversion_plan(
        settings_for(tmp_path, root), result["plan_id"], include_inputs=True, entity_limit=1
    )
    assert read["inputs"]["truncated"] is True
    assert len(read["inputs"]["nodes"]) == 1


def test_resolves_gradients_and_ordered_route_profile() -> None:
    nodes = [{"id": 100}, {"id": 200}, {"id": 300}]
    sections = [
        {"id": 10, "from_node": 100, "to_node": 200, "length_m": 500, "gradient_percent": 2},
        {"id": 20, "from_node": 200, "to_node": 300, "length_m": 250, "gradient_percent": -1},
    ]
    result = resolve_network_diagram_elevations(
        nodes, sections, 100, 20, route_section_ids=[10, 20]
    )
    assert result["valid"] is True
    assert [item["elevation_m"] for item in result["node_elevations"]] == [20.0, 30.0, 27.5]
    assert [item["stack_height_m"] for item in result["sections"]] == [10.0, -2.5]
    assert result["route_profile"][-1]["end_chainage_m"] == 750


def test_route_profile_honours_reverse_reference_node() -> None:
    nodes = [{"id": 1}, {"id": 2}, {"id": 3}]
    sections = [
        {"id": 10, "from_node": 1, "to_node": 2, "length_m": 100, "gradient_percent": 2},
        {"id": 20, "from_node": 2, "to_node": 3, "length_m": 100, "gradient_percent": 1},
    ]
    result = resolve_network_diagram_elevations(
        nodes, sections, 3, route_section_ids=[20, 10]
    )
    assert [item["section_id"] for item in result["route_profile"]] == ["-20", "-10"]
    assert [item["grade_percent"] for item in result["route_profile"]] == [-1.0, -2.0]


def test_detects_inconsistent_gradient_loop() -> None:
    result = resolve_network_diagram_elevations(
        [{"id": 1}, {"id": 2}, {"id": 3}],
        [
            {"id": 1, "from_node": 1, "to_node": 2, "length_m": 100, "gradient_percent": 1},
            {"id": 2, "from_node": 2, "to_node": 3, "length_m": 100, "gradient_percent": 1},
            {"id": 3, "from_node": 3, "to_node": 1, "length_m": 100, "gradient_percent": 1},
        ],
        1,
    )
    assert result["valid"] is False
    assert result["diagnostics"][0]["severity"] == "error"


@pytest.mark.usefixtures('local_ses_samples')
def test_builds_managed_crosscheck_manifest_from_r02(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    diagram_root = tmp_path / "diagrams"; diagram_root.mkdir()
    diagram = diagram_root / "network.pdf"; diagram.write_bytes(b"%PDF-1.4\n")
    settings = Settings(
        samples.parent, tmp_path / "runs", (samples,),
        network_diagram_roots=(diagram_root,),
    )
    result = build_diagram_model_crosscheck_manifest(
        settings, str(diagram), str(samples / "R02.inp"), "R02 cross-check",
        [
            {"sheet": 1, "entity_type": "section", "id": 100},
            {"sheet": 3, "entity_type": "section", "id": 140},
        ],
    )
    assert result["status"] == "model_derived_requires_visual_crosscheck"
    assert result["counts"]["nodes"] == 132
    assert result["counts"]["line_sections"] == 113
    assert result["counts"]["ventilation_shafts"] == 27
    assert result["graph_validation"]["valid"] is True
    assert result["visual_check_summary"] == {
        "total": 2, "matches": 1, "missing_entities": 1, "field_mismatches": 0,
    }
    manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
    assert len(manifest["sections"]) == 140
    assert manifest["routes"][0]["section_sequence"]
