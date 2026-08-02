from src.skills.validation import validate_approval_roadmap,validate_report,validate_scenarios,validate_zoning_feasibility

def test_zoning_validation_blocks_unsupported_and_scope():
    output={"applicable_document_ids":["a"],"claims":[{"value":10,"status":"verified","input_status":"unresolved","source":{"document_id":"b","title":"Doc"}}]}
    errors=validate_zoning_feasibility(output)
    assert {"UNSUPPORTED_NUMERIC_CLAIM","OUT_OF_SCOPE_SOURCE","UNRESOLVED_PROMOTED_TO_VERIFIED","SOURCE_LOCATOR_MISSING"}<=set(errors)
def test_approval_validation():
    assert "APPROVAL_SOURCE_MISSING" in validate_approval_roadmap({"approvals":[{"id":"x","status":"required"}]})
def test_scenario_validation():
    assert validate_scenarios({"scenarios":[]})==["INVALID_SCENARIO_SET"]
def test_report_cannot_add_number_or_drop_risk():
    errors=validate_report({"value":2,"critical_risks":[]},{"value":1,"critical_risks":["flood"]})
    assert {"REPORT_NEW_NUMERIC_CLAIM","REPORT_DROPPED_CRITICAL_RISK"}<=set(errors)
