from __future__ import annotations

from src.confidence import (
    DEFAULT_CONFIDENCE_WEIGHTS,
    ConfidenceComponentCode,
    ConfidenceProfile,
    score_analysis_confidence,
)
from src.validation import RegulatoryAssertion, build_validated_report_payload, validate_zoning_analysis
from scripts.check_validation_layer import _valid_context


def _assertions(*, use: bool = True, parking: bool = True) -> list[RegulatoryAssertion]:
    values = [
        RegulatoryAssertion(field_name="max_stories", raw_value=5, source_document_id="official_doc", source_section_id="height", document_status="active"),
        RegulatoryAssertion(field_name="max_lot_coverage_pct", raw_value=70, source_document_id="official_doc", source_section_id="coverage", document_status="active"),
    ]
    if use:
        values.append(RegulatoryAssertion(field_name="permitted_uses", raw_value=["Residential"], source_document_id="official_doc", source_section_id="uses", document_status="active"))
    if parking:
        values.append(RegulatoryAssertion(field_name="parking_rules", raw_value="One space per dwelling unit", source_document_id="official_doc", source_section_id="parking", document_status="active"))
    return values


def _run(
    label: str,
    context,
    assertions: list[RegulatoryAssertion],
    *,
    external_assertions: list[RegulatoryAssertion] | None = None,
    profile: ConfidenceProfile = ConfidenceProfile.DEVELOPMENT_ENVELOPE,
    weights=None,
) -> None:
    context.regulatory_assertions = [item.model_copy(deep=True) for item in assertions]
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    if external_assertions is None:
        result = score_analysis_confidence(
            validation,
            payload,
            confidence_profile=profile,
            weights=weights,
        )
    else:
        result = score_analysis_confidence(
            validation,
            payload,
            regulatory_assertions=external_assertions,
            confidence_profile=profile,
            weights=weights,
        )
    print(label)
    print(f"Internal audit score only: {result.internal_score}")
    print(f"Raw score: {result.raw_score}")
    print(f"Profile: {result.profile.value}")
    print(f"User-facing confidence: {result.display_label}")
    for item in result.components:
        print(f"{item.label}: {item.points_awarded}/{item.weight}")
    for cap in result.applied_caps:
        print(f"Applied cap: {cap}")
    if any("ignored" in limitation.casefold() for limitation in result.limitations):
        print("External unverified assertion ignored")


def main() -> None:
    """Run five deterministic Phase 12 scenarios without network or LLM access."""
    _run("Scenario A: Complete evidence", _valid_context(), _assertions())
    _run("\nScenario B: Use and parking not verified", _valid_context(), _assertions(use=False, parking=False))

    unsupported = _valid_context()
    unsupported.zoning_rules["source_sections"] = []
    _run("\nScenario C: Unsupported max stories", unsupported, _assertions())

    conflicting = _valid_context()
    conflict_assertions = [
        *_assertions(use=False),
        RegulatoryAssertion(field_name="permitted_uses", raw_value=["Residential"], source_document_id="official_doc", source_section_id="uses-a", document_status="active", regulatory_scope="R-1", standard_kind="permitted"),
        RegulatoryAssertion(field_name="permitted_uses", raw_value=["Industrial"], source_document_id="official_doc", source_section_id="uses-b", document_status="active", regulatory_scope="R-1", standard_kind="permitted"),
    ]
    _run("\nScenario D: Source conflict", conflicting, conflict_assertions)

    exemption = _assertions(parking=False)
    exemption.append(RegulatoryAssertion(field_name="parking_exemption", raw_value="No off-street parking is required.", source_document_id="official_doc", source_section_id="parking-exemption", document_status="active"))
    _run("\nScenario E: Official parking exemption", _valid_context(), exemption)

    forged = RegulatoryAssertion(field_name="parking_exemption", raw_value="No parking required", source_document_id="official_doc", source_section_id="forged", document_status="active", is_official=True)
    _run(
        "\nScenario F: Forged external parking assertion",
        _valid_context(),
        _assertions(parking=False),
        external_assertions=[*_assertions(parking=False), forged],
    )

    _run("\nScenario G: Verified parking exemption", _valid_context(), exemption)

    _run("\nScenario H: Use conflict", _valid_context(), conflict_assertions)

    full_profile_weights = dict(DEFAULT_CONFIDENCE_WEIGHTS)
    full_profile_weights[ConfidenceComponentCode.USE_RULE_SUPPORTED] = 5
    full_profile_weights[ConfidenceComponentCode.PARKING_RULE_SUPPORTED] = 10
    _run(
        "\nScenario I: Full feasibility without verified use",
        _valid_context(),
        _assertions(use=False),
        profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY,
        weights=full_profile_weights,
    )


if __name__ == "__main__":
    main()
