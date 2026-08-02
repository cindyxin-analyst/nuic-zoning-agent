from __future__ import annotations
from decimal import Decimal
from shapely.geometry import Polygon, mapping, shape
from src.schemas.geometry import GeometryEdgeReference


def _inward_half_plane(edge, distance, extent):
    line=shape(edge.geometry); (x1,y1),(x2,y2)=list(line.coords)[0],list(line.coords)[-1]
    dx,dy=x2-x1,y2-y1; length=(dx*dx+dy*dy)**.5
    if not length: raise ValueError("PARCEL_GEOMETRY_INVALID")
    nx,ny=-dy/length,dx/length
    ax,ay=x1+nx*distance-dx/length*extent,y1+ny*distance-dy/length*extent
    bx,by=x2+nx*distance+dx/length*extent,y2+ny*distance+dy/length*extent
    return Polygon([(ax,ay),(bx,by),(bx+nx*extent,by+ny*extent),(ax+nx*extent,ay+ny*extent)])


def apply_edge_setbacks(parcel_geometry, classified_edges, setbacks):
    polygon=shape(parcel_geometry)
    if polygon.is_empty or not polygon.is_valid: return None,"PARCEL_GEOMETRY_INVALID",[]
    front=classified_edges.front_edge; rear=classified_edges.rear_edge; sides=classified_edges.side_edges
    requested={k:Decimal(str(v)) for k,v in setbacks.items() if v is not None}
    required=[]
    if "front" in requested:
        if front is None: return None,"FRONTAGE_NOT_DETERMINABLE",[]
        required.append((front,float(requested["front"]),"front"))
    if "rear" in requested:
        if rear is None: return None,"REAR_EDGE_NOT_DETERMINABLE",[]
        required.append((rear,float(requested["rear"]),"rear"))
    if "left" in requested or "right" in requested:
        if len(sides)<2: return None,"SETBACK_RULE_MISSING",[]
        ordered=sorted(sides,key=lambda e:e.edge_id)
        if "left" in requested: required.append((ordered[0],float(requested["left"]),"left"))
        if "right" in requested: required.append((ordered[-1],float(requested["right"]),"right"))
    if "corner_side" in requested:
        secondary=[e for e in classified_edges.street_facing_edges if not front or e.edge_id!=front.edge_id]
        if not secondary: return None,"FRONTAGE_NOT_DETERMINABLE",[]
        required.extend((edge,float(requested["corner_side"]),"corner_side") for edge in secondary)
    result=polygon; extent=max(polygon.bounds[2]-polygon.bounds[0],polygon.bounds[3]-polygon.bounds[1],100)*100
    applied=[]
    # Classified edges retain the validated CCW parcel-ring direction. Reusing
    # those original references is essential when clipping an upper-story
    # geometry whose vertex order/count no longer matches the parcel.
    for edge,distance,label in required:
        result=result.intersection(_inward_half_plane(edge,distance,extent))
        applied.append({"edge_id":edge.edge_id,"edge_type":label,"setback_ft":str(distance)})
        if result.is_empty: return None,"ENVELOPE_EMPTY",applied
        if result.geom_type not in {"Polygon"}: return None,"ENVELOPE_DISCONNECTED",applied
    return mapping(result),"Calculated",applied


def apply_building_depth_rule(geometry, front_edge, maximum_depth_ft):
    if maximum_depth_ft is None: return geometry,"Not Applicable"
    if front_edge is None: return None,"BUILDING_DEPTH_ORIGIN_UNKNOWN"
    # A maximum depth is a frontage-origin strip, not a uniform parcel inset.
    parcel=shape(geometry); line=shape(front_edge.geometry)
    coords=list(line.coords); (x1,y1),(x2,y2)=coords[0],coords[-1]
    dx,dy=x2-x1,y2-y1; length=(dx*dx+dy*dy)**.5
    if not length:return None,"BUILDING_DEPTH_ORIGIN_UNKNOWN"
    nx,ny=-dy/length,dx/length; extent=max(parcel.length,100)*10; depth=float(maximum_depth_ft)
    strip=Polygon([(x1-dx/length*extent,y1-dy/length*extent),(x2+dx/length*extent,y2+dy/length*extent),(x2+dx/length*extent+nx*depth,y2+dy/length*extent+ny*depth),(x1-dx/length*extent+nx*depth,y1-dy/length*extent+ny*depth)])
    result=parcel.intersection(strip)
    return (mapping(result),"Calculated") if not result.is_empty and result.geom_type=="Polygon" else (None,"ENVELOPE_EMPTY")
