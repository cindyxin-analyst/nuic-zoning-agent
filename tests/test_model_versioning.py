from src.model_stability import processing_fingerprint


def test_material_version_change_invalidates_fingerprint():
    first = processing_fingerprint(
        document_checksum="doc", evidence_bundle_hash="bundle",
        versions={"prompt": "v1", "validator": "v1"},
    )
    second = processing_fingerprint(
        document_checksum="doc", evidence_bundle_hash="bundle",
        versions={"prompt": "v2", "validator": "v1"},
    )
    assert first != second
