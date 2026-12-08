from pathlib import Path

import pymupdf as fitz

from ses_mcp.config import Settings
from ses_mcp.diagram_extraction import (
    extract_network_diagram_pdf_evidence,
    extract_pdf_catalog,
)


def make_pdf(path: Path, text: str) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_extracts_managed_pdf_evidence_and_annotations(tmp_path: Path) -> None:
    diagrams = tmp_path / "diagrams"; diagrams.mkdir()
    pdf = diagrams / "network.pdf"
    make_pdf(pdf, "Seg 10/20:\nA=197ft2\nP=55ft\nL=625ft\n189+90\nNW\n4.0%")
    settings = Settings(tmp_path, tmp_path / "runs", (tmp_path,), network_diagram_roots=(diagrams,))
    result = extract_network_diagram_pdf_evidence(settings, str(pdf))
    assert result["extraction_status"] == "section_labels_extracted"
    assert result["observation_count"] == 2
    assert result["unique_section_count"] == 2
    assert result["annotation_summary"]["chainages"] == 1
    assert result["annotation_summary"]["grades"] == 1
    assert Path(result["catalog_path"]).is_file()


def test_classifies_image_only_pdf_without_calling_it_empty(tmp_path: Path) -> None:
    pdf = tmp_path / "image.pdf"
    document = fitz.open(); document.new_page(); document.save(pdf); document.close()
    catalog = extract_pdf_catalog(pdf)
    assert catalog["extraction_status"] == "no_vector_text_visual_or_ocr_review_required"
    assert catalog["observation_count"] == 0
