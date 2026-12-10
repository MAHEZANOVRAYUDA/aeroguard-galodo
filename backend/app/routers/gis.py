"""Offline GIS vector, DEMNAS hillshade raster, & basemap metadata endpoints."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import math
import threading

import cv2
import numpy as np
import rasterio
from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

from backend.app.dependencies import get_settings
from backend.app.schemas import BasemapInfoResponse
from edge.config import EdgeSettings

router = APIRouter(prefix="/api/v1/gis", tags=["gis"])

DEFAULT_CORRIDOR_BBOX = [100.28, -0.55, 100.44, -0.42]

_CACHE_LOCK = threading.Lock()
# Keyed by (resolved_path, mtime_ns, size_bytes, theme) -> (png_bytes, etag)
_HILLSHADE_CACHE: dict[tuple[str, int, int, str], tuple[bytes, str]] = {}
# Bounded LRU tile cache for dynamic XYZ offline hillshade tiles -> (png_bytes, etag)
_TILE_CACHE: OrderedDict[tuple[str, int, int, str, int, int, int], tuple[bytes, str]] = OrderedDict()
_MAX_TILE_CACHE = 512


def _tile_xy_to_wgs84_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Convert XYZ slippy tile coordinates to (west_lon, south_lat, east_lon, north_lat)."""
    n = 2.0 ** z
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0
    north = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    south = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * (y + 1) / n))))
    return west, south, east, north


def _colorize_hillshade(
    elev: np.ndarray,
    dx_m: float,
    dy_m: float,
    *,
    theme: str,
    contour_step: float,
    norm_min: float = 0.0,
    norm_max: float = 2200.0,
) -> np.ndarray:
    """Render metric shaded relief + hypsometric coloring + contour lines into BGR uint8."""
    z_factor = 2.4
    dy, dx = np.gradient(elev * z_factor, max(dy_m, 1.0), max(dx_m, 1.0))
    dz_dn = -dy
    dz_de = dx
    slope = np.pi / 2.0 - np.arctan(np.hypot(dz_de, dz_dn))
    aspect = np.arctan2(-dz_de, dz_dn)
    az_rad = np.radians(315.0)
    alt_rad = np.radians(45.0)
    shaded = (
        np.sin(alt_rad) * np.sin(slope)
        + np.cos(alt_rad) * np.cos(slope) * np.cos(az_rad - aspect)
    )

    ocean_mask = elev <= 0.5
    norm = np.clip((elev - norm_min) / max(norm_max - norm_min, 1.0), 0.0, 1.0)

    if theme == "light":
        light_shade = np.clip(0.58 + shaded * 0.48, 0.55, 1.08)
        r = np.clip((196 + norm * 38) * light_shade, 0, 255).astype(np.uint8)
        g = np.clip((214 - norm * 16) * light_shade, 0, 255).astype(np.uint8)
        b = np.clip((184 - norm * 30) * light_shade, 0, 255).astype(np.uint8)
        r[ocean_mask] = 186
        g[ocean_mask] = 216
        b[ocean_mask] = 238
    else:
        dark_shade = np.clip((shaded + 1.0) * 0.5, 0.25, 1.0)
        r = np.clip((24 + norm * 58) * dark_shade, 0, 255).astype(np.uint8)
        g = np.clip((52 + norm * 66) * dark_shade, 0, 255).astype(np.uint8)
        b = np.clip((48 + norm * 42) * dark_shade, 0, 255).astype(np.uint8)
        r[ocean_mask] = 13
        g[ocean_mask] = 27
        b[ocean_mask] = 44

    levels = np.floor(elev / contour_step)
    contour_mask = np.zeros(elev.shape, dtype=bool)
    contour_mask[1:, :] |= levels[1:, :] != levels[:-1, :]
    contour_mask[:, 1:] |= levels[:, 1:] != levels[:, :-1]
    contour_mask &= ~ocean_mask
    if theme == "light":
        r[contour_mask] = np.clip(r[contour_mask].astype(np.int16) - 22, 0, 255).astype(np.uint8)
        g[contour_mask] = np.clip(g[contour_mask].astype(np.int16) - 22, 0, 255).astype(np.uint8)
        b[contour_mask] = np.clip(b[contour_mask].astype(np.int16) - 18, 0, 255).astype(np.uint8)
    else:
        r[contour_mask] = np.clip(r[contour_mask].astype(np.int16) + 20, 0, 255).astype(np.uint8)
        g[contour_mask] = np.clip(g[contour_mask].astype(np.int16) + 26, 0, 255).astype(np.uint8)
        b[contour_mask] = np.clip(b[contour_mask].astype(np.int16) + 22, 0, 255).astype(np.uint8)

    return cv2.merge((b, g, r))


