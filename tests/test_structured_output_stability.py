from src.model_stability import validate_evidence_only_numbers


def test_new_model_number_is_rejected():
    assert validate_evidence_only_numbers({"height": 55}, {45.0}) == [
        "MODEL_VALUE_NOT_IN_EVIDENCE"
    ]


def test_citation_location_numbers_are_metadata_not_claims():
    assert validate_evidence_only_numbers(
        {"pdf_page_number": 12, "value": 5}, {5.0}
    ) == []
