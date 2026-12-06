"""Hexagonal spatial data ports for offline DEMNAS elevation and OSM road network."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class DemElevationPort(ABC):
    @abstractmethod
    def get_elevation_m(self, lat: float, lon: float) -> float | None:
        """Return ground elevation (meters MSL) at WGS84 (lat, lon), or None if unavailable."""


class RoadNetworkPort(ABC):
    @abstractmethod
    def find_intersecting_road(
        self, polygon_ring_wgs84: Sequence[tuple[float, float]]
    ) -> tuple[bool, str | None]:
        """Check whether a WGS84 polygon ring [(lon, lat), ...] intersects any road segment.

        Returns (intersects, road_name).
        """
