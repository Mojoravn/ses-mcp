
import pytest
from pathlib import Path

from ses_mcp.input_model import parse_model_text
from ses_mcp.config import Settings
from ses_mcp.network_records import (
    LineSectionSpec,
    LineSegmentSpec,
    ShaftSectionSpec,
    VentilationShaftSpec,
    NodeSpec,
    TrainRouteSpec,
    build_form_1d_counts,
    fixed_record,
    preview_twin_bore_network_records,
    preview_train_type_record_block,
    preview_network_from_diagram_interpretation,
    preview_network_from_diagram_with_reviewed_fans,
    preview_fan_type_record_block,
    preview_train_routes_from_diagram_profile,
)


def test_typed_network_records_parse_back_without_field_drift() -> None:
    section = LineSectionSpec(1, 1, 2)
    segment = LineSegmentSpec(
        segment_id=1,
        title="TEST TUNNEL",
        length_ft=1000.0,
        area_sq_ft=250.0,
        perimeters_ft=(55.0,),
        roughness_ft=(0.01,),
        subsegment_count=4,
    )
    lines = [
        "SYNTHETIC RECORD BUILDER TEST".ljust(80),
        fixed_record([12, 7, 2026]),
        fixed_record([0, 1, 1, 0, 0, 0, 0, 0]),
        build_form_1d_counts(1, 1, 0, 2),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        section.render_form_2a(),
        *segment.render_forms_3a_to_3e(),
        *NodeSpec(1, 0, 3, 68, 60, 68, 60, 68, 60).render_forms_6a_6b(),
        *NodeSpec(2, 0, 3, 68, 60, 68, 60, 68, 60).render_forms_6a_6b(),
        fixed_record([5, 0]),
        fixed_record([10, 60, 1, 0]),
    ]
    parsed = parse_model_text("\r\n".join(lines) + "\r\n", "synthetic.inp")
    assert parsed["coverage"]["complete"] is True
    assert parsed["counts"]["line_sections"] == 1
    assert parsed["network"]["line_sections"][0]["section_id"] == 1
    built = parsed["network"]["line_segments"][0]
    assert built["title"] == "TEST TUNNEL"
    assert built["length_ft"] == 1000.0
    assert built["area_sq_ft"] == 250.0
    assert built["subsegment_count"] == 4
    assert built["initial_conditions"][0]["to_subsegment"] == 4
    assert len(parsed["network"]["nodes"]) == 2
    assert parsed["network"]["nodes"][0]["thermodynamic_data"]["dry_bulb_deg_f"] == 68


def test_builds_bounded_twelve_kilometre_twin_bore_preview() -> None:
    result = preview_twin_bore_network_records(12, 1.5, preview_record_limit=10)
    assert result["station_count"] == 9
    assert result["bore_count"] == 2
    assert result["line_section_count"] == 35
    assert result["line_segment_count"] == 35
    assert result["node_count"] == 36
    assert result["record_count"] == 346
    assert result["train_route_count"] == 2
    assert result["records_returned"] == 10
    assert result["records_truncated"] is True
    assert len(result["complete_record_sha256"]) == 64
    assert result["ready_for_ses_execution"] is False


def test_record_builder_rejects_inconsistent_geometry() -> None:
    segment = LineSegmentSpec(
        segment_id=1, title="BAD", length_ft=100, area_sq_ft=10,
        perimeters_ft=(20, 30), roughness_ft=(0.01,), subsegment_count=1,
    )
    try:
        segment.render_forms_3a_to_3e()
    except ValueError as exc:
        assert "same length" in str(exc)
    else:
        raise AssertionError("Expected inconsistent perimeter/roughness failure")


def test_type_three_node_requires_complete_temperatures() -> None:
    try:
        NodeSpec(1, 0, 3, dry_bulb_deg_f=68).render_forms_6a_6b()
    except ValueError as exc:
        assert "six temperature" in str(exc)
    else:
        raise AssertionError("Expected incomplete thermodynamic node failure")


def test_typed_writers_reject_external_ids_above_ses_limit() -> None:
    try:
        LineSectionSpec(1, 1000, 2).render_form_2a()
    except ValueError as exc:
        assert "999" in str(exc)
    else:
        raise AssertionError("Expected SES external node limit failure")


