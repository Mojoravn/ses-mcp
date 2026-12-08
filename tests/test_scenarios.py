from pathlib import Path

import pytest

from ses_mcp.config import Settings
from ses_mcp.input_model import parse_model_text
from ses_mcp.installation import sha256_file
from ses_mcp.scenarios import create_scenario


@pytest.mark.usefixtures('local_ses_samples')
def test_creates_validated_form_13_scenario_without_changing_baseline(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    original_hash = sha256_file(baseline)
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    result = create_scenario(settings, str(baseline), 0.2, 900.0)
    generated_path = Path(result["scenario_model"])
    generated = parse_model_text(generated_path.read_text(encoding="windows-1252"), str(generated_path))
    assert generated["program_control"]["integration_time_step_seconds"] == 0.2
    assert generated["program_control"]["maximum_simulation_time_seconds"] == 900.0
    assert result["changed_sources"] == [{"line": 300, "form": "13"}]
    assert result["validation"]["valid"] is True
    assert result["baseline_preserved"] is True
    assert sha256_file(baseline) == original_hash
    assert generated_path.parent.parent == settings.scenario_root


@pytest.mark.usefixtures('local_ses_samples')
def test_rejects_unrepresentable_form_13_timestep(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    with pytest.raises(ValueError, match="hundredths"):
        create_scenario(settings, str(baseline), integration_time_step_seconds=0.205)


@pytest.mark.usefixtures('local_ses_samples')
def test_requires_at_least_one_scenario_change(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    with pytest.raises(ValueError, match="At least one"):
        create_scenario(settings, str(baseline))


@pytest.mark.usefixtures('local_ses_samples')
def test_changes_shaft_fan_controls_in_separate_scenario(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    result = create_scenario(
        settings,
        str(baseline),
        shaft_id=114,
        fan_on_time_seconds=100.0,
        fan_off_time_seconds=500.0,
        fan_direction=-1,
    )
    generated_path = Path(result["scenario_model"])
    generated = parse_model_text(generated_path.read_text(encoding="windows-1252"), str(generated_path))
    shaft = next(item for item in generated["network"]["ventilation_shaft_details"] if item["shaft_id"] == 114)
    assert shaft["fan"]["fan_type"] == 1
    assert shaft["fan"]["on_time_seconds"] == 100.0
    assert shaft["fan"]["off_time_seconds"] == 500.0
    assert shaft["fan"]["direction"] == -1
    assert result["changed_sources"] == [{"line": 171, "form": "5C"}]
    assert result["validation"]["valid"] is True


@pytest.mark.usefixtures('local_ses_samples')
def test_rejects_fan_on_type_2_shaft(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/normal.inp").resolve()
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    with pytest.raises(ValueError, match="type 2"):
        create_scenario(settings, str(baseline), shaft_id=110, fan_type=1, fan_direction=1)


@pytest.mark.usefixtures('local_ses_samples')
def test_changes_r02_fire_source_without_overwriting_baseline(tmp_path: Path) -> None:
    baseline = Path("SES Version 4.1/Samples/R02.inp").resolve()
    original_hash = sha256_file(baseline)
    settings = Settings(tmp_path, tmp_path / "runs", (baseline.parent,))
    result = create_scenario(
        settings,
        str(baseline),
        heat_source_index=1,
        fire_sensible_heat_btu_per_hr=30_000_000.0,
        fire_on_time_seconds=15.0,
        fire_area_sq_ft=120.0,
    )
    generated_path = Path(result["scenario_model"])
    generated = parse_model_text(generated_path.read_text(encoding="windows-1252"), str(generated_path))
    fire = generated["unsteady_heat_sources"][0]
    assert fire["sensible_heat_btu_per_hr"] == 30_000_000.0
    assert fire["on_time_seconds"] == 15.0
    assert fire["fire_area_sq_ft"] == 120.0
    assert result["changed_sources"] == [{"line": 944, "form": "4B"}]
    assert result["validation"]["valid"] is True
    assert sha256_file(baseline) == original_hash
