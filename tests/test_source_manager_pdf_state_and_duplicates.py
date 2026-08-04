from pathlib import Path
import shutil
import pymupdf

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService

UI = Path("src/ui/pages/source_manager.py").read_text(encoding="utf-8")

def test_pdf_and_url_use_distinct_widget_keys():
    for key in ("sm_pdf_upload", "sm_pdf_document_name", "sm_pdf_submit", "sm_url_input", "sm_url_document_name", "sm_url_submit"):
        assert key in UI

def test_confirm_upload_hidden_without_pdf():
    uploader=UI.index('key="sm_pdf_upload"'); guard=UI.index("if uploaded is not None", uploader); confirm=UI.index("Step 3 — Confirm Upload", guard)
    assert uploader < guard < confirm

def test_no_custom_dom_remove_or_uploader_callback():
    assert "removeChild" not in UI and "unsafe_allow_html=True" not in UI
    assert "on_change=" not in UI[UI.index("st.file_uploader"):UI.index("st.file_uploader")+300]

def test_exact_active_duplicate_is_idempotent_success(tmp_path, monkeypatch):
    for setting in ("SOURCE_MANAGER_AUTO_PROCESS", "SOURCE_MANAGER_AUTO_TEST", "SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS"): monkeypatch.setenv(setting,"true")
    data=tmp_path/"data"; data.mkdir(); shutil.copy2(DEFAULT_REGISTRY_PATH,data/"zoning_registry.json")
    service=SourceManagerService(SourceManagerRepository(data/"zoning_registry.json"))
    pdf=pymupdf.open(); pdf.new_page().insert_text((72,72),"Duplicate searchable source"); payload=pdf.tobytes(); pdf.close()
    model=lambda source_id: ManagedRegulatorySource(document_id=source_id, uploaded_by="u", uploader_session_id="u")
    first=service.create_draft_source(model("one"),filename="one.pdf",data=payload,content_type="application/pdf",role=SourceManagerRole.VIEWER)
    service.run_automatic_pipeline(first["document_id"],user="u",role=SourceManagerRole.VIEWER)
    duplicate=service.create_draft_source(model("two"),filename="different.pdf",data=payload,content_type="application/pdf",role=SourceManagerRole.VIEWER)
    assert duplicate["operation_status"] == "Succeeded — Already Current" and duplicate["already_exists"]
    assert duplicate["document_id"] == "one" and duplicate["available_to_agent"]

def test_same_title_different_hash_not_treated_as_duplicate(tmp_path):
    data=tmp_path/"data"; data.mkdir(); shutil.copy2(DEFAULT_REGISTRY_PATH,data/"zoning_registry.json")
    service=SourceManagerService(SourceManagerRepository(data/"zoning_registry.json"))
    for source_id, payload in (("v1",b"first version"),("v2",b"second version")):
        service.create_draft_source(ManagedRegulatorySource(document_id=source_id,document_title="Same",uploaded_by="u",uploader_session_id="u"),filename=f"{source_id}.txt",data=payload,content_type="text/plain",role=SourceManagerRole.VIEWER)
    assert {"v1","v2"} <= set(service.repository.load()["documents"])
