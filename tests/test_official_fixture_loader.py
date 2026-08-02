from pathlib import Path

import pytest

from src.official_fixture_loader import OfficialFixtureLoader
from src.source_ingestion import detect_pdf_text_layer_quality
from src.schemas.source_ingestion import PdfTextLayerQuality


ROOT = Path(__file__).parent / "fixtures" / "official_documents"


def test_registered_hill_fixture_metadata_is_consistent_and_relative():
    metadata = OfficialFixtureLoader(ROOT).validate_fixture("jackson_hill_native")
    assert metadata["document_id"] == "jackson_hill_rdp"
    assert metadata["relative_path"].startswith("tests/fixtures/official_documents/")
    assert metadata["page_count"] == 33
    assert metadata["byte_size"] == 9_611_710
    assert len(metadata["checksum"]) == 64
    assert not Path(metadata["relative_path"]).is_absolute()


def test_avenue_pdf_is_readable_but_not_claimed_registered():
    loader = OfficialFixtureLoader(ROOT)
    fixture = loader.fixture("jackson_avenue_scanned")
    assert fixture.document_id == "jackson_avenue_rdp"
    assert loader.local_path("jackson_avenue_scanned").read_bytes().startswith(b"%PDF-")
    assert fixture.expected_checksum is None


@pytest.mark.parametrize(
    ("fixture_id", "expected_quality"),
    [
        ("jackson_hill_native", PdfTextLayerQuality.TEXT_LAYER_GOOD),
        ("jackson_avenue_scanned", PdfTextLayerQuality.IMAGE_ONLY),
    ],
)
def test_real_pdf_text_layer_classification_executes(fixture_id, expected_quality):
    loader = OfficialFixtureLoader(ROOT)
    data = loader.local_path(fixture_id).read_bytes()
    assert detect_pdf_text_layer_quality(data) == expected_quality


def test_manifest_path_traversal_is_rejected(tmp_path: Path):
    root = tmp_path / "fixtures"
    root.mkdir()
    (root / "manifest.json").write_text("""{
      "documents": [{
        "fixture_id":"bad","document_id":"bad","document_version":"pending",
        "official_source_url":"https://data.jerseycitynj.gov/","local_filename":"../bad.pdf",
        "source_type":"native_pdf"
      }]
    }""", encoding="utf-8")
    with pytest.raises(ValueError, match="escapes"):
        OfficialFixtureLoader(root).local_path("bad")
