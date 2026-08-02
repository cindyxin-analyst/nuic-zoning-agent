from src.tiered_development_standards import extract_tiered_height_standard


STANDARD_TEXT = """Table 1.1: Graduated Density Table for Zone 1
Lot Area | Minimum Height | Maximum Height
0 to 3,999 | 3 / 35' | 4 / 45'
4,000 to 8,999 | 3 / 35' | 5 / 55'
9,000 to 19,999 | 4 / 45' | 6 / 65'
20,000 and up | 4 / 45' | 8 / 85'
"""

TRANSIT_TEXT = """Table 1.2: Transit Proximity Height Table
Applicable when lots are partly or wholly within 1,000 feet of a
Hudson-Bergen Light Rail Station.
Lot Area | Minimum Height | Maximum Height
0 to 8,999 | 2 / 25' | 6 / 65'
9,000 and up | 4 / 45' | 8 / 85'
"""


def tables():
    standard = extract_tiered_height_standard(
        STANDARD_TEXT,
        zone_name="Zone 1",
        source_id="table_1_1",
        page_start=14,
        table_number="1.1",
        table_name="Graduated Density Table for Zone 1",
    )
    transit = extract_tiered_height_standard(
        TRANSIT_TEXT,
        zone_name="Zone 1",
        source_id="table_1_2",
        page_start=15,
        table_number="1.2",
        table_name="Transit Proximity Height Table",
    )
    return standard, transit
