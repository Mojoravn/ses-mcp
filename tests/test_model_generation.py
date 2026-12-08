from pathlib import Path

from ses_mcp.config import Settings
from ses_mcp import model_generation
from ses_mcp.model_generation import draft_metro_model_spec


def test_cold_draft_prompts_for_core_data() -> None:
    result = draft_metro_model_spec()
    assert result["state"] == "needs_core_data"
    assert result["ready_for_ses_generation"] is False
    assert set(result["missing_required_fields"]) == {
        "route_length_km", "station_spacing_km", "headway_seconds", "maximum_speed_kmh",
    }
    assert all(item["priority"] == "required" for item in result["questions"])


def test_drafts_twelve_kilometre_twin_bore_concept_with_defaults() -> None:
    result = draft_metro_model_spec(
        "Example metro", 12.0, 1.5, 90.0, 100.0,
        sketch_description="Straight twin bore with stations at regular intervals",
    )
    assert result["state"] == "concept_draft"
    assert result["layout"]["configuration"] == "twin_bore_single_track"
    assert result["layout"]["station_count"] == 9
    assert [station["chainage_km"] for station in result["layout"]["stations"]] == [
        0.0, 1.5, 3.0, 4.5, 6.0, 7.5, 9.0, 10.5, 12.0,
    ]
    assert len(result["layout"]["interstations"]) == 8
    assert result["service"]["trains_per_hour_per_direction"] == 40.0
    assert result["service"]["maximum_speed_m_per_s"] == 27.778
    assert result["layout"]["cross_section"]["internal_diameter_m"] == 5.8
    assert result["assumptions"]
    assert all(item["requires_review"] for item in result["assumptions"])
    assert result["ready_for_ses_generation"] is False


def test_can_require_explicit_secondary_data() -> None:
    result = draft_metro_model_spec(
        route_length_km=12, station_spacing_km=1.5,
        headway_seconds=90, maximum_speed_kmh=100,
        use_reasonable_defaults=False,
    )
    assert "train_length_m" in result["unresolved_fields"]
    assert result["layout"]["cross_section"] is None


def test_rejects_impossible_station_spacing() -> None:
    try:
        draft_metro_model_spec(
            route_length_km=1, station_spacing_km=2,
            headway_seconds=90, maximum_speed_kmh=100,
        )
    except ValueError as exc:
        assert "spacing" in str(exc)
    else:
        raise AssertionError("Expected invalid station spacing")


def test_assesses_complete_two_route_template_as_structural_reference(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(model_generation, "inspect_model", lambda settings, path: {
        "source": path,
        "titles": ["Twin bore reference"],
        "coverage": {"complete": True, "unparsed_forms": []},
        "counts": {
            "train_types": 1, "line_sections": 20, "nodes": 22,
            "fan_types": 2, "ventilation_shafts": 4, "unsteady_heat_sources": 0,
        },
        "train_routes": [
            {"title": "Eastbound", "scheduling_origin_ft": 0.0,
             "scheduled_stops": [{}, {}], "track_sections": [{"end_location_ft": 10000.0}]},
            {"title": "Westbound", "scheduling_origin_ft": 10000.0,
             "scheduled_stops": [{}, {}], "track_sections": [{"end_location_ft": 20000.0}]},
        ],
    })
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    result = model_generation.assess_metro_generation_template(
        settings, str(tmp_path / "reference.inp"), 9, 2
    )
    assert result["suitability"] == "structural_reference"
    assert result["blocking_criteria"] == []
    assert "Forms 2A-3F network, geometry, nodes, and junctions" in result["record_strategy"]["regenerate"]
    assert result["ready_for_generation"] is False


def test_rejects_single_route_template_for_twin_bore_target(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(model_generation, "inspect_model", lambda settings, path: {
        "source": path, "titles": [],
        "coverage": {"complete": True},
        "counts": {"train_types": 1, "line_sections": 2, "nodes": 3,
                   "fan_types": 0, "ventilation_shafts": 0, "unsteady_heat_sources": 0},
        "train_routes": [{"title": "Route", "scheduled_stops": [{}], "track_sections": []}],
    })
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,))
    result = model_generation.assess_metro_generation_template(settings, "single.inp", 9, 2)
    assert result["suitability"] == "not_suitable"
    assert "directional_route_count" in result["blocking_criteria"]