def test_typed_form_8_route_parses_stops_and_signed_sequence() -> None:
    route = TrainRouteSpec(
        title="TEST EASTBOUND", scheduling_origin_ft=0,
        track_end_location_ft=6000, maximum_speed_mph=50,
        headway_seconds=90, stop_locations_ft=(1500, 3000, 4500),
        dwell_time_seconds=30, section_sequence=(1, 2, 3, 4),
        route_entry_distance_ft=0,
    )
    lines = [
        "SYNTHETIC ROUTE TEST".ljust(80),
        fixed_record([12, 7, 2026]),
        fixed_record([1, 1, 1, 0, 0, 0, 0, 0]),
        build_form_1d_counts(0, 0, 0, 0),
        fixed_record([1, 0, 0, 0, 0, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        *route.render_forms_8a_to_8f(),
        fixed_record([5, 0]),
        fixed_record([10, 60, 1, 0]),
    ]
    parsed = parse_model_text("\r\n".join(lines) + "\r\n", "route.inp")
    built = parsed["train_routes"][0]
    assert built["title"] == "TEST EASTBOUND"
    assert built["groups"][1]["headway_seconds"] == 90
    assert [item["location_ft"] for item in built["scheduled_stops"]] == [1500, 3000, 4500]
    assert built["section_sequence"] == [1, 2, 3, 4]


@pytest.mark.usefixtures('local_ses_samples')
def test_extracts_complete_r02_form_9_train_block() -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, Path("runs").resolve(), (samples,))
    result = preview_train_type_record_block(settings, str(samples / "R02.inp"), 1)
    assert result["title"] == "TS73 TYPICAL TUBE LINE"
    assert result["source_lines"] == {"from": 1377, "to": 1390}
    assert result["record_count"] == 14
    assert result["records"][0].startswith("TS73 TYPICAL TUBE LINE")
    assert result["records"][-1].strip().startswith("2.237")
    assert len(result["record_block_sha256"]) == 64
    assert result["reuse_policy"] == "byte_preserved_template_block"
    assert result["requires_engineering_review"] is True


def test_builds_typed_records_from_simple_diagram_interpretation() -> None:
    result = preview_network_from_diagram_interpretation(
        [
            {"id": 100, "kind": "portal"},
            {"id": 200, "kind": "station"},
            {"id": 300, "kind": "portal"},
        ],
        [
            {"id": 10, "from_node": 100, "to_node": 200, "length_m": 450, "title": "WEST TUNNEL"},
            {"id": 20, "from_node": 200, "to_node": 300, "length_m": 750, "area_m2": 30},
        ],
    )
    assert result["state"] == "record_preview"
    assert result["counts"] == {"line_sections": 2, "line_segments": 2, "ventilation_shafts": 0, "nodes": 3, "records": 20}
    assert result["interpretation_validation"]["valid"] is True
    assert result["ready_for_ses_execution"] is False
    assert len(result["complete_record_sha256"]) == 64


def test_default_perimeter_scales_to_large_diagram_area() -> None:
    result = preview_network_from_diagram_interpretation(
        [{"id": 1}, {"id": 2}],
        [{"id": 10, "from_node": 1, "to_node": 2, "length_m": 20, "area_m2": 200}],
    )
    assert result["state"] == "record_preview"
    perimeter = next(
        item["value"] for item in result["assumptions"]
        if item["section_id"] == 10 and item["field"] == "perimeter_m"
    )
    assert perimeter > (4 * 3.141592653589793 * 200) ** 0.5


def test_previews_branched_diagram_as_zero_pressure_change_junction() -> None:
    result = preview_network_from_diagram_interpretation(
        [{"id": value} for value in (1, 2, 3, 4)],
        [
            {"id": 1, "from_node": 1, "to_node": 2, "length_m": 10},
            {"id": 2, "from_node": 2, "to_node": 3, "length_m": 10},
            {"id": 3, "from_node": 2, "to_node": 4, "length_m": 10},
        ],
    )
    assert result["state"] == "record_preview"
    assert result["counts"]["line_sections"] == 3
    assert "zero total pressure change" in result["warnings"][1]


def test_builds_passive_form_5_shaft_from_boundary_node() -> None:
    result = preview_network_from_diagram_interpretation(
        [{"id": 1}, {"id": 2}, {"id": 3, "kind": "shaft"}],
        [
            {"id": 1, "from_node": 1, "to_node": 2, "length_m": 10},
            {"id": 2, "from_node": 2, "to_node": 3, "length_m": 10},
        ],
    )
    assert result["state"] == "record_preview"
    assert result["counts"]["ventilation_shafts"] == 1
    assert "Passive Form 5 shafts" in result["warnings"][1]


def test_passive_shaft_records_parse_back() -> None:
    lines = [
        "SYNTHETIC PASSIVE SHAFT TEST".ljust(80),
        fixed_record([12, 7, 2026]),
        fixed_record([0, 1, 1, 0, 0, 0, 0, 0]),
        build_form_1d_counts(0, 1, 1, 2),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        ShaftSectionSpec(50, 1, 2).render_form_2b(),
        *VentilationShaftSpec(50, "PASSIVE SHAFT", 100, 70, 32, 70).render_forms_5a_5b_5d(),
        *NodeSpec(1, 7, 1).render_forms_6a_6b(),
        *NodeSpec(2, 0, 3, 68, 60, 68, 60, 68, 60).render_forms_6a_6b(),
        fixed_record([5, 0]),
        fixed_record([10, 60, 1, 0]),
    ]
    parsed = parse_model_text("\r\n".join(lines) + "\r\n", "shaft.inp")
    assert parsed["coverage"]["complete"] is True
    assert parsed["counts"]["ventilation_shafts"] == 1
    shaft = parsed["network"]["ventilation_shaft_details"][0]
    assert shaft["shaft_id"] == 50
    assert shaft["segment_count"] == 1
    assert shaft["segments"][0]["values"][:3] == [100.0, 70.0, 32.0]


@pytest.mark.usefixtures('local_ses_samples')
def test_extracts_complete_r02_form_7_fan_block() -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, Path("runs").resolve(), (samples,))
    result = preview_fan_type_record_block(settings, str(samples / "R02.inp"), 3)
    assert result["fan_type"] == 3
    assert result["title"] == "FAN -- 40 M^3/S"
    assert result["source_lines"] == {"from": 1226, "to": 1228}
    assert result["record_count"] == 3
    assert len(result["record_block_sha256"]) == 64


