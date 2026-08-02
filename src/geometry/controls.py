from __future__ import annotations
from decimal import Decimal
from shapely import affinity
from shapely.geometry import box, mapping, shape


def apply_coverage_controls(parcel_geometry, geometry_envelope, *, max_building_coverage_pct=None, max_lot_coverage_pct=None):
    parcel,geom=shape(parcel_geometry),shape(geometry_envelope)
    candidates={"geometry_controlled":geom.area}; warnings=[]
    if max_building_coverage_pct is not None:
        candidates["building_coverage_controlled"]=parcel.area*float(max_building_coverage_pct)/100
    if max_lot_coverage_pct is not None:
        warnings.append("Lot coverage includes components beyond the principal building unless the verified rule states otherwise.")
    selected_name,selected_area=min(candidates.items(),key=lambda item:item[1])
    if selected_area<geom.area:
        factor=(selected_area/geom.area)**.5
        geom=affinity.scale(geom,xfact=factor,yfact=factor,origin="centroid")
    return mapping(geom),{"geometry_controlled_footprint":Decimal(str(candidates["geometry_controlled"])).quantize(Decimal(".01")),"coverage_controlled_footprint":Decimal(str(candidates.get("building_coverage_controlled"))).quantize(Decimal(".01")) if "building_coverage_controlled" in candidates else None,"selected_governing_footprint":Decimal(str(geom.area)).quantize(Decimal(".01")),"selection_basis":selected_name,"warnings":warnings}


def apply_open_space_and_courtyard(parcel_geometry,envelope_geometry,*,minimum_open_space_sqft=None,courtyard_area_sqft=None,courtyard_width_ft=None):
    parcel,geom=shape(parcel_geometry),shape(envelope_geometry); excluded=0.0; warnings=[]
    if minimum_open_space_sqft is not None and parcel.area-geom.area<float(minimum_open_space_sqft):
        target=max(0,parcel.area-float(minimum_open_space_sqft))
        if target<geom.area:
            factor=(target/geom.area)**.5 if geom.area else 0
            geom=affinity.scale(geom,xfact=factor,yfact=factor,origin="centroid")
    if courtyard_area_sqft:
        area=float(courtyard_area_sqft); width=float(courtyard_width_ft or area**.5)
        if width<=0:return None,"GEOMETRY_ASSUMPTION_INVALID",0
        depth=area/width; c=geom.centroid
        courtyard=box(c.x-width/2,c.y-depth/2,c.x+width/2,c.y+depth/2)
        actual=geom.intersection(courtyard)
        geom=geom.difference(actual); excluded+=actual.area
        if geom.is_empty:return None,"ENVELOPE_EMPTY",excluded
        warnings.append("User-provided courtyard assumption deducted from the preliminary envelope.")
    return mapping(geom),"Calculated",Decimal(str(excluded)).quantize(Decimal(".01"))
