import json
from pathlib import Path


def test_review_required_map_metadata_preserves_checksum_and_no_fake_controls():
    path = Path("data/plan_maps/journal_square/map_3_metadata.json")
    metadata = json.loads(path.read_text(encoding="utf-8"))
    controls = json.loads(path.with_name("map_3_control_points.json").read_text(encoding="utf-8"))
    assert metadata["document_checksum"] == "45e129379d9269945ac875260f47e2274169fd7222b715c410929bc2064e4372"
    assert metadata["qa_status"] == "review_required"
    assert controls["control_points"] == []
    assert controls["status"] == "unresolved"
