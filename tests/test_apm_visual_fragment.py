import importlib.util
from pathlib import Path

from ses_mcp.network_diagrams import validate_network_diagram_interpretation


SCRIPT = Path("scripts/build_apm_visual_route_fragment.py").resolve()
SPEC = importlib.util.spec_from_file_location("apm_visual_fragment", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(MODULE)


def test_builds_conservative_image_only_route(tmp_path: Path) -> None:
    pdf = tmp_path / "apm.pdf"; pdf.write_bytes(b"image-only-placeholder")
    result = MODULE.build(pdf)
    assert [item["id"] for item in result["sections"]] == [500, 505, 510]
    assert round(sum(item["length_m"] for item in result["sections"]) * 3.280839895) == 267
    validation = validate_network_diagram_interpretation(result["nodes"], result["sections"])
    assert validation["valid"] is True
    assert validation["counts"]["warnings"] == 0