def _render_hillshade_tile_png(
    raster_path,
    *,
    z: int,
    x: int,
    y: int,
    theme: str = "dark",
) -> bytes:
    """Render a crisp 256x256 seamless XYZ hillshade tile directly from local DEMNAS GeoTIFF."""
    west, south, east, north = _tile_xy_to_wgs84_bounds(z, x, y)
    pad_lon = (east - west) / 128.0
    pad_lat = (north - south) / 128.0
    tile_sz = 256
    padded_sz = tile_sz + 4  # 2px border on all sides to eliminate tile-edge gradient seams

    with rasterio.open(raster_path) as ds:
        b = ds.bounds
        # Fast ocean/out-of-bounds tile if completely outside raster extent
        if east <= b.left or west >= b.right or north <= b.bottom or south >= b.top:
            bg_bgr = (238, 216, 186) if theme == "light" else (44, 27, 13)
            blank = np.full((tile_sz, tile_sz, 3), bg_bgr, dtype=np.uint8)
            _, enc = cv2.imencode(".png", blank)
            return enc.tobytes()

        win = from_bounds(
            west - pad_lon,
            south - pad_lat,
            east + pad_lon,
            north + pad_lat,
            ds.transform,
        )
        elev = ds.read(
            1,
            window=win,
            out_shape=(padded_sz, padded_sz),
            boundless=True,
            fill_value=0.0,
            resampling=Resampling.bilinear,
        ).astype(np.float32)
        if ds.nodata is not None:
            elev[np.isclose(elev, float(ds.nodata))] = 0.0
        elev[elev <= -9990.0] = 0.0
        elev = np.nan_to_num(elev, nan=0.0)

    mid_lat = 0.5 * (south + north)
    m_per_deg_lat = 111_320.0
    m_per_deg_lon = 111_320.0 * max(math.cos(math.radians(mid_lat)), 0.1)
    dx_m = (east - west) * m_per_deg_lon / tile_sz
    dy_m = (north - south) * m_per_deg_lat / tile_sz

    contour_step = 150.0 if z <= 9 else (50.0 if z <= 11 else (25.0 if z <= 13 else 10.0))
    bgr_padded = _colorize_hillshade(elev, dx_m, dy_m, theme=theme, contour_step=contour_step)
    bgr = bgr_padded[2:-2, 2:-2]
    ok, encoded = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("Failed to encode XYZ hillshade tile PNG")
    return encoded.tobytes()


def _render_demnas_hillshade_png(raster_path, *, theme: str = "dark") -> bytes:
    with rasterio.open(raster_path) as ds:
        # Preserve geographic aspect ratio up to 1280px max side so province-wide Sumbar stays crisp
        max_side = 1280
        scale = min(1.0, max_side / max(ds.width, ds.height, 1))
        target_w = max(1, int(round(ds.width * scale)))
        target_h = max(1, int(round(ds.height * scale)))
        elev = ds.read(
            1,
            out_shape=(target_h, target_w),
            resampling=Resampling.bilinear,
        ).astype(np.float32)
        if ds.nodata is not None:
            elev[np.isclose(elev, float(ds.nodata))] = np.nan
        elev[elev <= -9990.0] = np.nan
        if np.any(np.isnan(elev)):
            med = float(np.nanmedian(elev)) if not np.all(np.isnan(elev)) else 0.0
            elev = np.where(np.isnan(elev), med, elev)

        bounds = ds.bounds
        is_geographic = ds.crs is None or ds.crs.is_geographic
        if is_geographic:
            mid_lat = 0.5 * (float(bounds.bottom) + float(bounds.top))
            m_per_deg_lat = 111_320.0
            m_per_deg_lon = 111_320.0 * max(math.cos(math.radians(mid_lat)), 0.1)
            dx_m = max((float(bounds.right) - float(bounds.left)) * m_per_deg_lon / max(target_w, 1), 1.0)
            dy_m = max((float(bounds.top) - float(bounds.bottom)) * m_per_deg_lat / max(target_h, 1), 1.0)
        else:
            dx_m = max((float(bounds.right) - float(bounds.left)) / max(target_w, 1), 1.0)
            dy_m = max((float(bounds.top) - float(bounds.bottom)) / max(target_h, 1), 1.0)

    ocean_mask = elev <= 0.5
    land_vals = elev[~ocean_mask]
    emin = float(np.nanmin(land_vals)) if land_vals.size > 0 else float(np.nanmin(elev))
    emax = float(np.nanmax(land_vals)) if land_vals.size > 0 else float(np.nanmax(elev))
    contour_step = 150.0 if (emax - emin) > 1000.0 else 15.0
    bgr = _colorize_hillshade(
        elev,
        dx_m,
        dy_m,
        theme=theme,
        contour_step=contour_step,
        norm_min=emin,
        norm_max=emax,
    )
    ok, encoded = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("Failed to encode DEMNAS hillshade PNG")
    return encoded.tobytes()


