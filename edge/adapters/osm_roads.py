"""Offline OpenStreetMap road network spatial intersection adapter via Shapely."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import Polygon as ShapelyPolygon
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from edge.ports.spatial_port import RoadNetworkPort


@dataclass(frozen=True)
class _RoadFeature:
    name: str
    geometry: BaseGeometry


class OsmRoadNetworkAdapter(RoadNetworkPort):
    """Loads West Sumatra OSM road GeoJSON and checks hazard polygon intersections."""

    def __init__(self, geojson_path: Path | str, *, road_buffer_deg: float = 0.00004) -> None:
        self._geojson_path = Path(geojson_path)
        # ~4.4m buffer around road centerline to reflect real road carriageway width
        self._road_buffer_deg = road_buffer_deg
        self._roads: list[_RoadFeature] = []
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self._geojson_path.exists():
            return

        raw = json.loads(self._geojson_path.read_text(encoding="utf-8"))
        for feature in raw.get("features", []):
            geom_dict = feature.get("geometry")
            if not geom_dict:
                continue
            geom = shape(geom_dict)
            if geom.is_empty:
                continue
            props = feature.get("properties") or {}
            name = (
                props.get("name")
                or props.get("ref")
                or props.get("highway")
                or "Ruas Jalan Tanpa Nama"
            )
            buffered = geom.buffer(self._road_buffer_deg) if self._road_buffer_deg > 0 else geom
            self._roads.append(_RoadFeature(name=str(name), geometry=buffered))

    def find_intersecting_road(
        self, polygon_ring_wgs84: Sequence[tuple[float, float]]
    ) -> tuple[bool, str | None]:
        self._ensure_loaded()
        if not self._roads or len(polygon_ring_wgs84) < 3:
            return False, None

        poly = ShapelyPolygon(polygon_ring_wgs84)
        if not poly.is_valid:
            poly = poly.buffer(0)

        for road in self._roads:
            if poly.intersects(road.geometry):
                return True, road.name

        return False, None
