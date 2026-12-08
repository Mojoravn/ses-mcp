import importlib.util
import sys
from pathlib import Path

from ses_mcp.network_diagrams import validate_network_diagram_interpretation


SCRIPT = Path("scripts/build_baltimore_pages1_2_fragment.py").resolve()
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("baltimore_pages1_2", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_constants_describe_shared_station_route_core() -> None:
    assert MODULE.ROUTE_100_EXTENSION == [118, 500, 502, 503, 504, 506, 507, 510, 512, 120, 122]
    assert MODULE.ROUTE_200_EXTENSION == [218, 500, 502, 503, 504, 506, 507, 510, 512, 220, 222]
