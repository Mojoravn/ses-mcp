
import pytest
from pathlib import Path

from ses_mcp.input_model import parse_model_text


MODEL = """TITLE ONE
TITLE TWO
17.00 7.0 2004.0
1 2 1 1 0 0 0 0
2 3 1 4 0 0 0 1
1 1 0 1 0 0 5 0
90 80 29.5 80 70 90 80 20
150 40 20 0 0 60 0 0
1 1 2 1
2 2 3 1
3 2 50
UNPARSED FORM 3
"""


def test_parses_general_data_and_geometry() -> None:
    result = parse_model_text(MODEL, "sample.inp")
    assert [item["text"] for item in result["titles"]] == ["TITLE ONE", "TITLE TWO"]
    assert result["counts"]["line_segments"] == 2
    assert result["counts"]["ventilation_shafts"] == 1
    assert result["network"]["line_sections"][1]["section_id"] == 2
    assert result["network"]["ventilation_shafts"][0]["to_node"] == 50
    assert result["coverage"]["next_unparsed_line"] == 12
    assert result["units"] == "IP"


def test_reports_source_lines() -> None:
    result = parse_model_text(MODEL)
    assert result["network"]["line_sections"][0]["source"] == {"line": 9, "form": "2A"}


@pytest.mark.usefixtures('local_ses_samples')
def test_parses_complete_normal_sample() -> None:
    path = Path("SES Version 4.1/normal.inp")
    result = parse_model_text(path.read_text(encoding="windows-1252"), str(path))
    assert len(result["network"]["line_segments"]) == 14
    assert len(result["network"]["ventilation_shaft_details"]) == 4
    assert len(result["network"]["nodes"]) == 15
    assert result["network"]["line_segments"][0]["title"] == "WEST PORTAL TO 1100 FT - ROUTE 1"
    assert len(result["fan_types"]) == 1
    assert len(result["impulse_fan_types"]) == 2
    assert len(result["train_routes"]) == 2
    assert result["train_routes"][0]["section_sequence"] == [1, 5, 7, 9, 12, 13, 15]
    assert len(result["train_types"]) == 2
    assert result["train_types"][1]["flywheel"]["loss_values"][2] == 3.536e-6
    assert len(result["initial_trains"]) == 2
    assert len(result["environmental_control_zones"]) == 5
    assert result["environmental_control_zones"][1]["segment_ids"] == [7, 11, 9]
    assert result["print_control"]["group_count"] == 8
    assert result["program_control"]["maximum_simulation_time_seconds"] == 990.0
    assert result["coverage"]["next_unparsed_line"] is None
    assert result["coverage"]["complete"] is True


@pytest.mark.usefixtures('local_ses_samples')
def test_parses_legacy_blank_fields_and_inferno_fire() -> None:
    path = Path("SES Version 4.1/Samples/inferno.inp")
    result = parse_model_text(path.read_text(encoding="windows-1252"), str(path))
    assert result["counts"]["unsteady_heat_sources"] == 1
    assert result["counts"]["fan_types"] == 1
    assert result["unsteady_heat_sources"][0]["title"] == "FIRE SOURCE - 1 VEH. FULLY INV"
    assert result["unsteady_heat_sources"][0]["sensible_heat_btu_per_hr"] == 48_000_000.0
    assert result["train_routes"][0]["title"] == "EASTBOUND ROUTE"
    assert result["train_routes"][0]["track_sections"][0]["grade_percent"] == 3.0
    assert result["train_types"][0]["title"] == "TYPICAL SUBWAY TRAIN"
    assert result["initial_trains"][0]["location_ft"] == 4499.0
    assert result["environmental_control_zones"] == []
    assert result["print_control"]["group_count"] == 3
    assert result["program_control"]["integration_time_step_seconds"] == 0.2
    assert result["coverage"]["next_unparsed_line"] is None
    assert result["coverage"]["complete"] is True


@pytest.mark.usefixtures('local_ses_samples')
def test_parses_restart_reference_form_14() -> None:
    path = Path("SES Version 4.1/Samples/inferno.inp")
    lines = path.read_text(encoding="windows-1252").splitlines()
    lines[8] = "".join(f"{value:<10}" for value in (1, 1, 0, 1, 1, 0, 0, 1))
    lines.append("previous-run.rst")
    result = parse_model_text("\n".join(lines), "restart.inp")
    assert result["restart_initialization"]["reference"] == "previous-run.rst"
    assert result["restart_initialization"]["attached_payload_line_count"] == 0
    assert "14" in result["coverage"]["parsed_forms"]


@pytest.mark.usefixtures('local_ses_samples')
def test_title_date_is_not_mistaken_for_form_1_in_large_r02_model() -> None:
    path = Path("SES Version 4.1/Samples/R02.inp")
    result = parse_model_text(path.read_text(encoding="windows-1252"), str(path))
    assert result["coverage"]["complete"] is True
    assert result["counts"]["line_segments"] == 113
    assert result["counts"]["ventilation_shafts"] == 27
    assert result["counts"]["nodes"] == 132
    assert result["unsteady_heat_sources"][0]["title"] == "Fire"
