import json
from pathlib import Path

import pytest

from ses_mcp.config import Settings
from ses_mcp.source_knowledge import (
    build_source_index, find_fortran_callees, find_fortran_callers,
    get_fortran_source_excerpt, get_source_index_status, inspect_common_block,
    inspect_fortran_routine, map_ses_input_field, search_fortran_source,
    trace_fortran_symbol,
)


def settings_for(tmp_path: Path, mapping: Path | None = None) -> Settings:
    source = tmp_path / "source"; source.mkdir(exist_ok=True)
    return Settings(tmp_path / "ses", tmp_path / "runs", (), fortran_source_roots=(source,),
                    source_index_root=tmp_path / "index", source_mapping_file=mapping,
                    source_result_limit=100)


def write_fixture(root: Path) -> None:
    (root / "main.f").write_text(
        "C Synthetic caller comment\n"
        "      PROGRAM DEMO\n"
        "      REAL TEMP, FLOW\n"
        "      COMMON /AIR/ TEMP, FLOW\n"
        "      TEMP = 10.0 +\n"
        "     1 FLOW\n"
        "      CALL HEAT(TEMP)\n"
        "      END\n", encoding="ascii")
    (root / "heat.for").write_text(
        "C Synthetic routine\n"
        "      SUBROUTINE HEAT(TEMP)\n"
        "      REAL TEMP, FLOW\n"
        "      COMMON /AIR/ FLOW, TEMP\n"
        "      INCLUDE 'LOCAL.INC'\n"
        "      TEMP = TEMP + 1.0\n"
        "      END\n", encoding="ascii")


def test_build_parse_graph_symbols_common_and_continuation(tmp_path: Path) -> None:
    settings = settings_for(tmp_path); write_fixture(settings.fortran_source_roots[0])
    built = build_source_index(settings)
    assert built["indexed_file_count"] == 2
    assert built["indexed_routine_count"] == 2
    assert get_source_index_status(settings)["current"] is True
    assert find_fortran_callees(settings, "demo")["callees"][0]["name"] == "heat"
    assert find_fortran_callers(settings, "heat")["callers"][0]["caller"] == "demo"
    routine = inspect_fortran_routine(settings, "demo")["definitions"][0]
    assert routine["assignments"][0]["symbol"] == "temp"
    assert routine["assignments"][0]["line_end"] == 6
    assert routine["includes"] == []
    common = inspect_common_block(settings, "air")
    assert common["inconsistent_layout"] is True
    trace = trace_fortran_symbol(settings, "temp")
    assert {item["kind"] for item in trace["occurrences"]} >= {"declaration", "assignment", "reference", "common"}


def test_duplicate_routines_bounded_search_stale_and_hash_guard(tmp_path: Path) -> None:
    settings = settings_for(tmp_path); source = settings.fortran_source_roots[0]
    write_fixture(source)
    (source / "duplicate.f").write_text("      SUBROUTINE HEAT(X)\n      END\n")
    build_source_index(settings)
    assert inspect_fortran_routine(settings, "heat")["ambiguous"] is True
    result = search_fortran_source(settings, "TEMP", limit=1)
    assert result["truncated"] is True
    file_id = result["results"][0]["file"]
    assert get_fortran_source_excerpt(settings, file_id, 1, 1)["sha256"]
    (source / "main.f").write_text((source / "main.f").read_text() + "C changed\n")
    assert get_source_index_status(settings)["status"] == "stale"
    with pytest.raises(RuntimeError): get_fortran_source_excerpt(settings, "root-1/main.f", 1, 1)
    with pytest.raises(ValueError): get_fortran_source_excerpt(settings, "../outside.f", 1, 1)


def test_not_configured_and_mapping_validation(tmp_path: Path) -> None:
    empty = Settings(tmp_path / "ses", tmp_path / "runs", ())
    assert get_source_index_status(empty)["status"] == "not_configured"
    assert build_source_index(empty)["status"] == "not_configured"
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({"mappings": [{"kind": "input", "form": "4B", "field": "Q", "status": "verified", "meaning": "heat"}]}))
    settings = settings_for(tmp_path, mapping); write_fixture(settings.fortran_source_roots[0]); build_source_index(settings)
    assert map_ses_input_field(settings, "4B", "Q")["mapping_status"] == "verified"
    mapping.write_text(json.dumps([{"kind": "input", "status": "certain"}]))
    with pytest.raises(ValueError): map_ses_input_field(settings, "4B", "Q")


def test_symlink_escape_is_not_indexed_where_supported(tmp_path: Path) -> None:
    settings = settings_for(tmp_path); outside = tmp_path / "outside.f"; outside.write_text("      PROGRAM X\n      END\n")
    link = settings.fortran_source_roots[0] / "escape.f"
    try: link.symlink_to(outside)
    except OSError: pytest.skip("symlinks unavailable")
    result = build_source_index(settings)
    assert result["indexed_file_count"] == 0
