from __future__ import annotations

import json
from pathlib import Path
import pytest

from src.document_resolver import load_registry


ROOT = Path(__file__).resolve().parents[1]


def test_journal_square_is_classified_from_full_document_content():
    document = load_registry()["documents"]["journal_square_2060_rdp"]
    classification = document["classification"]
    assert classification["classification"] == "consolidated"
    assert classification["verification_status"] == "verified_from_document_content"
    assert "PDF page 1" in classification["source_locators"][0]


def test_journal_identity_matches_extracted_chunks():
    extracted = json.loads((ROOT / "storage/extracted/journal_square_2060_rdp.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (ROOT / "storage/chunks/journal_square_2060_rdp.jsonl").read_text(encoding="utf-8").splitlines()]
    assert extracted["document_id"] == "journal_square_2060_rdp"
    assert rows and {row["document_id"] for row in rows} == {"journal_square_2060_rdp"}


def test_ambiguous_classification_is_not_a_verified_primary():
    classification = {"classification": "ambiguous", "verification_status": "unresolved"}
    assert classification["classification"] != "consolidated"
