from src.property_qa import decompose_rdp_question
from src.schemas.property import ZoningRecord

def _zoning(**kwargs): return ZoningRecord(redevelopment_plan="Jackson Hill Redevelopment Plan",subdistrict="Zone 1 - Neighborhood Mixed Use",source_names=["test"],**kwargs)

def test_broad_question_decomposes_distinct_development_topics():
    topics=decompose_rdp_question("What can I build here?",_zoning())
    required={"principal_permitted_uses","conditional_uses","maximum_building_height","maximum_stories","minimum_front_yard","minimum_side_yard","minimum_rear_yard","maximum_building_coverage","maximum_lot_coverage","floor_area_ratio","residential_density","parking","accessory_structures","site_plan_review","variance_or_deviation"}
    assert required <= set(topics)
def test_simple_topics_do_not_conflate_concepts():
    assert decompose_rdp_question("What is the maximum building height?",_zoning()) == ["maximum_building_height"]
    assert decompose_rdp_question("What are the setbacks?",_zoning()) == ["minimum_front_yard","minimum_side_yard","minimum_rear_yard"]
    assert decompose_rdp_question("What are the lot coverage, FAR, and density limits?",_zoning()) == ["maximum_lot_coverage","floor_area_ratio","residential_density"]
    assert decompose_rdp_question("Would a variance be required?",_zoning()) == ["variance_or_deviation"]

