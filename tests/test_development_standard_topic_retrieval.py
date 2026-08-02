from src.development_standard_retrieval import (
    DEVELOPMENT_STANDARD_QUERIES,
    retrieve_development_standard_sections,
)


def test_full_document_topics_are_scanned_independently_with_neighbors():
    sections = [
        {"heading": "Permitted Uses", "text": "Townhouses and multiple dwellings."},
        {"heading": "Design", "text": "Related design controls."},
        {"heading": "Density and Height", "text": "Graduated density table."},
        {"heading": "Parking", "text": "Off-street parking requirements."},
        {"heading": "Open Space", "text": "Landscaping and recreation area."},
    ]
    result = retrieve_development_standard_sections(sections)
    assert set(result) == set(DEVELOPMENT_STANDARD_QUERIES)
    assert sections[0] in result["permitted_uses"]
    assert sections[2] in result["density_height"]
    assert sections[3] in result["parking"]
    assert sections[4] in result["open_space"]
    assert result["lot_coverage"] == []
