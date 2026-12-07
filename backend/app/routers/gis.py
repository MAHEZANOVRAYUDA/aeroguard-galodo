"""Offline GIS vector, DEMNAS hillshade raster, & basemap metadata endpoints."""

from __future__ import annotations

import json
from typing import Any

import cv2
import numpy as np
import rasterio
from rasterio.enums import Resampling
from fastapi import APIRouter, Depends
from fastapi.responses import Response

from backend.app.dependencies import get_settings
from backend.app.schemas import BasemapInfoResponse
from edge.config import EdgeSettings

router = APIRouter(prefix="/api/v1/gis", tags=["gis"])

DEFAULT_CORRIDOR_BBOX = [100.28, -0.55, 100.44, -0.42]


@router.get("/basemap-info", response_model=BasemapInfoResponse)
def get_basemap_info(
    settings: EdgeSettings = Depends(get_settings),
) -> BasemapInfoResponse:
    pmtiles_exists = settings.offline_tiles_path.exists() and settings.offline_tiles_path.is_file()
    roads_exists = settings.osm_roads_path.exists() and settings.osm_roads_path.is_file()
    bbox = DEFAULT_CORRIDOR_BBOX
    if settings.demnas_raster_path.exists():
        try:
            with rasterio.open(settings.demnas_raster_path) as ds:
                b = ds.bounds
                bbox = [float(b.left), float(b.bottom), float(b.right), float(b.top)]
        except Exception:
            pass
    return BasemapInfoResponse(
        pmtiles_available=pmtiles_exists,
        pmtiles_url=f"/tiles/{settings.offline_tiles_path.name}" if pmtiles_exists else None,
        roads_available=roads_exists,
        roads_url="/api/v1/gis/roads" if roads_exists else None,
        corridor_bbox=bbox,
    )


@router.get("/roads")
def get_offline_osm_roads(
    settings: EdgeSettings = Depends(get_settings),
) -> dict[str, Any]:
    if not settings.osm_roads_path.exists():
        return {"type": "FeatureCollection", "features": []}
    return json.loads(settings.osm_roads_path.read_text(encoding="utf-8"))


@router.get("/demnas-hillshade.png")
def get_offline_demnas_hillshade(
    settings: EdgeSettings = Depends(get_settings),
) -> Response:
    """Render a 100% offline topographic hypsometric + hillshade PNG from local DEMNAS GeoTIFF."""
    if not settings.demnas_raster_path.exists():
        return Response(status_code=404)

    with rasterio.open(settings.demnas_raster_path) as ds:
        target_h = min(512, max(1, ds.height))
        target_w = min(512, max(1, ds.width))
        elev = ds.read(
            1,
            out_shape=(target_h, target_w),
            resampling=Resampling.bilinear,
        ).astype(np.float32)
        if ds.nodata is not None:
            elev[np.isclose(elev, float(ds.nodata))] = np.nan
        elev[elev <= -9990.0] = np.nan
        if np.any(np.isnan(elev)):
            elev = np.where(np.isnan(elev), float(np.nanmedian(elev)), elev)

    # Compute shaded relief (azimuth 315°, altitude 45°)
    dy, dx = np.gradient(elev)
    slope = np.pi / 2.0 - np.arctan(np.hypot(dx * 0.25, dy * 0.25))
    aspect = np.arctan2(-dx, dy)
    az_rad = np.radians(315.0)
    alt_rad = np.radians(45.0)
    shaded = (
        np.sin(alt_rad) * np.sin(slope)
        + np.cos(alt_rad) * np.cos(slope) * np.cos(az_rad - aspect)
    )
    shaded = np.clip((shaded + 1.0) * 0.5, 0.25, 1.0)

    # Hypsometric tropical valley palette (deep valley teal-green -> ridge olive-slate)
    emin, emax = float(np.nanmin(elev)), float(np.nanmax(elev))
    norm = np.clip((elev - emin) / max(emax - emin, 1.0), 0.0, 1.0)
    r = np.clip((26 + norm * 48) * shaded, 0, 255).astype(np.uint8)
    g = np.clip((52 + norm * 62) * shaded, 0, 255).astype(np.uint8)
    b = np.clip((48 + norm * 38) * shaded, 0, 255).astype(np.uint8)

    # Subtle elevation contour lines every 15 meters
    contour_mask = (np.floor(elev / 15.0) != np.floor(np.roll(elev, 1, axis=0) / 15.0)) | (
        np.floor(elev / 15.0) != np.floor(np.roll(elev, 1, axis=1) / 15.0)
    )
    r[contour_mask] = np.clip(r[contour_mask].astype(np.int16) + 28, 0, 255).astype(np.uint8)
    g[contour_mask] = np.clip(g[contour_mask].astype(np.int16) + 34, 0, 255).astype(np.uint8)
    b[contour_mask] = np.clip(b[contour_mask].astype(np.int16) + 30, 0, 255).astype(np.uint8)

    bgr = cv2.merge((b, g, r))
    # Upscale smoothly to 512x512 if source raster was smaller
    bgr_hi = (
        cv2.resize(bgr, (512, 512), interpolation=cv2.INTER_CUBIC)
        if bgr.shape[:2] != (512, 512)
        else bgr
    )
    ok, encoded = cv2.imencode(".png", bgr_hi)
    if not ok:
        return Response(status_code=500)

    return Response(
        content=encoded.tobytes(),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )
