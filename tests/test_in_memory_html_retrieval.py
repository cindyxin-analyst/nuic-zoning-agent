from src.document_resolver import load_registry
from src.official_document_memory_loader import load_html_in_memory
from src.schemas.documents import ApplicableDocument, DocumentType

def test_html_preserves_heading_and_removes_script():
    url=load_registry()["documents"]["jersey_city_ldo"]["document_url"]
    document=ApplicableDocument(document_id="jersey_city_ldo",document_type=DocumentType.BASE_ZONING_ORDINANCE,title="LDO",applicability="test",priority=1,source_role="primary",source_url=url,source_format="html")
    result=load_html_in_memory(document,b"<html><h2 id='uses'>Permitted Uses</h2><p>Retail is permitted.</p><script>evil()</script></html>",url)
    joined=" ".join(part.text for part in result.pages_or_sections)
    assert "Retail is permitted" in joined and "evil" not in joined
    assert any(part.section_id == "uses" for part in result.pages_or_sections)
