from copy import deepcopy
import shutil
import pymupdf
import pytest

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService

@pytest.fixture
def candidate(tmp_path, monkeypatch):
    for setting in ("SOURCE_MANAGER_AUTO_PROCESS","SOURCE_MANAGER_AUTO_TEST","SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS"): monkeypatch.setenv(setting,"true")
    data=tmp_path/"data"; data.mkdir(); shutil.copy2(DEFAULT_REGISTRY_PATH,data/"zoning_registry.json")
    service=SourceManagerService(SourceManagerRepository(data/"zoning_registry.json"))
    pdf=pymupdf.open(); pdf.new_page().insert_text((72,72),"Candidate searchable zoning source content."); payload=pdf.tobytes(); pdf.close()
    service.create_draft_source(ManagedRegulatorySource(document_id="candidate",uploaded_by="u",uploader_session_id="u"),filename="candidate.pdf",data=payload,content_type="application/pdf",role=SourceManagerRole.VIEWER)
    service.process_source("candidate",user="u",role=SourceManagerRole.VIEWER)
    return service

def test_incomplete_metadata_validation_warning_not_failure(candidate):
    result=candidate.validate_source_candidate("candidate",user="u",role=SourceManagerRole.VIEWER)
    assert result["status"] == "Valid With Warnings" and result["warnings"]

def test_build_test_index_auto_validates_and_does_not_modify_production(candidate):
    before=deepcopy(candidate.repository.load()["source_manager"]["production_index"])
    result=candidate.build_source_test_index("candidate",user="u",role=SourceManagerRole.VIEWER)
    assert result["status"] == "Built" and result["chunks_indexed"] > 0 and result["search_smoke_test"] == "Passed"
    assert candidate.repository.load()["source_manager"]["production_index"] == before

def test_build_test_index_already_current(candidate):
    candidate.build_source_test_index("candidate",user="u",role=SourceManagerRole.VIEWER)
    assert candidate.build_source_test_index("candidate",user="u",role=SourceManagerRole.VIEWER)["status"] == "Already Current"

def test_test_pass_auto_activates_candidate(candidate):
    result=candidate.run_source_automated_tests("candidate",user="u",role=SourceManagerRole.VIEWER)
    assert result["overall"] == "Passed" and result["activation_status"] == "Active"
    assert candidate.repository.load()["documents"]["candidate"]["available_to_agent"]

def test_active_source_can_run_tests_without_reactivation(candidate):
    candidate.run_source_automated_tests("candidate",user="u",role=SourceManagerRole.VIEWER)
    version=candidate.repository.load()["source_manager"]["production_index"]["version"]
    result=candidate.run_source_automated_tests("candidate",user="u",role=SourceManagerRole.VIEWER)
    assert "already active" in " ".join(result["warnings"]).casefold()
    assert candidate.repository.load()["source_manager"]["production_index"]["version"] == version
