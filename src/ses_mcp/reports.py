from __future__ import annotations

import csv
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings
from .results import compare_partition_extrema, rank_time_history_extrema

_REPORT_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_screening_report(
    settings: Settings,
    run_id: str,
    quantity: str,
    candidate_run_id: str | None = None,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 25,
) -> dict:
    """Persist a bounded network ranking or baseline/candidate comparison as JSON and CSV."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if candidate_run_id:
        report_type = "partition_extrema_comparison"
        analysis = compare_partition_extrema(
            settings, run_id, candidate_run_id, quantity, direction,
            time_from, time_to, section_id, limit,
        )
    else:
        report_type = "network_extrema_ranking"
        analysis = rank_time_history_extrema(
            settings, run_id, quantity, direction,
            time_from, time_to, section_id, limit,
        )

    report_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    report_root = (settings.run_root / "reports").resolve()
    if settings.run_root.resolve() not in report_root.parents:
        raise ValueError("Invalid report root")
    report_dir = report_root / report_id
    report_dir.mkdir(parents=True, exist_ok=False)
    created_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "report_id": report_id,
        "report_type": report_type,
        "created_at": created_at,
        "analysis": analysis,
        "disclaimer": (
            "SES results are engineering estimates. This screening report does not "
            "establish physical validity or standards compliance."
        ),
    }
    json_path = report_dir / "screening-report.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    csv_path = report_dir / "screening-report.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        if report_type == "network_extrema_ranking":
            fields = [
                "rank", "section_id", "partition", "quantity", "unit", "direction",
                "value", "time_seconds", "sample_count", "artifact", "line",
            ]
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for item in analysis["rankings"]:
                writer.writerow({
                    "rank": item["rank"], "section_id": item["section_id"],
                    "partition": item["partition"], "quantity": quantity,
                    "unit": item["unit"], "direction": direction,
                    "value": item["value"], "time_seconds": item["time_seconds"],
                    "sample_count": item["sample_count"],
                    "artifact": item["provenance"]["artifact"],
                    "line": item["provenance"]["line"],
                })
        else:
            fields = [
                "rank", "section_id", "partition", "quantity", "unit", "direction",
                "baseline_value", "baseline_time_seconds", "candidate_value",
                "candidate_time_seconds", "absolute_change", "baseline_artifact",
                "baseline_line", "candidate_artifact", "candidate_line",
            ]
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for item in analysis["rankings"]:
                writer.writerow({
                    "rank": item["rank"], "section_id": item["section_id"],
                    "partition": item["partition"], "quantity": quantity,
                    "unit": item["unit"], "direction": direction,
                    "baseline_value": item["baseline"]["value"],
                    "baseline_time_seconds": item["baseline"]["time_seconds"],
                    "candidate_value": item["candidate"]["value"],
                    "candidate_time_seconds": item["candidate"]["time_seconds"],
                    "absolute_change": item["absolute_change"],
                    "baseline_artifact": item["baseline"]["provenance"]["artifact"],
                    "baseline_line": item["baseline"]["provenance"]["line"],
                    "candidate_artifact": item["candidate"]["provenance"]["artifact"],
                    "candidate_line": item["candidate"]["provenance"]["line"],
                })

    return {
        "report_id": report_id,
        "report_type": report_type,
        "created_at": created_at,
        "report_directory": str(report_dir),
        "files": [
            {"name": json_path.name, "path": str(json_path), "size": json_path.stat().st_size, "sha256": _sha256(json_path)},
            {"name": csv_path.name, "path": str(csv_path), "size": csv_path.stat().st_size, "sha256": _sha256(csv_path)},
        ],
        "returned_rows": len(analysis["rankings"]),
        "engineering_validity_assessed": False,
    }


def list_screening_reports(settings: Settings, limit: int = 50) -> dict:
    """List the newest managed screening reports without reading arbitrary paths."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = (settings.run_root / "reports").resolve()
    if settings.run_root.resolve() not in root.parents:
        raise ValueError("Invalid report root")
    reports = []
    if root.is_dir():
        for directory in root.iterdir():
            if not directory.is_dir() or not _REPORT_ID.fullmatch(directory.name):
                continue
            path = directory / "screening-report.json"
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                reports.append({
                    "report_id": directory.name, "state": "unreadable",
                    "report_type": None, "created_at": None,
                })
                continue
            analysis = payload.get("analysis", {})
            reports.append({
                "report_id": directory.name,
                "state": "available",
                "report_type": payload.get("report_type"),
                "created_at": payload.get("created_at"),
                "run_id": analysis.get("run_id") or analysis.get("baseline_run_id"),
                "candidate_run_id": analysis.get("candidate_run_id"),
                "quantity": analysis.get("quantity"),
                "returned_rows": len(analysis.get("rankings", [])),
            })
    reports.sort(key=lambda item: item["report_id"], reverse=True)
    total = len(reports)
    return {
        "total": total,
        "returned": min(total, limit),
        "truncated": total > limit,
        "reports": reports[:limit],
    }


def read_screening_report(settings: Settings, report_id: str, row_limit: int = 100) -> dict:
    """Read one managed JSON report with a bounded ranking array."""
    if not _REPORT_ID.fullmatch(report_id):
        raise ValueError("Invalid report ID")
    if not 1 <= row_limit <= 100:
        raise ValueError("row_limit must be between 1 and 100")
    root = (settings.run_root / "reports").resolve()
    report_dir = (root / report_id).resolve()
    if root not in report_dir.parents or not report_dir.is_dir():
        raise FileNotFoundError("Screening report not found")
    path = report_dir / "screening-report.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Screening report is unreadable: {exc}") from exc
    rankings = payload.get("analysis", {}).get("rankings", [])
    payload["analysis"]["rankings"] = rankings[:row_limit]
    payload["row_count"] = len(rankings)
    payload["returned_rows"] = min(len(rankings), row_limit)
    payload["truncated"] = len(rankings) > row_limit
    payload["files"] = [
        {"name": item.name, "path": str(item), "size": item.stat().st_size, "sha256": _sha256(item)}
        for item in sorted(report_dir.iterdir()) if item.is_file()
    ]
    return payload
