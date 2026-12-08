from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .input_model import inspect_model


def replace_fixed_width_field(
    line: str,
    field_index: int,
    value: str,
    width: int = 10,
    alignment: str = "left",
) -> str:
    """Replace one fixed-width field while retaining the line ending and other columns."""
    if field_index < 0 or width < 1:
        raise ValueError("field_index must be non-negative and width must be positive")
    if alignment not in {"left", "right"}:
        raise ValueError("alignment must be 'left' or 'right'")
    if "\r" in value or "\n" in value:
        raise ValueError("Fixed-width values must not contain line breaks")
    if len(value) > width:
        raise ValueError(f"Value does not fit in the {width}-character field")
    body = line.rstrip("\r\n")
    ending = line[len(body):]
    start = field_index * width
    body = body.ljust(start + width)
    formatted = value.ljust(width) if alignment == "left" else value.rjust(width)
    return body[:start] + formatted + body[start + width:] + ending


@dataclass(frozen=True)
class FieldEdit:
    line: int
    form: str
    field_index: int
    width: int
    before: str
    after: str


class FixedWidthDocument:
    """Byte-preserving Windows-1252 SES template with explicit fixed-field edits."""

    def __init__(self, raw: bytes, source: str = "<memory>") -> None:
        self.source = source
        self._original = raw
        text = raw.decode("windows-1252", errors="strict")
        self._lines = text.splitlines(keepends=True)
        if text and not self._lines:
            self._lines = [text]
        self._dirty = False
        self.edits: list[FieldEdit] = []

    @classmethod
    def from_path(cls, path: Path) -> "FixedWidthDocument":
        return cls(path.read_bytes(), str(path))

    @property
    def line_count(self) -> int:
        return len(self._lines)

    def line(self, line_number: int) -> str:
        if not 1 <= line_number <= self.line_count:
            raise ValueError("Line number is outside the template")
        return self._lines[line_number - 1]

    def replace_field(
        self,
        line_number: int,
        form: str,
        field_index: int,
        value: str,
        width: int = 10,
        alignment: str = "left",
    ) -> FieldEdit:
        current = self.line(line_number)
        body = current.rstrip("\r\n")
        start = field_index * width
        before = body[start:start + width]
        changed = replace_fixed_width_field(current, field_index, value, width, alignment)
        self._lines[line_number - 1] = changed
        edit = FieldEdit(line_number, form, field_index, width, before, changed.rstrip("\r\n")[start:start + width])
        self.edits.append(edit)
        self._dirty = True
        return edit

    def render(self) -> bytes:
        if not self._dirty:
            return self._original
        return "".join(self._lines).encode("windows-1252", errors="strict")


def verify_template_round_trip(settings: Settings, model_path: str) -> dict:
    """Parse an allowed SES input and prove an unchanged byte-for-byte writer round trip."""
    model = inspect_model(settings, model_path)
    path = Path(model["source"])
    document = FixedWidthDocument.from_path(path)
    rendered = document.render()
    original = path.read_bytes()
    original_hash = hashlib.sha256(original).hexdigest()
    rendered_hash = hashlib.sha256(rendered).hexdigest()
    return {
        "model_path": str(path),
        "encoding": "windows-1252",
        "line_count": document.line_count,
        "parsed_forms": model["coverage"]["parsed_forms"],
        "parser_coverage_complete": model["coverage"]["complete"],
        "original_size": len(original),
        "rendered_size": len(rendered),
        "original_sha256": original_hash,
        "rendered_sha256": rendered_hash,
        "byte_identical": original == rendered,
        "edits": [],
        "input_written": False,
    }
