"""Build a conservative visually transcribed route from the image-only APM diagram."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def build(pdf_path: Path) -> dict:
    sections = [
        {"id": 500, "from_node": 1, "to_node": 2, "length_m": 105 / 3.280839895},
        {"id": 505, "from_node": 2, "to_node": 3, "length_m": 82 / 3.280839895},
        {"id": 510, "from_node": 3, "to_node": 4, "length_m": 80 / 3.280839895},
    ]
    for item in sections:
        item.update({
            "kind": "track", "gradient_percent": 0.0,
            "source_type": "visual_transcription", "source_page": 1,
            "source_note": "Handwritten APM route; length label visually read in feet",
        })
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "conservative_image_only_route_fragment_requires_review",
        "source_pdf": str(pdf_path.resolve()),
        "source_pdf_sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "nodes": [
            {"id": 1, "kind": "portal", "drawing_node_label": 500},
            {"id": 2, "kind": "route_point", "drawing_node_label": 505},
            {"id": 3, "kind": "route_point", "drawing_node_label": 510},
            {"id": 4, "kind": "route_boundary", "drawing_node_label": "continuation"},
        ],
        "sections": sections,
        "routes": [{
            "name": "APM visually transcribed 500-505-510 route",
            "section_sequence": [500, 505, 510], "reference_node_id": 1,
        }],
        "assumptions": [
            "No cross-sectional area or perimeter is legible; generated tunnel defaults are required.",
            "No grade is annotated on this route; zero grade is an explicit review assumption.",
            "The single route will be mirrored by the experimental generator for two-direction testing.",
        ],
        "excluded": [
            "Western approach and branch topology around nodes 100/200/300",
            "Fans and sections 900/901/902/920",
            "PSD and ventilation branches around 700/701/702/710",
            "Pseudo system beyond Baggage Station",
        ],
        "review_items": [
            "Confirm the 105/82/80 ft sequence and whether section IDs 500/505/510 are correct.",
            "Provide tunnel area/perimeter and grade if project-specific values are required.",
            "Do not add fan or PSD branches without operating data and confirmed connectivity.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("pdf", type=Path); parser.add_argument("output", type=Path)
    args = parser.parse_args(); result = build(args.pdf.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": result["status"], "nodes": len(result["nodes"]), "sections": len(result["sections"]),
        "route_length_ft": sum(item["length_m"] for item in result["sections"]) * 3.280839895,
    }, indent=2))


if __name__ == "__main__":
    main()
