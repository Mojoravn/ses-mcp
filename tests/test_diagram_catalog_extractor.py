import importlib.util
from pathlib import Path


SCRIPT = Path("scripts/extract_network_diagram_catalog.py").resolve()
SPEC = importlib.util.spec_from_file_location("diagram_catalog_extractor", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_extracts_pl3_label_without_perimeter() -> None:
    result = MODULE.observations_from_text("Seg 128/228:\nA=249.33ft2\nL=773ft\n", 2)
    assert result == [
        {"section_id": 128, "label": "128/228", "area_sq_ft": 249.33,
         "perimeter_ft": None, "length_ft": 773.0, "page": 2, "source": "vector_text"},
        {"section_id": 228, "label": "128/228", "area_sq_ft": 249.33,
         "perimeter_ft": None, "length_ft": 773.0, "page": 2, "source": "vector_text"},
    ]


def test_extracts_baltimore_label_with_perimeter_and_seg_colon() -> None:
    text = "Seg: 191/291\nA=218ft2\nP=56ft\nL=465ft\n"
    result = MODULE.observations_from_text(text, 11)
    assert [item["section_id"] for item in result] == [191, 291]
    assert result[0]["perimeter_ft"] == 56.0
    assert result[0]["length_ft"] == 465.0


def test_distinguishes_image_only_and_unsupported_vector_text() -> None:
    assert MODULE.extraction_status(0, 0) == "no_vector_text_visual_or_ocr_review_required"
    assert MODULE.extraction_status(382, 0) == "vector_text_present_no_supported_section_labels"
    assert MODULE.extraction_status(100, 2) == "section_labels_extracted"


def test_extracts_page_annotations_without_inferring_connections() -> None:
    text = (
        "Penn-North Station\nCross\nPassage\nLine Vent Fan\n"
        "189+90\nNW\n4.0%\nCapacity (kcfm):\n120X (2 Fans)\nPORTAL\n"
    )
    result = MODULE.annotations_from_text(text, 1)
    assert result["chainages"] == [{"value": "189+90", "direction_suffix": "NW"}]
    assert result["grades_percent"] == [4.0]
    assert result["fan_capacity_notes"] == [{"capacity_kcfm_each": 120.0, "fan_count": 2}]
    assert result["feature_counts"] == {"Cross Passage": 1, "Line Vent Fan": 1, "Portal": 1}
    assert result["station_text"] == ["Penn-North Station"]
