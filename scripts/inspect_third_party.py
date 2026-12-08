"""Read-only inventory of the locally supplied Next-In/Next-Out artifacts."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import openpyxl


def workbook_summary(path: Path) -> dict:
    workbook = openpyxl.load_workbook(path, read_only=False, data_only=False, keep_vba=path.suffix.lower() == ".xlsm")
    sheets = []
    for sheet in workbook.worksheets:
        populated = []
        formulas = 0
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formulas += 1
                if len(populated) < 30:
                    populated.append({"cell": cell.coordinate, "value": str(cell.value)[:300]})
        sheets.append({
            "name": sheet.title,
            "state": sheet.sheet_state,
            "max_row": sheet.max_row,
            "max_column": sheet.max_column,
            "formula_count": formulas,
            "sample": populated,
        })
    names = []
    for item in workbook.defined_names.values():
        names.append({"name": item.name, "attr_text": item.attr_text, "hidden": item.hidden})
    with zipfile.ZipFile(path) as archive:
        members = archive.namelist()
    return {
        "path": str(path),
        "sheets": sheets,
        "defined_names": names,
        "has_vba_project": "xl/vbaProject.bin" in members,
        "has_external_links": any(name.startswith("xl/externalLinks/") for name in members),
        "has_connections": "xl/connections.xml" in members,
    }


def main() -> None:
    root = Path(sys.argv[1])
    report = {"workbooks": [workbook_summary(path) for path in sorted(root.glob("*.xls*"))]}
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
