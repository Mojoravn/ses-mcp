from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf as fitz

from .config import Settings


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
MANAGED_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")


def observations_from_text(text: str, page_number: int) -> list[dict[str, Any]]:
    observations = []
    for match in SECTION_PATTERN.finditer(text):
        label = " ".join(match.group(1).split())
        for value in re.findall(r"\d+", label):
            observations.append({
                "section_id": int(value), "label": label,
                "area_sq_ft": float(match.group(2)),
                "perimeter_ft": float(match.group(3)) if match.group(3) is not None else None,
                "length_ft": float(match.group(4)), "page": page_number,
                "source": "vector_text",
            })
    return observations


def annotations_from_text(text: str, page_number: int) -> dict[str, Any]:
    feature_counts = {}
    for feature in FEATURES:
        pattern = re.compile(r"\b" + r"\s+".join(map(re.escape, feature.split())) + r"\b", re.IGNORECASE)
        count = len(pattern.findall(text))
        if count:
            feature_counts[feature] = count
    return {
        "page": page_number,
        "chainages": [{"value": item.group(1), "direction_suffix": item.group(2)} for item in CHAINAGE_PATTERN.finditer(text)],
        "grades_percent": [float(item.group(1)) for item in GRADE_PATTERN.finditer(text)],
        "fan_capacity_notes": [{"capacity_kcfm_each": float(item.group(1)), "fan_count": int(item.group(2))} for item in FAN_CAPACITY_PATTERN.finditer(text)],
        "feature_counts": feature_counts,
        "station_text": sorted({line.strip() for line in text.splitlines() if line.strip().casefold().endswith(" station") and len(line.strip()) <= 100}),
    }


def extraction_status(text_character_count: int, observation_count: int) -> str:
    if observation_count:
        return "section_labels_extracted"
    return (
        "no_vector_text_visual_or_ocr_review_required" if not text_character_count
        else "vector_text_present_no_supported_section_labels"
    )


def extract_pdf_catalog(path: Path) -> dict[str, Any]:
    document = fitz.open(path)
    observations = []
    pages = []
    annotations = []
    for page_number, page in enumerate(document, start=1):
        text = page.get_text("text")
        pages.append({"page": page_number, "text": text})
        annotations.append(annotations_from_text(text, page_number))
        observations.extend(observations_from_text(text, page_number))
    by_id: dict[int, list[dict[str, Any]]] = {}
    for item in observations:
        by_id.setdefault(item["section_id"], []).append(item)
    sections = []
    conflicts = []
    for section_id, items in sorted(by_id.items()):
        variants = sorted({
            (item["area_sq_ft"], item["perimeter_ft"], item["length_ft"]) for item in items
        }, key=lambda value: (value[0], -1 if value[1] is None else value[1], value[2]))
        sections.append({"section_id": section_id, "observations": items, "variant_count": len(variants), "consistent": len(variants) == 1})
        if len(variants) > 1:
            conflicts.append({
                "section_id": section_id,
                "variants": [{"area_sq_ft": area, "perimeter_ft": perimeter, "length_ft": length} for area, perimeter, length in variants],
                "pages": sorted({item["page"] for item in items}),
            })
    text_count = sum(len(item["text"]) for item in pages)
    return {
        "source_pdf": str(path.resolve()), "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "page_count": len(document), "observation_count": len(observations),
        "text_character_count": text_count,
        "extraction_status": extraction_status(text_count, len(observations)),
        "unique_section_count": len(sections), "conflict_count": len(conflicts),
        "conflicts": conflicts, "sections": sections,
        "geometry_fields": ["area_sq_ft", "perimeter_ft", "length_ft"],
        "page_annotations": annotations,
        "limitations": [
            "Vector extraction does not infer connectivity, direction, fan/damper state or engineering validity.",
            "Page annotations are not assigned to sections automatically.",
            "Every conflicting duplicate requires drawing review.",
        ],
        "pages": pages,
    }


