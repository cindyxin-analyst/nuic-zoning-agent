from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def qa(map_number: int) -> None:
    target = ROOT / "data" / "plan_maps" / "journal_square"
    controls = json.loads((target / f"map_{map_number}_control_points.json").read_text(encoding="utf-8"))
    accepted = [item for item in controls["control_points"] if item.get("reviewer_status") == "accepted"]
    report = {
        "map_number": map_number,
        "qa_status": "review_required",
        "control_point_count": len(controls["control_points"]),
        "accepted_control_point_count": len(accepted),
        "rmse_ft": None,
        "maximum_residual_ft": None,
        "overlay_review": "pending",
        "reviewer": None,
        "blocking_reasons": [
            "Accepted distributed control points are unavailable.",
            "Human overlay and legal applicability review are incomplete.",
        ],
    }
    output = ROOT / "artifacts" / "plan_map_qa"
    output.mkdir(parents=True, exist_ok=True)
    (output / f"map{map_number}_qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (output / f"map{map_number}_qa_report.md").write_text(
        f"# Map {map_number} QA\n\n**Status: review_required**\n\n"
        + "\n".join(f"- {item}" for item in report["blocking_reasons"]),
        encoding="utf-8",
    )
    with (output / f"map{map_number}_control_point_residuals.csv").open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(["control_point_id", "residual_ft", "reviewer_status"])
    if map_number == 5:
        with (output / "map5_street_segment_review.csv").open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerow([
                "segment_id", "street_name", "street_side", "width_ft",
                "geometry_review", "legend_review", "reviewer",
            ])
