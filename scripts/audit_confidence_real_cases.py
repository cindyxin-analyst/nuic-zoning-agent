from __future__ import annotations

from src.confidence.audit import audit_real_confidence_case, load_real_confidence_audit_cases


def _print_profile(label, result) -> None:
    print(f"{label}:")
    for component in result.components:
        print(f"- {component.code.value}: {component.points_awarded}/{component.weight}")
    print(f"Internal audit score only: {result.raw_internal_audit_score}")
    for cap in result.applied_caps:
        print(f"Applied cap: {cap}")
    print(f"User-facing confidence: {result.user_confidence.display_label}")
    print(f"Scope: {result.user_confidence.scope_label}")
    for limitation in result.user_confidence.limitations:
        print(f"Limitation: {limitation}")


def main() -> None:
    """Print deterministic local audits for the three repository-defined cases."""
    for case in load_real_confidence_audit_cases():
        result = audit_real_confidence_case(case)
        print(f"Case: {result.case_label}")
        print(f"Address / parcel identifier: {result.parcel_identifier}")
        print(f"Validation status: {result.validation_status}")
        print(f"Report mode: {result.report_mode}")
        print("Verified assertions:")
        if not result.verified_assertions:
            print("- none")
        for assertion in result.verified_assertions:
            print(f"- {assertion['field']} | {assertion['source_document']} | {assertion['source_locator']}")
        print("Assertion coverage:")
        for field, status in result.assertion_coverage_by_field.items():
            print(f"- {field}: {status}")
        print(f"Controlling rules - height fields: {result.controlling_rule_fields.get('height', [])}")
        _print_profile("Development-envelope profile", result.envelope_result)
        _print_profile("Full-zoning-feasibility profile", result.full_feasibility_result)
        for finding in result.audit_findings:
            print(f"Audit finding: {finding}")
        print()


if __name__ == "__main__":
    main()
