
import pytest
import json
from pathlib import Path

from ses_mcp.config import Settings
from ses_mcp.generated_models import (
    generate_experimental_metro_input,
    generate_experimental_diagram_input,
    generate_experimental_input_from_conversion_plan,
)
from ses_mcp.network_diagrams import build_network_diagram_conversion_plan
from ses_mcp.input_model import inspect_model


@pytest.mark.usefixtures('local_ses_samples')
def test_generates_complete_statically_valid_experimental_input(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, tmp_path / "runs", (samples,))
    result = generate_experimental_metro_input(
        settings, str(samples / "R02.inp"), "TEST TWIN-BORE METRO",
        12, 1.5, 90, 100,
    )
    model_path = Path(result["model_path"])
    assert model_path.is_file()
    assert model_path.parent.parent == settings.generation_root
    assert result["record_count"] == 373
    assert result["static_validation"] == {"valid": True, "errors": 0, "warnings": 0}
    assert result["solver_input_verification_performed"] is False
    parsed = inspect_model(settings, str(model_path))
    assert parsed["coverage"]["complete"] is True
    assert parsed["counts"]["line_sections"] == 35
    assert parsed["counts"]["nodes"] == 36
    assert parsed["counts"]["train_routes"] == 2
    assert parsed["counts"]["train_types"] == 1
    assert parsed["train_routes"][0]["groups"][1]["headway_seconds"] == 90
    manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["model_sha256"] == result["model_sha256"]
    assert manifest["state"] == "statically_valid_experimental_draft"


@pytest.mark.usefixtures('local_ses_samples')
def test_rejects_blank_experimental_project_name(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, tmp_path / "runs", (samples,))
    try:
        generate_experimental_metro_input(
            settings, str(samples / "R02.inp"), " ", 12, 1.5, 90, 100
        )
    except ValueError as exc:
        assert "project_name" in str(exc)
    else:
        raise AssertionError("Expected blank project name failure")


@pytest.mark.usefixtures('local_ses_samples')
def test_generates_complete_statically_valid_diagram_input(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    settings = Settings(samples.parent, tmp_path / "runs", (samples,))
    result = generate_experimental_diagram_input(
        settings, str(samples / "R02.inp"), "TEST DIAGRAM MODEL",
        [{"id": 1, "kind": "portal"}, {"id": 2, "kind": "station"}, {"id": 3, "kind": "portal"}],
        [
            {"id": 10, "from_node": 1, "to_node": 2, "length_m": 500, "gradient_percent": 1},
            {"id": 20, "from_node": 2, "to_node": 3, "length_m": 500, "gradient_percent": -1},
        ],
        [10, 20], 1, [2], maximum_speed_kmh=80, headway_seconds=120,
    )
    assert result["state"] == "statically_valid_experimental_diagram_draft"
    assert result["static_validation"] == {"valid": True, "errors": 0, "warnings": 0}
    assert set(result["form_coverage"]) == {str(value) for value in range(1, 15)}
    model_path = Path(result["model_path"])
    assert model_path.is_file()
    parsed = inspect_model(settings, str(model_path))
    assert parsed["coverage"]["complete"] is True
    assert parsed["counts"]["line_sections"] == 2
    assert parsed["counts"]["train_routes"] == 2
    assert parsed["counts"]["train_types"] == 1
    assert len(parsed["initial_trains"]) == 2
    assert parsed["restart_initialization"] is None
    manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["form_coverage"]["14"].startswith("not present")


@pytest.mark.usefixtures('local_ses_samples')
def test_generates_diagram_input_directly_from_managed_conversion_plan(tmp_path: Path) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    diagrams = tmp_path / "diagrams"; diagrams.mkdir()
    diagram = diagrams / "network.pdf"; diagram.write_bytes(b"%PDF-1.4\n/Count 1\n")
    settings = Settings(samples.parent, tmp_path / "runs", (samples,), network_diagram_roots=(diagrams,))
    plan = build_network_diagram_conversion_plan(
        settings, str(diagram), "PLAN GENERATED MODEL",
        nodes=[{"id": 1, "kind": "portal"}, {"id": 2}, {"id": 3, "kind": "portal"}],
        sections=[
            {"id": 10, "from_node": 1, "to_node": 2, "length_m": 500, "gradient_percent": 0},
            {"id": 20, "from_node": 2, "to_node": 3, "length_m": 500, "gradient_percent": 0},
        ],
        routes=[{"name": "main", "section_sequence": [10, 20], "reference_node_id": 1}],
    )
    result = generate_experimental_input_from_conversion_plan(
        settings, plan["plan_id"], str(samples / "R02.inp"), maximum_simulation_time_seconds=60
    )
    assert result["state"] == "statically_valid_experimental_diagram_draft"
    assert result["conversion_plan_id"] == plan["plan_id"]
    manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["conversion_plan"]["plan_id"] == plan["plan_id"]
