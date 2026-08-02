from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from shapely.geometry import Point, shape
from src.geometry.validation import validate_parcel_geometry
from src.schemas.geometry import TopographyResult
from src.settings import get_settings


class ElevationDataProvider(ABC):
    source_id="unknown"
    @abstractmethod
    def get_elevation_metadata(self): ...
    @abstractmethod
    def sample_points(self,points): ...
    def sample_polygon(self,polygon,points): return self.sample_points(points)
    def get_raster_window(self,bounds): raise NotImplementedError


class MockElevationProvider(ElevationDataProvider):
    source_id="mock_elevation"
    def __init__(self,values=None,resolution_ft=3):
        self.values=values; self.resolution_ft=resolution_ft
    def get_elevation_metadata(self):
        return {"source_name":"Mock elevation","source_type":"test","source_crs":"EPSG:3424","resolution_ft":self.resolution_ft,"source_date":date(2026,1,1)}
    def sample_points(self,points):
        if callable(self.values): return [Decimal(str(self.values(x,y))) for x,y in points]
        if self.values is not None:
            if len(self.values)<len(points): return [Decimal(str(self.values[i%len(self.values)])) for i in range(len(points))]
            return [Decimal(str(v)) for v in self.values[:len(points)]]
        return [Decimal(str(x/100+y/200)) for x,y in points]


class OptionalUSGSElevationProvider(ElevationDataProvider):
    source_id="usgs_3dep_elevation"
    def get_elevation_metadata(self): return {"source_name":"USGS 3DEP","source_type":"official_public_elevation","source_crs":"EPSG:4326"}
    def sample_points(self,points): raise RuntimeError("TOPOGRAPHY_SOURCE_UNAVAILABLE")


class LocalRasterElevationProvider(ElevationDataProvider):
    source_id="local_dem_raster"
    def __init__(self,path):
        self.path=Path(path)
    def get_elevation_metadata(self): return {"source_name":"Administrator local DEM","source_type":"local_raster","source_crs":None}
    def sample_points(self,points):
        try: import rasterio
        except ImportError as exc: raise RuntimeError("TOPOGRAPHY_SOURCE_UNAVAILABLE") from exc
        with rasterio.open(self.path) as dataset:
            return [Decimal(str(value[0])) for value in dataset.sample(points)]


def calculate_grade_change(front,rear): return None if front is None or rear is None else abs(front-rear)
def calculate_average_slope(grade_change,horizontal_distance):
    return None if grade_change is None or not horizontal_distance else grade_change/Decimal(str(horizontal_distance))*100
def calculate_steep_slope_area_percent(slopes,threshold):
    return None if not slopes else Decimal(sum(value>=threshold for value in slopes))/Decimal(len(slopes))*100


def sample_parcel_topography(parcel_geometry,provider,sampling_config=None,*,source_crs="EPSG:3424",property_id=None,front_edge=None,rear_edge=None):
    config=sampling_config or {}; settings=get_settings()
    maximum=min(int(config.get("maximum_sample_count",settings.max_elevation_sample_points)),settings.max_elevation_sample_points)
    spacing=Decimal(str(config.get("sample_spacing_ft",settings.default_elevation_sample_spacing_ft)))
    try: valid=validate_parcel_geometry(parcel_geometry,source_crs=source_crs)
    except ValueError:
        return TopographyResult(property_id=property_id,parcel_geometry_hash="invalid",topography_status="Invalid Parcel Geometry")
    poly=shape(valid.geometry); points=list(poly.exterior.coords)[:-1]
    centroid=poly.centroid; points.append((centroid.x,centroid.y))
    front_index=rear_index=None
    if front_edge:
        p=shape(front_edge.geometry).interpolate(.5,normalized=True); front_index=len(points); points.append((p.x,p.y))
    if rear_edge:
        p=shape(rear_edge.geometry).interpolate(.5,normalized=True); rear_index=len(points); points.append((p.x,p.y))
    minx,miny,maxx,maxy=poly.bounds; x=minx+float(spacing)
    while x<maxx and len(points)<maximum:
        y=miny+float(spacing)
        while y<maxy and len(points)<maximum:
            if poly.contains(Point(x,y)): points.append((x,y))
            y+=float(spacing)
        x+=float(spacing)
    points=points[:maximum]
    try:
        meta=provider.get_elevation_metadata(); values=provider.sample_points(points)
    except Exception:
        return TopographyResult(property_id=property_id,parcel_geometry_hash=valid.geometry_hash,source_id=getattr(provider,"source_id",None),sample_count=0,topography_status="Source Unavailable",data_quality_notes=["TOPOGRAPHY_SOURCE_UNAVAILABLE"])
    if len(values)<2:
        return TopographyResult(property_id=property_id,parcel_geometry_hash=valid.geometry_hash,source_id=provider.source_id,sample_count=len(values),topography_status="Not Calculable",data_quality_notes=["At least two elevation samples are required."])
    front=values[front_index] if front_index is not None and front_index<len(values) else None
    rear=values[rear_index] if rear_index is not None and rear_index<len(values) else None
    grade=calculate_grade_change(front,rear)
    slope=calculate_average_slope(grade,float(shape(front_edge.geometry).distance(shape(rear_edge.geometry))) if front_edge and rear_edge else None)
    pair_slopes=[]
    for i in range(len(points)-1):
        distance=Point(points[i]).distance(Point(points[i+1]))
        if distance: pair_slopes.append(abs(values[i+1]-values[i])/Decimal(str(distance))*100)
    low_resolution=meta.get("resolution_ft") and Decimal(str(meta["resolution_ft"]))>min(Decimal(str(maxx-minx)),Decimal(str(maxy-miny)))/2
    status="Requires Topographic Survey" if low_resolution else "Verified Public Elevation Screening"
    return TopographyResult(
        property_id=property_id,parcel_geometry_hash=valid.geometry_hash,source_id=provider.source_id,
        source_name=meta.get("source_name"),source_type=meta.get("source_type"),source_date=meta.get("source_date"),
        source_resolution=f"{meta.get('resolution_ft')} ft" if meta.get("resolution_ft") else None,
        source_crs=meta.get("source_crs"),sample_count=len(values),sampling_method=f"vertices, centroid, frontage/rear midpoint, interior grid at {spacing} ft",
        min_elevation_ft=min(values),max_elevation_ft=max(values),mean_elevation_ft=Decimal(str(mean(values))),
        median_elevation_ft=Decimal(str(median(values))),front_elevation_ft=front,rear_elevation_ft=rear,
        grade_change_ft=grade,average_slope_percent=slope,
        maximum_sampled_slope_percent=max(pair_slopes) if pair_slopes else None,
        steep_slope_area_percent=calculate_steep_slope_area_percent(pair_slopes,settings.steep_slope_threshold_percent),
        topography_status=status,survey_required=True,
        data_quality_notes=["Elevation is public-data screening, not design-grade topography.","Interpolation method: direct provider point samples; no surface interpolation."],
    )
