from __future__ import annotations
from decimal import Decimal
from shapely.geometry import mapping, shape
from src.geometry.controls import apply_coverage_controls,apply_open_space_and_courtyard
from src.geometry.setbacks import apply_building_depth_rule,apply_edge_setbacks
from src.schemas.geometry import AppliedGeometryRule,BuildableEnvelopeResult,GeometryAssumption,StoryEnvelope
from src.settings import get_settings

D=Decimal
def q(value): return D(str(value)).quantize(D(".01"))
def get(obj,key,default=None): return obj.get(key,default) if isinstance(obj,dict) else getattr(obj,key,default)


def rule(identifier,kind,value,unit="ft",story_start=None,story_end=None,effect="Applied to preliminary geometry"):
    return AppliedGeometryRule(rule_id=identifier,rule_type=kind,value=D(str(value)),unit=unit,applies_to_story_start=story_start,applies_to_story_end=story_end,application_method="edge-aware projected half-plane clipping",source_document_id="verified_zoning_rules",authority_level="current_controlling_regulation",verification_status="Verified",calculation_effect=effect)


def apply_story_stepbacks(lower_story_geometry,story_number,applicable_stepback_rules,parcel_analysis,base_setbacks=None):
    applicable=[item for item in applicable_stepback_rules if item.get("verified") is True and story_number>int(item.get("begins_above_story",0))]
    conflicts={}
    for item in applicable:
        key=item.get("edge_type","front"); conflicts.setdefault(key,set()).add(str(item.get("distance_ft")))
    if any(len(values)>1 for values in conflicts.values()): return None,"Requires Review",[],"STEPBACK_RULE_CONFLICT"
    current=lower_story_geometry; applied=[]
    for item in applicable:
        edge=item.get("edge_type","front"); key={"front":"front","rear":"rear","left":"left","right":"right","side":"left"}.get(edge)
        # Stepbacks are additional to the applicable ground-level edge setback.
        cumulative=Decimal(str((base_setbacks or {}).get(key,0)))+Decimal(str(item["distance_ft"]))
        current,status,_=apply_edge_setbacks(current,parcel_analysis,{key:cumulative})
        if status!="Calculated": return None,"Requires Review",applied,status
        applied.append(rule(item.get("rule_id",f"stepback_{story_number}_{edge}"),"Upper-story Stepback",item["distance_ft"],story_start=story_number,effect=f"{edge} stepback begins at story {story_number}"))
    return current,"Calculated",applied,None


def calculate_story_level_gfa(stories):
    return sum((item.net_envelope_area_sqft or D(0)) for item in stories)


