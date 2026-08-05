from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil

import pytest

from src.calculations.affordable_housing import calculate_aho_obligation
from src.external_sources.document_loader import (
    SourceNotRegisteredError, load_registered_document,
)
from src.external_sources.registry import (
    get_registered_knowledge_source,
)
from src.knowledge_runtime import (
    CHUNKING_VERSION, DOCUMENT_ID, PARSER_VERSION,
    enforce_knowledge_startup, ingest_regulatory_document,
    resolve_knowledge_document_ids, retrieve_guide_knowledge,
    verify_knowledge_runtime,
)
from src.regulatory_precedence import resolve_regulatory_precedence
from src.schemas.regulatory_precedence import RegulatoryRule
from src.settings import Settings


@pytest.fixture(scope="module", autouse=True)
def isolated_knowledge_runtime(tmp_path_factory):
    root = tmp_path_factory.mktemp("phase23-knowledge-runtime")
    previous = {
        name: os.environ.get(name)
        for name in ("KNOWLEDGE_ARTIFACT_DIR", "KNOWLEDGE_INDEX_DIR")
    }
    os.environ["KNOWLEDGE_ARTIFACT_DIR"] = str(root / "artifacts")
    os.environ["KNOWLEDGE_INDEX_DIR"] = str(root / "index")
    settings = Settings(
        knowledge_artifact_dir=root / "artifacts",
        knowledge_index_dir=root / "index",
    )
    ingest_regulatory_document(DOCUMENT_ID, settings=settings)
    yield settings
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def test_residential_guide_registered():
    source = get_registered_knowledge_source(DOCUMENT_ID)
    assert source.publisher == "Jersey City Division of City Planning"
    assert source.storage_mode.value == "bundled_local_file"
    assert "accessory_dwelling_unit" in source.topics


def test_residential_guide_local_file_loads():
    loaded = load_registered_document(DOCUMENT_ID)
    assert loaded.internal_path.is_file()
    assert loaded.content_type == "application/pdf"
    assert "internal_path" not in loaded.public_metadata()


def test_residential_guide_authority_below_current_ordinance():
    from datetime import date
    current = RegulatoryRule(
        rule_id="code", rule_type="max_height_ft", value=35,
        source_document_id="chapter_345", authority_level="municipal",
        document_type="municipal_zoning_ordinance",
    )
    guide = RegulatoryRule(
        rule_id="guide", rule_type="max_height_ft", value=40,
        source_document_id=DOCUMENT_ID, authority_level="official_administrative_guidance",
        document_type="official_administrative_guidance",
    )
    result = resolve_regulatory_precedence([current, guide], {}, date.today())
    assert result.status == "requires_review"
    assert result.selected_rules == {}
    assert result.conflicts[0].candidate_sources == ["chapter_345", DOCUMENT_ID]


def test_residential_guide_content_hash_created():
    assert len(load_registered_document(DOCUMENT_ID).content_hash) == 64


def test_residential_guide_artifacts_created(isolated_knowledge_runtime):
    root = isolated_knowledge_runtime.knowledge_artifact_dir / DOCUMENT_ID
    assert {"manifest.json", "pages.json", "chunks.json", "structured_rules.json",
            "validation_report.json", "ingestion_log.json"} <= {p.name for p in root.iterdir()}


def test_residential_guide_index_created(isolated_knowledge_runtime):
    assert (isolated_knowledge_runtime.knowledge_index_dir / "zoning_chunks.sqlite3").is_file()
    assert verify_knowledge_runtime()["index_status"] == "ready"


def _rules():
    settings = Settings.from_environment()
    return json.loads(
        (settings.knowledge_artifact_dir / DOCUMENT_ID / "structured_rules.json").read_text("utf-8")
    )


def test_density_table_structured():
    density = _rules()["density_reference"]["by_zone"]
    assert density["R-1"]["2560"] == 3
    assert density["RC-3"]["5000"] == 9


def test_adu_rules_separated_by_zone():
    adu = _rules()["adu"]["by_zone"]
    assert adu["R-1"]["side_setback_ft"] == 2
    assert adu["R-2"]["side_setback_ft"] == 3
    assert adu["RH-1"]["max_building_coverage_pct"] == 55


