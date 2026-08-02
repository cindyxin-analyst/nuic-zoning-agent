from decimal import Decimal
from src.schemas.geometry import AccessoryEnvelopeResult,PreliminaryMassingResult


def calculate_accessory_envelope(parcel_analysis,*,area_sqft=None,side_setback_ft=None,rear_setback_ft=None,max_height_ft=None,max_stories=None,existing_principal_footprint=None,rule_verified=False):
    if not rule_verified:return AccessoryEnvelopeResult(calculation_status="Requires Review",warnings=["Accessory/ADU applicability requires a verified current rule."])
    if area_sqft is None:return AccessoryEnvelopeResult(calculation_status="Not Calculable",warnings=["Accessory structure area is missing."])
    return AccessoryEnvelopeResult(calculation_status="Partially Calculated",estimated_area_sqft=Decimal(str(area_sqft)),side_setback_ft=Decimal(str(side_setback_ft)) if side_setback_ft is not None else None,rear_setback_ft=Decimal(str(rear_setback_ft)) if rear_setback_ft is not None else None,maximum_height_ft=Decimal(str(max_height_ft)) if max_height_ft is not None else None,maximum_stories=max_stories,principal_building_separation_status="Requires Review" if existing_principal_footprint is None else "Preliminary Screening",warnings=["Accessory envelope remains separate from the principal building envelope."])


def build_preliminary_massing(envelope,*,floor_to_floor_height_ft=10,accessory=None):
    if envelope.calculation_status!="Calculated":return PreliminaryMassingResult(scenario_id=envelope.scenario_id,massing_status="Not Calculable",warnings=["MASSING_NOT_CALCULABLE"])
    volumes=[]
    for story in envelope.story_envelopes:
        volumes.append({"story_number":story.story_number,"geometry":story.result_geometry,"base_height_ft":str((story.story_number-1)*Decimal(str(floor_to_floor_height_ft))),"extrusion_height_ft":str(Decimal(str(floor_to_floor_height_ft)))})
    return PreliminaryMassingResult(scenario_id=envelope.scenario_id,massing_status="Preliminary GIS Massing",parcel_outline=envelope.parcel_geometry,ground_envelope=envelope.ground_floor_envelope_geometry,story_volumes=volumes,accessory_volumes=[] if accessory is None or accessory.geometry is None else [{"geometry":accessory.geometry}],estimated_building_height_ft=Decimal(len(volumes))*Decimal(str(floor_to_floor_height_ft)),estimated_story_count=len(volumes),estimated_footprint_sqft=envelope.estimated_ground_footprint_sqft,estimated_gross_envelope_sqft=envelope.estimated_total_gross_envelope_sqft,view_metadata={"format":"GeoJSON extruded polygon payload","3d_optional":True},legend_items=[{"label":"Parcel boundary","color":"#555555"},{"label":"Ground envelope","color":"#2878B5"},{"label":"Upper-story envelope","color":"#8AB6D6"}],geometry_assumptions=envelope.geometry_assumptions,source_citations=envelope.source_citations)
