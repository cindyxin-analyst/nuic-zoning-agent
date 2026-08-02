from __future__ import annotations
from decimal import Decimal
from hashlib import sha256
from math import atan2, degrees, pi
from shapely.geometry import LineString, mapping, shape
from src.financial.rounding import ratio
from src.geometry.validation import validate_parcel_geometry
from src.schemas.geometry import GeometryEdgeReference, ParcelGeometryAnalysis

D=Decimal
def q(v): return D(str(v)).quantize(D(".01"))
def azimuth(line):
    a,b=list(line.coords)[0],list(line.coords)[-1]
    return D(str((degrees(atan2(b[0]-a[0],b[1]-a[1]))+360)%360)).quantize(D(".01"))


def analyze_parcel_geometry(parcel_geometry, *, source_crs="EPSG:4326", street_adjacencies=None, geometry_source=None):
    valid=validate_parcel_geometry(parcel_geometry,source_crs=source_crs)
    poly=shape(valid.geometry); coords=list(poly.exterior.coords)
    edges=[]
    for idx,(a,b) in enumerate(zip(coords,coords[1:])):
        line=LineString([a,b])
        edges.append(GeometryEdgeReference(edge_id=f"edge_{idx}",edge_type="unclassified",length_ft=q(line.length),azimuth_degrees=azimuth(line),classification_basis="parcel topology only",confidence="low",geometry=mapping(line)))
    street_refs=[]
    for item in street_adjacencies or []:
        idx=item.get("edge_index")
        if isinstance(idx,int) and 0<=idx<len(edges) and item.get("verified") is True:
            old=edges[idx]
            ref=old.model_copy(update={"edge_type":"front","street_name":item.get("street_name"),"street_source":item.get("source"),"classification_basis":"verified street adjacency","confidence":"high"})
            edges[idx]=ref; street_refs.append(ref)
    front=street_refs[0] if len(street_refs)==1 else None
    rear=None; sides=[]
    if front:
        front_line=shape(front.geometry); fm=front_line.interpolate(.5,normalized=True)
        candidates=[e for e in edges if e.edge_id!=front.edge_id]
        rear=max(candidates,key=lambda e:shape(e.geometry).interpolate(.5,normalized=True).distance(fm))
        rear=rear.model_copy(update={"edge_type":"rear","classification_basis":"farthest boundary from verified frontage","confidence":"medium"})
        edges[int(rear.edge_id.split("_")[1])]=rear
        sides=[e.model_copy(update={"edge_type":"side","classification_basis":"remaining boundary after front/rear classification","confidence":"medium"}) for e in candidates if e.edge_id!=rear.edge_id]
    mrr=poly.minimum_rotated_rectangle
    mcoords=list(mrr.exterior.coords); lengths=[LineString([a,b]).length for a,b in zip(mcoords,mcoords[1:])]
    width=min(lengths) if lengths else None; depth=max(lengths) if lengths else None
    rectangularity=poly.area/mrr.area if mrr.area else None
    compactness=4*pi*poly.area/(poly.length**2) if poly.length else None
    irregular=rectangularity is not None and rectangularity < .80
    if len(street_refs)==0: config="Irregular" if irregular else "Not Determinable"
    elif len(street_refs)==1: config="Irregular" if irregular else "Interior"
    elif len(street_refs)==2:
        diff=abs(float(street_refs[0].azimuth_degrees)-float(street_refs[1].azimuth_degrees))%180
        config="Through" if diff<20 else "Corner"
    else: config="Multiple Frontage"
    warnings=[*valid.warnings]
    if not front: warnings.append("Front lot line was not guessed; verified street adjacency is required.")
    return ParcelGeometryAnalysis(
        parcel_area_sqft=q(poly.area),parcel_perimeter_ft=q(poly.length),
        minimum_rotated_rectangle_area_sqft=q(mrr.area),
        rectangularity_ratio=ratio(D(str(rectangularity))) if rectangularity is not None else None,
        compactness_ratio=ratio(D(str(compactness))) if compactness is not None else None,
        lot_width_ft=q(width) if width else None,lot_depth_ft=q(depth) if depth else None,
        frontage_length_ft=front.length_ft if front else None,
        rear_boundary_length_ft=rear.length_ft if rear else None,
        side_boundary_lengths_ft=[e.length_ft for e in sides],
        frontage_azimuth_degrees=front.azimuth_degrees if front else None,
        parcel_orientation=(f"{front.azimuth_degrees}° frontage azimuth" if front else None),
        frontage_classification="Verified Street Adjacency" if front else "Not Determinable",
        lot_configuration=config,is_corner_lot=config in {"Corner","Corner Through"},
        is_through_lot=config in {"Through","Corner Through"},is_flag_lot=False,
        is_irregular_lot=irregular,street_facing_edges=street_refs,front_edge=front,
        rear_edge=rear,side_edges=sides,
        geometry_status="Calculated" if front else "Requires Review",
        geometry_source=geometry_source,geometry_crs="EPSG:3424",
        warnings=warnings,
    ),valid