def test_aho_formula_deterministic():
    first = calculate_aho_obligation(14, Decimal("0.10"))
    assert first.onsite_affordable_units == 1
    assert first.trust_fund_contribution == Decimal("72000.00")
    second = calculate_aho_obligation(23, Decimal("0.15"))
    assert second.onsite_affordable_units == 4
    assert second.trust_fund_contribution == Decimal("0.00")


def test_garage_conversion_only_r1():
    assert _rules()["garage_conversion"]["allowed_zones"] == ["R-1"]


def test_townhouse_subdivision_requires_area_and_width():
    item = _rules()["townhouse_subdivision"]
    assert item["minimum_parent_area_sqft"] == 5000
    assert item["minimum_parent_width_ft"] == 50


def test_historic_option_requires_confirmation():
    assert _rules()["historic_rehabilitation"]["agency_confirmation_required"] is True


def test_unmodified_document_skips_reingestion():
    assert ingest_regulatory_document(DOCUMENT_ID)["status"] == "skipped"


def test_changed_hash_reingests(tmp_path):
    settings = Settings(
        knowledge_artifact_dir=tmp_path / "artifacts",
        knowledge_index_dir=tmp_path / "index",
    )
    result = ingest_regulatory_document(DOCUMENT_ID, settings=settings)
    assert result["status"] == "ingested"
    manifest = tmp_path / "artifacts" / DOCUMENT_ID / "manifest.json"
    data = json.loads(manifest.read_text("utf-8"))
    data["content_hash"] = "changed"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert ingest_regulatory_document(DOCUMENT_ID, settings=settings)["status"] == "ingested"


def test_parser_version_change_reingests(tmp_path):
    settings = Settings(knowledge_artifact_dir=tmp_path / "a", knowledge_index_dir=tmp_path / "i")
    ingest_regulatory_document(DOCUMENT_ID, settings=settings)
    manifest = tmp_path / "a" / DOCUMENT_ID / "manifest.json"
    data = json.loads(manifest.read_text("utf-8"))
    data["parser_version"] = "old"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert ingest_regulatory_document(DOCUMENT_ID, settings=settings)["manifest"]["parser_version"] == PARSER_VERSION


def test_query_uses_index_not_pdf_parser(monkeypatch):
    monkeypatch.setattr("src.pdf_ingestion.extract_pdf", lambda *a, **k: pytest.fail("parser used"))
    result = retrieve_guide_knowledge(
        "What ADU standards apply?", applicable_document_ids=[DOCUMENT_ID]
    )
    assert result["chunks"]


def test_query_does_not_download_pdf(monkeypatch):
    monkeypatch.setattr("requests.get", lambda *a, **k: pytest.fail("network used"))
    assert retrieve_guide_knowledge(
        "Can I build an ADU?", applicable_document_ids=[DOCUMENT_ID]
    )["structured_rules"]["adu"]


def test_query_filters_applicable_document_ids():
    assert retrieve_guide_knowledge("Can I build an ADU?", applicable_document_ids=[])["chunks"] == []
    assert resolve_knowledge_document_ids("ADU rules", {"base_zone": "R-1"}) == [DOCUMENT_ID]
    assert resolve_knowledge_document_ids("ADU rules", {"base_zone": "C"}) == []
    assert resolve_knowledge_document_ids("ADU rules", {"redevelopment_plan": "Plan"}) == []


def test_missing_required_index_blocks_startup(tmp_path):
    settings = Settings(
        knowledge_artifact_dir=tmp_path / "a", knowledge_index_dir=tmp_path / "i",
        require_knowledge_index_on_startup=True,
    )
    with pytest.raises(Exception, match="ingest_regulatory_document"):
        enforce_knowledge_startup(settings)


def test_optional_index_failure_marks_degraded(tmp_path):
    settings = Settings(
        knowledge_artifact_dir=tmp_path / "a", knowledge_index_dir=tmp_path / "i",
        require_knowledge_index_on_startup=False,
    )
    assert verify_knowledge_runtime(settings)["status"] == "degraded"


def test_unregistered_document_rejected():
    with pytest.raises(SourceNotRegisteredError):
        load_registered_document("not_registered")