def extract_network_diagram_pdf_evidence(settings: Settings, diagram_path: str) -> dict[str, Any]:
    path = Path(diagram_path).expanduser().resolve(strict=False)
    roots = tuple(root.resolve() for root in settings.network_diagram_roots)
    if not any(path == root or root in path.parents for root in roots):
        raise ValueError("diagram path is outside configured network diagram roots")
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise ValueError("diagram_path must identify a permitted PDF")
    catalog = extract_pdf_catalog(path)
    catalog_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    root = settings.generation_root / "diagram-catalogs" / catalog_id
    root.mkdir(parents=True, exist_ok=False)
    catalog_path = root / "section-catalog.json"
    catalog_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    annotation_summary = {
        "chainages": sum(len(item["chainages"]) for item in catalog["page_annotations"]),
        "grades": sum(len(item["grades_percent"]) for item in catalog["page_annotations"]),
        "fan_capacity_notes": sum(len(item["fan_capacity_notes"]) for item in catalog["page_annotations"]),
        "feature_occurrences": sum(sum(item["feature_counts"].values()) for item in catalog["page_annotations"]),
        "station_text_items": sum(len(item["station_text"]) for item in catalog["page_annotations"]),
    }
    return {
        "catalog_id": catalog_id, "catalog_path": str(catalog_path),
        "source_pdf": catalog["source_pdf"], "source_sha256": catalog["source_sha256"],
        "extraction_status": catalog["extraction_status"], "page_count": catalog["page_count"],
        "observation_count": catalog["observation_count"], "unique_section_count": catalog["unique_section_count"],
        "conflict_count": catalog["conflict_count"], "conflicts": catalog["conflicts"][:100],
        "conflicts_truncated": len(catalog["conflicts"]) > 100,
        "annotation_summary": annotation_summary,
        "next_action": (
            "review conflicts and draft topology" if catalog["observation_count"] else
            "perform visual/OCR transcription; do not treat zero observations as an empty network"
        ),
        "engineering_validity_assessed": False,
    }


def load_network_diagram_catalog(settings: Settings, catalog_id: str) -> dict[str, Any]:
    if not MANAGED_ID_PATTERN.fullmatch(catalog_id):
        raise ValueError("invalid diagram catalog ID")
    root = (settings.generation_root / "diagram-catalogs").resolve()
    path = (root / catalog_id / "section-catalog.json").resolve()
    if root not in path.parents or not path.is_file():
        raise FileNotFoundError(f"unknown diagram catalog {catalog_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_network_diagram_catalogs(settings: Settings, limit: int = 50) -> dict[str, Any]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = settings.generation_root / "diagram-catalogs"
    items = []
    if root.is_dir():
        for path in sorted(root.glob("*/section-catalog.json"), reverse=True):
            try:
                catalog = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            items.append({
                "catalog_id": path.parent.name, "source_pdf": catalog.get("source_pdf"),
                "source_sha256": catalog.get("source_sha256"),
                "extraction_status": catalog.get("extraction_status"),
                "page_count": catalog.get("page_count"),
                "observation_count": catalog.get("observation_count"),
                "unique_section_count": catalog.get("unique_section_count"),
                "conflict_count": catalog.get("conflict_count"),
            })
    return {"catalogs": items[:limit], "total": len(items), "returned": min(limit, len(items)), "truncated": len(items) > limit}


def read_network_diagram_catalog(
    settings: Settings, catalog_id: str, section_limit: int = 100, annotation_page_limit: int = 20
) -> dict[str, Any]:
    if not 1 <= section_limit <= 500 or not 1 <= annotation_page_limit <= 100:
        raise ValueError("section_limit must be 1-500 and annotation_page_limit must be 1-100")
    catalog = load_network_diagram_catalog(settings, catalog_id)
    return {
        "catalog_id": catalog_id, "source_pdf": catalog["source_pdf"],
        "source_sha256": catalog["source_sha256"], "extraction_status": catalog["extraction_status"],
        "page_count": catalog["page_count"], "observation_count": catalog["observation_count"],
        "unique_section_count": catalog["unique_section_count"], "conflicts": catalog["conflicts"],
        "sections": catalog["sections"][:section_limit],
        "page_annotations": catalog["page_annotations"][:annotation_page_limit],
        "sections_truncated": len(catalog["sections"]) > section_limit,
        "annotations_truncated": len(catalog["page_annotations"]) > annotation_page_limit,
        "limitations": catalog["limitations"],
    }