@router.get("/basemap-info", response_model=BasemapInfoResponse)
def get_basemap_info(
    settings: EdgeSettings = Depends(get_settings),
) -> BasemapInfoResponse:
    pmtiles_exists = settings.offline_tiles_path.exists() and settings.offline_tiles_path.is_file()
    roads_exists = settings.osm_roads_path.exists() and settings.osm_roads_path.is_file()
    bbox = DEFAULT_CORRIDOR_BBOX
    version_parts: list[str] = []
    if settings.demnas_raster_path.exists():
        st_dem = settings.demnas_raster_path.stat()
        version_parts.append(f"d{st_dem.st_size}-{st_dem.st_mtime_ns}")
        try:
            with rasterio.open(settings.demnas_raster_path) as ds:
                b = ds.bounds
                bbox = [float(b.left), float(b.bottom), float(b.right), float(b.top)]
        except Exception:
            pass
    if roads_exists:
        st_rd = settings.osm_roads_path.stat()
        version_parts.append(f"r{st_rd.st_size}-{st_rd.st_mtime_ns}")
    gis_ver = hashlib.sha256("|".join(version_parts).encode("utf-8")).hexdigest()[:10] if version_parts else "v1"
    return BasemapInfoResponse(
        pmtiles_available=pmtiles_exists,
        pmtiles_url=f"/tiles/{settings.offline_tiles_path.name}" if pmtiles_exists else None,
        roads_available=roads_exists,
        roads_url=f"/api/v1/gis/roads?v={gis_ver}" if roads_exists else None,
        corridor_bbox=bbox,
    )


@router.get("/roads")
def get_offline_osm_roads(
    request: Request,
    settings: EdgeSettings = Depends(get_settings),
) -> Response:
    if not settings.osm_roads_path.exists():
        return JSONResponse(
            content={"type": "FeatureCollection", "features": []},
            media_type="application/geo+json",
            headers={"Cache-Control": "no-cache"},
        )
    st = settings.osm_roads_path.stat()
    etag = f'"{st.st_size}-{st.st_mtime_ns}"'
    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=304,
            headers={"ETag": etag, "Cache-Control": "public, max-age=3600"},
        )
    return FileResponse(
        path=settings.osm_roads_path,
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=3600", "ETag": etag},
    )


@router.get("/demnas-hillshade.png")
def get_offline_demnas_hillshade(
    request: Request,
    theme: str = Query(default="dark", pattern="^(dark|light)$"),
    settings: EdgeSettings = Depends(get_settings),
) -> Response:
    """Render a cached 100% offline topographic hypsometric + hillshade PNG from local DEMNAS GeoTIFF."""
    raster_path = settings.demnas_raster_path
    if not raster_path.exists():
        return Response(status_code=404)

    st = raster_path.stat()
    cache_key = (str(raster_path.resolve()), st.st_mtime_ns, st.st_size, theme)
    with _CACHE_LOCK:
        cached = _HILLSHADE_CACHE.get(cache_key)
    if cached is None:
        png_bytes = _render_demnas_hillshade_png(raster_path, theme=theme)
        etag = f'"{hashlib.sha256(png_bytes).hexdigest()[:16]}"'
        with _CACHE_LOCK:
            if len(_HILLSHADE_CACHE) >= 12:
                _HILLSHADE_CACHE.clear()
            _HILLSHADE_CACHE[cache_key] = (png_bytes, etag)
    else:
        png_bytes, etag = cached

    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=304,
            headers={"ETag": etag, "Cache-Control": "public, max-age=0, must-revalidate"},
        )

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=0, must-revalidate", "ETag": etag},
    )


@router.get("/hillshade/{z}/{x}/{y}.png")
def get_offline_hillshade_tile(
    request: Request,
    z: int = FastApiPath(ge=5, le=18),
    x: int = FastApiPath(ge=0),
    y: int = FastApiPath(ge=0),
    theme: str = Query(default="dark", pattern="^(dark|light)$"),
    settings: EdgeSettings = Depends(get_settings),
) -> Response:
    """Serve crisp 256x256 seamless offline XYZ topographic hillshade tiles with RAM + disk cache."""
    raster_path = settings.demnas_raster_path
    if not raster_path.exists():
        return Response(status_code=404)

    st = raster_path.stat()
    resolved = str(raster_path.resolve())
    key = (resolved, st.st_mtime_ns, st.st_size, theme, z, x, y)
    with _CACHE_LOCK:
        cached = _TILE_CACHE.get(key)
        if cached is not None:
            _TILE_CACHE.move_to_end(key)

    if cached is None:
        sig = hashlib.sha256(f"{resolved}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()[:12]
        disk_path = settings.storage_dir / "tile_cache" / f"{sig}_{theme}" / f"{z}_{x}_{y}.png"
        if disk_path.is_file():
            png_bytes = disk_path.read_bytes()
        else:
            png_bytes = _render_hillshade_tile_png(raster_path, z=z, x=x, y=y, theme=theme)
            try:
                disk_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_path = disk_path.with_suffix(".tmp")
                tmp_path.write_bytes(png_bytes)
                tmp_path.replace(disk_path)
            except OSError:
                pass
        etag = f'"{hashlib.sha256(png_bytes).hexdigest()[:16]}"'
        with _CACHE_LOCK:
            _TILE_CACHE[key] = (png_bytes, etag)
            if len(_TILE_CACHE) > _MAX_TILE_CACHE:
                _TILE_CACHE.popitem(last=False)
    else:
        png_bytes, etag = cached

    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=304,
            headers={"ETag": etag, "Cache-Control": "public, max-age=86400"},
        )

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400", "ETag": etag},
    )