def calculate_buildable_envelope(property_context,verified_zoning_rules,parcel_geometry_analysis,scenario,geometry_assumptions=None,environmental_constraints=None):
    identifier=str(get(scenario,"scenario_id","scenario")); parcel=get(property_context,"parcel_geometry") or get(property_context,"geometry")
    if not parcel:return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Not Calculable",missing_geometry_inputs=["PARCEL_GEOMETRY_MISSING"])
    if parcel_geometry_analysis.front_edge is None:
        return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=["FRONTAGE_NOT_DETERMINABLE"])
    setbacks={
        "front":get(verified_zoning_rules,"min_front_setback_ft"),
        "rear":get(verified_zoning_rules,"min_rear_setback_ft"),
        "left":get(verified_zoning_rules,"min_side_left_setback_ft",get(verified_zoning_rules,"min_side_setback_ft")),
        "right":get(verified_zoning_rules,"min_side_right_setback_ft",get(verified_zoning_rules,"min_side_setback_ft")),
    }
    if any(value is None for value in setbacks.values()):
        return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=["SETBACK_RULE_MISSING"])
    ground,status,_=apply_edge_setbacks(parcel,parcel_geometry_analysis,setbacks)
    if status!="Calculated":return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=[status])
    depth=get(verified_zoning_rules,"max_building_depth_ft")
    if depth is not None:
        ground,status=apply_building_depth_rule(ground,parcel_geometry_analysis.front_edge,depth)
        if status!="Calculated":return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=[status])
    ground,coverage=apply_coverage_controls(parcel,ground,max_building_coverage_pct=get(verified_zoning_rules,"max_building_coverage_pct"),max_lot_coverage_pct=get(verified_zoning_rules,"max_lot_coverage_pct"))
    assumptions=geometry_assumptions or {}
    ground,status,courtyard_excluded=apply_open_space_and_courtyard(parcel,ground,minimum_open_space_sqft=get(verified_zoning_rules,"min_open_space_sqft"),courtyard_area_sqft=get(assumptions,"courtyard_area_sqft"),courtyard_width_ft=get(assumptions,"courtyard_width_ft"))
    if status!="Calculated":return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=[status])
    # Environmental findings remain overlays unless a current verified exclusion is explicit.
    applied_environmental=0
    for finding in get(environmental_constraints,"findings",[]) or []:
        if get(finding,"geometry_exclusion_verified") is True and get(finding,"exclusion_geometry"):
            item=shape(ground).difference(shape(get(finding,"exclusion_geometry"))); applied_environmental+=shape(ground).area-item.area; ground=mapping(item)
    verified_max=get(verified_zoning_rules,"max_stories")
    story_count=get(scenario,"story_count",get(scenario,"stories",verified_max))
    if story_count is None:return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=["verified or explicit scenario story count"])
    approval_dependent=bool(get(scenario,"approval_dependent",False))
    if verified_max is not None and int(story_count)>int(verified_max) and not approval_dependent:
        return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Requires Review",parcel_geometry=parcel,missing_geometry_inputs=["story count exceeds verified maximum without approval-dependent flag"])
    if int(story_count)>get_settings().max_story_envelopes:return BuildableEnvelopeResult(scenario_id=identifier,calculation_status="Not Calculable",missing_geometry_inputs=["MAX_STORY_ENVELOPES"])
    stepbacks=get(verified_zoning_rules,"stepback_rules",[]) or []; stories=[]; current=ground
    for number in range(1,int(story_count)+1):
        base=current
        if number>1:
            current,story_status,applied,conflict=apply_story_stepbacks(current,number,stepbacks,parcel_geometry_analysis,setbacks)
            if conflict:
                stories.append(StoryEnvelope(story_number=number,story_label=f"Story {number}",base_geometry=base,calculation_status="Requires Review",warnings=[conflict])); break
        else: story_status="Calculated"; applied=[]
        area=q(shape(current).area) if current else None
        stories.append(StoryEnvelope(story_number=number,story_label=f"Story {number}",base_geometry=base,result_geometry=current,applied_front_setback_ft=D(str(setbacks["front"])),applied_rear_setback_ft=D(str(setbacks["rear"])),applied_side_setbacks_ft=[D(str(setbacks["left"])),D(str(setbacks["right"]))],applied_stepbacks=applied,gross_envelope_area_sqft=area,excluded_area_sqft=D(0),net_envelope_area_sqft=area,calculation_status=story_status))
    complete=len(stories)==int(story_count) and all(item.calculation_status=="Calculated" for item in stories)
    applied_rules=[rule("front_setback","Front Setback",setbacks["front"]),rule("rear_setback","Rear Setback",setbacks["rear"]),rule("left_side_setback","Left Side Setback",setbacks["left"]),rule("right_side_setback","Right Side Setback",setbacks["right"])]
    if depth is not None:applied_rules.append(rule("building_depth","Building Depth",depth,effect="Limited depth measured inward from verified frontage"))
    if get(verified_zoning_rules,"max_building_coverage_pct") is not None:applied_rules.append(rule("building_coverage","Maximum Building Coverage",get(verified_zoning_rules,"max_building_coverage_pct"),unit="percent"))
    if courtyard_excluded:applied_rules.append(AppliedGeometryRule(rule_id="courtyard",rule_type="Courtyard",value=courtyard_excluded,unit="sqft",application_method="central user-assumed courtyard deduction",authority_level="user_assumption",verification_status="User-Provided",calculation_effect="Reduced each applicable floor envelope"))
    geometry_assumption_models=[]
    for key,value in assumptions.items():
        if value is not None:geometry_assumption_models.append(GeometryAssumption(assumption_id=f"{identifier}:{key}",field_name=key,value=value,unit="sqft" if "sqft" in key else "value",source_type="User-Provided Assumption",source_note="Phase 28 merge patch",editable=True,verified=False,scenario_specific=True))
    footprint=q(shape(ground).area); gross=calculate_story_level_gfa(stories)
    return BuildableEnvelopeResult(
        scenario_id=identifier,calculation_status="Calculated" if complete else "Requires Review",
        parcel_geometry=parcel,ground_floor_envelope_geometry=ground,story_envelopes=stories,
        estimated_ground_footprint_sqft=footprint,estimated_total_gross_envelope_sqft=gross if complete else None,
        estimated_gfa_by_story={str(s.story_number):s.net_envelope_area_sqft for s in stories if s.net_envelope_area_sqft is not None},
        lot_coverage_percent=q(footprint/D(str(shape(parcel).area))*100),
        building_coverage_percent=q(footprint/D(str(shape(parcel).area))*100),
        open_space_area_sqft=q(shape(parcel).area-shape(ground).area),
        courtyard_area_sqft=courtyard_excluded,excluded_area_sqft=q(courtyard_excluded+D(str(applied_environmental))),
        geometry_assumptions=geometry_assumption_models,applied_rules=applied_rules,
        warnings=[*coverage["warnings"],"Environmental screening overlays were not deducted unless a verified applicable exclusion geometry was supplied."] + (["Approval-dependent hypothetical geometry is separate from the by-right envelope."] if approval_dependent else []),
    )
