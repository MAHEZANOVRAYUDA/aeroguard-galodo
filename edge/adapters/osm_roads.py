"""Offline OpenStreetMap road network spatial intersection adapter via Shapely STRtree."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pyproj import Transformer
from shapely import STRtree, transform as shapely_transform_coords
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from edge.ports.spatial_port import RoadNetworkPort

_WGS84_TO_UTM47S = Transformer.from_crs("EPSG:4326", "EPSG:32747", always_xy=True)


def _project_wgs84_to_utm(geom: BaseGeometry) -> BaseGeometry:
    def _fn(coords: np.ndarray) -> np.ndarray:
        xs, ys = _WGS84_TO_UTM47S.transform(coords[:, 0], coords[:, 1])
        return np.column_stack((xs, ys))

    return shapely_transform_coords(geom, _fn)


ROAD_HIGHWAY_PRIORITY: dict[str, int] = {
    "motorway": 100,
    "motorway_link": 95,
    "trunk": 90,
    "trunk_link": 85,
    "primary": 80,
    "primary_link": 75,
    "secondary": 70,
    "secondary_link": 65,
    "tertiary": 60,
    "tertiary_link": 55,
    "unclassified": 40,
    "residential": 30,
    "living_street": 20,
    "service": 15,
    "track": 10,
}

NON_VEHICLE_HIGHWAYS: frozenset[str] = frozenset(
    {"footway", "steps", "path", "pedestrian", "cycleway", "bridleway", "corridor"}
)


@dataclass(frozen=True)
class _RoadFeature:
    name: str
    geometry_utm: BaseGeometry
    priority: int
    has_explicit_name: bool


class OsmRoadNetworkAdapter(RoadNetworkPort):
    """Loads West Sumatra OSM road GeoJSON, buffers accurately in UTM 47S meters, and indexes via STRtree."""

    def __init__(self, geojson_path: Path | str, *, road_buffer_m: float = 4.5) -> None:
        self._geojson_path = Path(geojson_path)
        self._road_buffer_m = road_buffer_m
        self._roads: list[_RoadFeature] = []
        self._tree: STRtree | None = None
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self._geojson_path.exists():
            return

        raw = json.loads(self._geojson_path.read_text(encoding="utf-8"))
        for feature in raw.get("features", []):
            props = feature.get("properties") or {}
            # Skip non-road features (e.g., waterway reference lines stored in corridor vector file)
            highway_type = str(props.get("highway") or "").lower()
            if props.get("waterway") and not highway_type:
                continue
            if highway_type in NON_VEHICLE_HIGHWAYS:
                continue
            geom_dict = feature.get("geometry")
            if not geom_dict:
                continue
            geom_wgs84 = shape(geom_dict)
            if geom_wgs84.is_empty:
                continue
            explicit_name = props.get("name") or props.get("ref")
            name = explicit_name or highway_type or "Ruas Jalan Tanpa Nama"
            priority = ROAD_HIGHWAY_PRIORITY.get(highway_type, 25)
            geom_utm = _project_wgs84_to_utm(geom_wgs84)
            buffered = geom_utm.buffer(self._road_buffer_m) if self._road_buffer_m > 0 else geom_utm
            self._roads.append(
                _RoadFeature(
                    name=str(name),
                    geometry_utm=buffered,
                    priority=priority,
                    has_explicit_name=bool(explicit_name),
                )
            )

        if self._roads:
            self._tree = STRtree([r.geometry_utm for r in self._roads])

    def find_intersecting_road(
        self, polygon_ring_wgs84: Sequence[tuple[float, float]]
    ) -> tuple[bool, str | None]:
        self._ensure_loaded()
        if not self._roads or self._tree is None or len(polygon_ring_wgs84) < 3:
            return False, None

        utm_ring = [_WGS84_TO_UTM47S.transform(float(lon), float(lat)) for lon, lat in polygon_ring_wgs84]
        poly_utm = ShapelyPolygon(utm_ring)
        if not poly_utm.is_valid:
            poly_utm = poly_utm.buffer(0)

        candidate_indices = self._tree.query(poly_utm, predicate="intersects")
        if len(candidate_indices) > 0:
            best = max(
                (self._roads[int(idx)] for idx in candidate_indices),
                key=lambda r: (r.priority, r.has_explicit_name, r.name),
            )
            return True, best.name

        return False, None
