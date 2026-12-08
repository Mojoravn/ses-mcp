from pathlib import Path

import pytest

from ses_mcp.config import Settings
from ses_mcp.fixed_width import FixedWidthDocument, replace_fixed_width_field, verify_template_round_trip


def test_unchanged_document_is_byte_identical_with_mixed_endings() -> None:
    raw = b"FIRST     FIELD     \r\nSECOND    VALUE     \nLAST"
    document = FixedWidthDocument(raw)
    assert document.render() == raw
    assert document.line_count == 3
    assert document.edits == []


def test_replaces_only_target_field_and_preserves_line_ending() -> None:
    line = "1         200       trailing text\r\n"
    changed = replace_fixed_width_field(line, 1, "350")
    assert changed == "1         350       trailing text\r\n"


def test_document_records_form_aware_field_edit() -> None:
    document = FixedWidthDocument(b"1         200       \r\n", "model.inp")
    edit = document.replace_field(1, "13", 1, "350")
    assert edit.line == 1
    assert edit.form == "13"
    assert edit.before == "200       "
    assert edit.after == "350       "
    assert document.render() == b"1         350       \r\n"


def test_rejects_overflow_instead_of_truncating() -> None:
    with pytest.raises(ValueError, match="does not fit"):
        replace_fixed_width_field(" " * 20, 0, "12345678901")


@pytest.mark.usefixtures('local_ses_samples')
@pytest.mark.parametrize("name", ["R02.inp", "normal.inp", "inferno.inp"])
def test_supplied_templates_round_trip_byte_identically(name: str) -> None:
    samples = Path("SES Version 4.1/Samples").resolve()
    path = samples / name
    settings = Settings(samples.parent, Path("runs").resolve(), (samples,))
    result = verify_template_round_trip(settings, str(path))
    assert result["parser_coverage_complete"] is True
    assert result["byte_identical"] is True
    assert result["original_size"] == result["rendered_size"] == path.stat().st_size
    assert result["original_sha256"] == result["rendered_sha256"]
    assert result["input_written"] is False
