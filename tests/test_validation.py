
import pytest
from copy import deepcopy
from pathlib import Path

from ses_mcp.input_model import parse_model_text
from ses_mcp.validation import validate_model_data


pytestmark = pytest.mark.usefixtures('local_ses_samples')


def _normal_model() -> dict:
    path = Path("SES Version 4.1/Samples/normal.inp")
    return parse_model_text(path.read_text(encoding="windows-1252"), str(path))


def test_supplied_normal_model_passes_static_validation() -> None:
    result = validate_model_data(_normal_model())
    assert result["valid"] is True
    assert result["summary"]["errors"] == 0
    assert result["coverage"]["solver_validation_performed"] is False
    assert result["coverage"]["engineering_validity_assessed"] is False


def test_reports_structured_cross_reference_and_range_errors() -> None:
    model = deepcopy(_normal_model())
    model["network"]["line_sections"][0]["from_node"] = 999
    model["initial_trains"][0]["train_type"] = 999
    model["environmental_control_zones"][0]["segment_ids"][0] = 999
    model["program_control"]["integration_time_step_seconds"] = 0
    result = validate_model_data(model)
    codes = {item["code"] for item in result["diagnostics"]}
    assert result["valid"] is False
    assert {
        "UNKNOWN_NODE_REFERENCE",
        "UNKNOWN_TRAIN_TYPE",
        "UNKNOWN_ZONE_SEGMENT",
        "INVALID_TIME_STEP",
    }.issubset(codes)


def test_reports_duplicate_ids() -> None:
    model = deepcopy(_normal_model())
    model["network"]["nodes"][1]["node_id"] = model["network"]["nodes"][0]["node_id"]
    result = validate_model_data(model)
    assert any(item["code"] == "DUPLICATE_ID" for item in result["diagnostics"])


def test_reports_constraints_learned_from_real_ses_verification() -> None:
    model = deepcopy(_normal_model())
    model["network"]["line_sections"][0]["section_id"] = 1001
    model["counts"]["nodes"] = model["counts"]["sections_total"] + 2
    model["options"]["fire_simulation"] = 1
    model["counts"]["unsteady_heat_sources"] = 0
    model["unsteady_heat_sources"] = []
    model["print_control"]["temperature_tabulation_increment_deg_f"] = 60
    model["network"]["line_segments"][0]["area_sq_ft"] = 46
    model["network"]["line_segments"][0]["perimeters_ft"] = [27]
    model["network"]["line_segments"][1]["area_sq_ft"] = 806
    model["network"]["line_segments"][1]["perimeters_ft"] = [89]
    result = validate_model_data(model)
    codes = {item["code"] for item in result["diagnostics"]}
    assert {
        "SECTION_ID_OUT_OF_RANGE",
        "INVALID_NODE_SECTION_RELATION",
        "FIRE_OPTION_WITHOUT_SOURCE",
        "INVALID_TEMPERATURE_TABULATION_INCREMENT",
        "LINE_SEGMENT_AREA_OUT_OF_RANGE",
        "LINE_SEGMENT_PERIMETER_OUT_OF_RANGE",
        "LINE_SEGMENT_AREA_PERIMETER_INCONSISTENT",
    }.issubset(codes)
