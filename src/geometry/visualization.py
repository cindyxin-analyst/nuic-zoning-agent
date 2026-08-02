from __future__ import annotations
import json
from shapely.geometry import shape

def envelope_geojson(envelope) -> dict:
    features = []
    if envelope.parcel_geometry:
        features.append({"type": "Feature", "properties": {"layer": "parcel"}, "geometry": envelope.parcel_geometry})
    for story in envelope.story_envelopes:
        if story.result_geometry:
            features.append({"type": "Feature", "properties": {"layer": "story_envelope", "story": story.story_number}, "geometry": story.result_geometry})
    return {"type": "FeatureCollection", "features": features}

def geojson_size_mb(payload: dict) -> float:
    return len(json.dumps(payload, separators=(",", ":")).encode()) / 1024 / 1024

def build_plotly_figure(envelope):
    import plotly.graph_objects as go
    figure = go.Figure()
    for feature in envelope_geojson(envelope)["features"]:
        geom = shape(feature["geometry"]); x, y = geom.exterior.xy
        figure.add_trace(go.Scatter(x=x, y=y, mode="lines", fill="toself", name=f"{feature['properties']['layer']} {feature['properties'].get('story', '')}".strip()))
    figure.update_layout(yaxis={"scaleanchor": "x"}, title="Preliminary GIS Envelope")
    return figure
