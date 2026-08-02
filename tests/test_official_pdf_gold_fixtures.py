from pathlib import Path

import pytest

from src.official_fixture_loader import OfficialFixtureLoader


ROOT = Path(__file__).parent / "fixtures" / "official_documents"


def test_manifest_declares_native_and_scanned_official_documents():
    loader = OfficialFixtureLoader(ROOT)
    fixtures = {item.fixture_id: item for item in loader.manifest.documents}
    assert fixtures["jackson_hill_native"].source_type == "native_pdf"
    assert fixtures["jackson_avenue_scanned"].source_type == "scanned_pdf"
    assert all(item.official_source_url.startswith("https://") for item in fixtures.values())


@pytest.mark.parametrize("fixture_id", ["jackson_hill_native", "jackson_avenue_scanned"])
def test_human_reviewed_official_fixture(fixture_id):
    loader = OfficialFixtureLoader(ROOT)
    reason = loader.availability_reason(fixture_id)
    if reason:
        pytest.skip(reason)
    fixture = loader.fixture(fixture_id)
    annotations = loader.load_annotations(fixture_id)
    if fixture.human_review_status != "reviewed":
        pytest.skip(
            f"Official fixture {fixture.document_id} is present but human gold annotation is pending."
        )
    assert annotations, "A reviewed official PDF requires reviewed gold annotations."
    assert all(item.human_reviewed for item in annotations)
    assert all(item.document_id == fixture.document_id for item in annotations)
