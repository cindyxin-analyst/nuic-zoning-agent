from __future__ import annotations

from src.amendment_certification import certify_registered_amendment
from src.schemas.amendment_certification import AmendmentLegalStatus


def test_authorization_resolution_is_not_adopting_ordinance():
    certification = certify_registered_amendment(
        "jackson_hill_p2023_0090",
        {
            "parent_document_id": "jackson_hill_rdp",
            "legal_instrument_type": "resolution_authorizing_preparation",
            "resolution_number": "23-836",
            "verification_sources": [{
                "source_title": "Resolution 23-836",
                "source_url": "https://example.test/resolution",
                "source_locator": "page 1",
                "verified_fact": "authorizes preparation",
            }],
        },
        search_cutoff="2026-07-21T00:00:00Z",
    )
    assert certification.legal_status is AmendmentLegalStatus.AUTHORIZED_FOR_PREPARATION
    assert certification.effective_for_current_rule is False
    assert certification.adoption_date is None
    assert "proposal excluded" in " ".join(certification.diagnostics)


def test_adopted_instrument_only_when_verified_relationship_exists():
    certification = certify_registered_amendment(
        "amendment",
        {
            "amends_document_id": "parent",
            "amendment_relationship_status": "verified",
            "legal_instrument_type": "ordinance",
            "ordinance_number": "25-086",
            "adopted_date": "2025-09-24",
            "effective_date": "2025-09-24",
            "affected_sections": ["Zone 3"],
        },
        search_cutoff="2026-07-21T00:00:00Z",
    )
    assert certification.legal_status is AmendmentLegalStatus.ADOPTED
    assert certification.effective_for_current_rule is True