@pytest.mark.usefixtures('local_ses_samples')
def test_requires_reviewed_template_for_diagram_fan_reference(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, tmp_path / "runs", (samples,))
    nodes = [{"id": 1}, {"id": 2, "kind": "shaft"}]
    sections = [{
        "id": 50, "kind": "shaft", "from_node": 1, "to_node": 2,
        "length_m": 30, "fan_type": 3, "fan_on_time_seconds": 0,
        "fan_off_time_seconds": 1000, "fan_direction": 1,
    }]
    blocked = preview_network_from_diagram_with_reviewed_fans(settings, nodes, sections)
    assert blocked["state"] == "generation_blocked"
    result = preview_network_from_diagram_with_reviewed_fans(
        settings, nodes, sections, fan_template_model_path=str(samples / "R02.inp")
    )
    assert result["state"] == "record_preview"
    assert [item["fan_type"] for item in result["fan_provenance"]] == [1, 2, 3]
    assert result["counts"]["ventilation_shafts"] == 1
    assert any("Fan types 1-3" in warning for warning in result["warnings"])


@pytest.mark.usefixtures('local_ses_samples')
def test_reviewed_diagram_fan_records_parse_back(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, tmp_path / "runs", (samples,))
    result = preview_network_from_diagram_with_reviewed_fans(
        settings,
        [{"id": 1}, {"id": 2, "kind": "shaft"}],
        [{
            "id": 50, "kind": "shaft", "from_node": 1, "to_node": 2,
            "length_m": 30, "area_m2": 3, "perimeter_m": 7,
            "fan_type": 3, "fan_on_time_seconds": 0,
            "fan_off_time_seconds": 1000, "fan_direction": 1,
        }],
        preview_record_limit=1000,
        fan_template_model_path=str(samples / "R02.inp"),
    )
    component = [item["text"] for item in result["record_preview"]]
    lines = [
        "SYNTHETIC REVIEWED FAN TEST".ljust(80),
        fixed_record([12, 7, 2026]),
        fixed_record([0, 1, 1, 0, 0, 0, 0, 0]),
        component[0],
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        *component[1:],
        fixed_record([5, 0]),
        fixed_record([10, 60, 1, 0]),
    ]
    parsed = parse_model_text("\r\n".join(lines) + "\r\n", "fan.inp")
    assert parsed["coverage"]["complete"] is True
    assert parsed["counts"]["fan_types"] == 3
    assert parsed["network"]["ventilation_shaft_details"][0]["fan"] == {
        "fan_type": 3, "on_time_seconds": 0.0, "off_time_seconds": 1000.0,
        "direction": 1, "source": {"line": 11, "form": "5C"},
    }
    assert parsed["fan_types"][2]["title"] == "FAN -- 40 M^3/S"


