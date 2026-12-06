"""Offline DEMNAS BIG GeoTIFF elevation reader adapter via rasterio."""

from __future__ import annotations

import math
from pathlib import Path

import rasterio
from pyproj import Transformer

from edge.ports.spatial_port import DemElevationPort


class DemnasRasterAdapter(DemElevationPort):
    """Reads ground elevation (meters MSL) from a local DEMNAS GeoTIFF with safe fallback."""

    def __init__(self, raster_path: Path | str) -> None:
        self._raster_path = Path(raster_path)
        self._dataset: rasterio.DatasetReader | None = None
        self._to_raster_crs: Transformer | None = None
        self._load_attempted = False

    @property
    def raster_path(self) -> Path:
        return self._raster_path

    def _ensure_open(self) -> rasterio.DatasetReader | None:
        if self._dataset is not None:
            return self._dataset
        if self._load_attempted:
            return None
        self._load_attempted = True

        if not self._raster_path.exists():
            return None

        ds = rasterio.open(self._raster_path)
        self._dataset = ds
        if ds.crs is not None and str(ds.crs).upper() != "EPSG:4326":
            self._to_raster_crs = Transformer.from_crs("EPSG:4326", ds.crs, always_xy=True)
        return ds

    def get_elevation_m(self, lat: float, lon: float) -> float | None:
        ds = self._ensure_open()
        if ds is None:
            return None

        x, y = (lon, lat)
        if self._to_raster_crs is not None:
            x, y = self._to_raster_crs.transform(lon, lat)

        bounds = ds.bounds
        if not (bounds.left <= x <= bounds.right and bounds.bottom <= y <= bounds.top):
            return None

        try:
            sample = next(ds.sample([(x, y)], indexes=1))
            val = float(sample[0])
        except Exception:
            return None

        if math.isnan(val) or math.isinf(val):
            return None
        if ds.nodata is not None and abs(val - float(ds.nodata)) < 1e-6:
            return None
        return val

    def close(self) -> None:
        if self._dataset is not None:
            self._dataset.close()
            self._dataset = None
            self._load_attempted = False
