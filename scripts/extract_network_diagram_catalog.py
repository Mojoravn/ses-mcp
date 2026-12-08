"""Extract page-provenanced SES section labels from a vector PDF diagram.

This optional local utility uses PyMuPDF when available. It does not infer topology or
silently resolve conflicting duplicate labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

SECTION_PATTERN = re.compile(
    r"Seg\s*:?\s*([0-9][0-9, /]*?)(?::)?\s*\n"
    r"A=([0-9.]+)ft2\s*\n(?:P=([0-9.]+)ft\s*\n)?L=([0-9.]+)ft",
    re.IGNORECASE,
)
CHAINAGE_PATTERN = re.compile(r"(?<![0-9])([0-9]+\+[0-9]+)[ \t]*(?:\n([A-Z]{1,3}))?")
GRADE_PATTERN = re.compile(r"(?<![0-9.])([+-]?[0-9]+(?:\.[0-9]+)?)%")
FAN_CAPACITY_PATTERN = re.compile(
    r"Capacity\s*\(kcfm\):\s*\n?([0-9.]+)X\s*\(([0-9]+)\s+Fans?\)", re.IGNORECASE,
)
FEATURES = (
    "Cross Passage", "Opening Between Tracks", "Station Entrance", "Line Vent Fan",
    "Station Vent Fan", "Fresh Air Intake", "Emergency Exit Shaft", "Vent Shaft",
    "Pumping Station", "Station Box", "Portal", "Crossover",
)


def identifiers(label: str) -> list[int]:
    return [int(value) for value in re.findall(r"\d+", label)]


def observations_from_text(text: str, page_number: int) -> list[dict]:
    observations = []
    for match in SECTION_PATTERN.finditer(text):
        label = " ".join(match.group(1).split())
        for section_id in identifiers(label):
            observations.append({
                "section_id": section_id,
                "label": label,
                "area_sq_ft": float(match.group(2)),
                "perimeter_ft": float(match.group(3)) if match.group(3) is not None else None,
                "length_ft": float(match.group(4)),
                "page": page_number,
                "source": "vector_text",
            })
    return observations


def annotations_from_text(text: str, page_number: int) -> dict:
    feature_counts = {}
    for feature in FEATURES:
        pattern = re.compile(r"\b" + r"\s+".join(map(re.escape, feature.split())) + r"\b", re.IGNORECASE)
        count = len(pattern.findall(text))
        if count:
            feature_counts[feature] = count
    station_text = sorted({
        line.strip() for line in text.splitlines()
        if line.strip().casefold().endswith(" station") and len(line.strip()) <= 100
    })
    return {
        "page": page_number,
        "chainages": [
            {"value": match.group(1), "direction_suffix": match.group(2)}
            for match in CHAINAGE_PATTERN.finditer(text)
        ],
        "grades_percent": [float(match.group(1)) for match in GRADE_PATTERN.finditer(text)],
        "fan_capacity_notes": [{
            "capacity_kcfm_each": float(match.group(1)), "fan_count": int(match.group(2)),
        } for match in FAN_CAPACITY_PATTERN.finditer(text)],
        "feature_counts": feature_counts,
        "station_text": station_text,
    }


def extraction_status(text_character_count: int, observation_count: int) -> str:
    if observation_count:
        return "section_labels_extracted"
    if not text_character_count:
        return "no_vector_text_visual_or_ocr_review_required"
    return "vector_text_present_no_supported_section_labels"


def extract(pdf_path: Path) -> dict:
    import pymupdf as fitz

    document = fitz.open(pdf_path)
    observations = []
    pages = []
    page_annotations = []
    for page_number, page in enumerate(document, start=1):
        text = page.get_text("text")
        pages.append({"page": page_number, "text": text})
        page_annotations.append(annotations_from_text(text, page_number))
        observations.extend(observations_from_text(text, page_number))
    by_id: dict[int, list[dict]] = {}
    for item in observations:
        by_id.setdefault(item["section_id"], []).append(item)
    catalog = []
    conflicts = []
    for section_id, items in sorted(by_id.items()):
        variants = sorted({
            (item["area_sq_ft"], item["perimeter_ft"], item["length_ft"])
            for item in items
        }, key=lambda value: (value[0], -1 if value[1] is None else value[1], value[2]))
        entry = {
            "section_id": section_id,
            "observations": items,
            "variant_count": len(variants),
            "consistent": len(variants) == 1,
        }
        catalog.append(entry)
        if len(variants) > 1:
            conflicts.append({
                "section_id": section_id,
                "variants": [{
                    "area_sq_ft": area, "perimeter_ft": perimeter, "length_ft": length,
                } for area, perimeter, length in variants],
                "pages": sorted({item["page"] for item in items}),
            })
    text_character_count = sum(len(item["text"]) for item in pages)
    status = extraction_status(text_character_count, len(observations))
    return {
        "source_pdf": str(pdf_path.resolve()),
        "source_sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "page_count": len(document),
        "observation_count": len(observations),
        "text_character_count": text_character_count,
        "extraction_status": status,
        "unique_section_count": len(catalog),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "sections": catalog,
        "geometry_fields": ["area_sq_ft", "perimeter_ft", "length_ft"],
        "page_annotations": page_annotations,
        "limitations": [
            "Vector-text extraction does not infer node connectivity, section direction, gradients, symbols, fans, dampers, or open/closed cross-passages.",
            "Chainage, grade, feature and fan-capacity annotations are page-level evidence and are not assigned to sections automatically.",
            "Every conflicting duplicate label requires drawing review before SES generation.",
            "Image-only or outlined text may be absent and must be checked visually.",
            *( ["No supported section labels were extracted; do not interpret this as an empty network."] if not observations else [] ),
        ],
        "pages": pages,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = extract(args.pdf.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "source_pdf", "page_count", "observation_count",
        "text_character_count", "extraction_status", "unique_section_count",
        "conflict_count", "conflicts",
    )}, indent=2))


if __name__ == "__main__":
    main()