def test_maps_reviewed_gradient_to_form_3_stack_height() -> None:
    result = preview_network_from_diagram_interpretation(
        [{"id": 1}, {"id": 2}],
        [{"id": 10, "from_node": 1, "to_node": 2, "length_m": 500, "gradient_percent": 2}],
        reference_node_id=1,
        reference_elevation_m=100,
    )
    assert result["state"] == "record_preview"
    assert result["elevation_profile"]["node_elevations"][1]["elevation_m"] == 110
    # Form 3A geometry is the third component record: length, area, stack height, fire flag.
    geometry = result["record_preview"][3]["text"]
    assert float(geometry[20:30]) == 32.808399


def test_builds_forward_and_reverse_routes_from_diagram_profile() -> None:
    result = preview_train_routes_from_diagram_profile(
        [{"id": 1}, {"id": 2, "kind": "station"}, {"id": 3, "kind": "station"}, {"id": 4}],
        [
            {"id": 10, "from_node": 1, "to_node": 2, "length_m": 500, "gradient_percent": 2},
            {"id": 20, "from_node": 2, "to_node": 3, "length_m": 750, "gradient_percent": -1},
            {"id": 30, "from_node": 3, "to_node": 4, "length_m": 250, "gradient_percent": 0.5},
        ],
        [10, 20, 30], 1, [2, 3], reference_elevation_m=100,
    )
    assert result["state"] == "route_preview"
    assert result["track_section_count_per_route"] == 3
    assert result["scheduled_stop_count_per_route"] == 2
    assert result["forward_section_sequence"] == [10, 20, 30]
    assert result["reverse_section_sequence"] == [-30, -20, -10]
    assert result["elevation_profile"]["route_profile"][-1]["end_chainage_m"] == 1500


def test_diagram_route_records_parse_forward_and_reverse_profiles() -> None:
    result = preview_train_routes_from_diagram_profile(
        [{"id": 1}, {"id": 2}, {"id": 3}],
        [
            {"id": 10, "from_node": 1, "to_node": 2, "length_m": 500, "gradient_percent": 2},
            {"id": 20, "from_node": 2, "to_node": 3, "length_m": 500, "gradient_percent": -1},
        ],
        [10, 20], 1, [2], preview_record_limit=1000,
    )
    route_records = [item["text"] for item in result["record_preview"]]
    lines = [
        "SYNTHETIC DIAGRAM ROUTES".ljust(80),
        fixed_record([12, 7, 2026]),
        fixed_record([1, 1, 1, 0, 0, 0, 0, 0]),
        build_form_1d_counts(0, 0, 0, 0),
        fixed_record([2, 0, 0, 0, 0, 0, 0, 0]),
        fixed_record([68, 60, 29.92, 68, 60, 68, 60, 0]),
        fixed_record([0, 0, 0, 0, 0, 0, 0, 0]),
        *route_records,
        fixed_record([5, 0]),
        fixed_record([10, 60, 1, 0]),
    ]
    parsed = parse_model_text("\r\n".join(lines) + "\r\n", "routes.inp")
    assert parsed["coverage"]["complete"] is True
    assert len(parsed["train_routes"]) == 2
    assert [item["grade_percent"] for item in parsed["train_routes"][0]["track_sections"]] == [2.0, -1.0]
    assert [item["grade_percent"] for item in parsed["train_routes"][1]["track_sections"]] == [1.0, -2.0]
    assert parsed["train_routes"][1]["section_sequence"] == [-20, -10]


def test_builds_independent_directional_paths_for_twin_track_diagram() -> None:
    nodes = [
        {"id": 1}, {"id": 2, "kind": "station"}, {"id": 3},
        {"id": 11}, {"id": 12, "kind": "station"}, {"id": 13},
    ]
    sections = [
        {"id": 100, "from_node": 1, "to_node": 2, "length_m": 400, "gradient_percent": 1},
        {"id": 102, "from_node": 2, "to_node": 3, "length_m": 600, "gradient_percent": -1},
        {"id": 200, "from_node": 11, "to_node": 12, "length_m": 550, "gradient_percent": 1.5},
        {"id": 202, "from_node": 12, "to_node": 13, "length_m": 500, "gradient_percent": -0.5},
    ]
    result = preview_train_routes_from_diagram_profile(
        nodes, sections, [100, 102], 1, [2],
        reverse_section_ids=[200, 202], reverse_reference_node_id=11,
        reverse_station_node_ids=[12],
    )
    assert result["state"] == "route_preview"
    assert result["track_section_counts"] == [2, 2]
    assert result["forward_section_sequence"] == [100, 102]
    assert result["reverse_section_sequence"] == [200, 202]
    assert result["reverse_elevation_profile"]["route_profile"][-1]["end_chainage_m"] == 1050
