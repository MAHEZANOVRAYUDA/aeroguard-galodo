"""Utility to build offline West Sumatra DEMNAS/Copernicus DEM, OSM roads/rivers, & PMTiles.

Supports both:
- Single corridor demo/fetch (Koridor Lembah Anai)
- Full West Sumatra Disaster-Prone Coverage (--fetch-sumbar-all):
  Padang (Lubuk Minturun, Kuranji, Limau Manis/Pauh, Lubuk Kilangan, Bungus, Koto Tangah),
  Padang Pariaman (Batang Anai, Kayu Tanam), Tanah Datar (Lembah Anai, Marapi, Batusangkar),
  Agam & Bukittinggi (Malalak, Maninjau, Bukik Batabuah), Pesisir Selatan (Tarusan, Bayang,
  Painan, Batang Kapas, Sutera, Lengayang), Solok & Sitinjau Lauik, Solok Selatan (Muara Labuh,
  Sangir), Lima Puluh Kota (Kelok 9, Harau), dan Pasaman / Pasaman Barat (Talamau).
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject
from rasterio.windows import from_bounds

# Default single-corridor bounding box: Lembah Anai - Padang Panjang
DEFAULT_SUMBAR_BBOX = (100.28, -0.55, 100.44, -0.42)

# Full West Sumatra province bounding box (all 19 Kab/Kota including Kep. Mentawai, Dharmasraya, Sijunjung, Pasaman Utara)
SUMBAR_PROVINCE_BBOX = (98.55, -3.55, 101.90, 0.92)

# High-risk Galodo / flood / landslide hotspot clusters for detailed local roads & streams
SUMBAR_DISASTER_HOTSPOTS: list[dict[str, Any]] = [
    {
        "id": "padang_batang_anai",
        "name": "Padang (Lubuk Minturun, Kuranji, Limau Manis, Lubuk Kilangan) & Batang Anai",
        "bbox": (100.26, -1.06, 100.54, -0.72),
    },
    {
        "id": "lembah_anai_marapi_agam_tanah_datar",
        "name": "Lembah Anai, Padang Panjang, Agam (Malalak/Marapi) & Tanah Datar",
        "bbox": (100.14, -0.56, 100.64, -0.22),
    },
    {
        "id": "pesisir_selatan",
        "name": "Pesisir Selatan (Tarusan, Bayang, Painan, Batang Kapas, Sutera, Lengayang)",
        "bbox": (100.38, -1.90, 100.90, -1.10),
    },
    {
        "id": "solok_sitinjau_lauik",
        "name": "Kab/Kota Solok & Koridor Sitinjau Lauik - Gunung Talang - Alahan Panjang",
        "bbox": (100.52, -1.12, 100.82, -0.74),
    },
    {
        "id": "solok_selatan",
        "name": "Solok Selatan (Muara Labuh, Sangir, Pauh Duo)",
        "bbox": (100.96, -1.68, 101.36, -1.32),
    },
    {
        "id": "limapuluh_kota_kelok9",
        "name": "Lima Puluh Kota & Koridor Kelok 9 - Harau - Pangkalan",
        "bbox": (100.62, -0.26, 100.88, 0.06),
    },
    {
        "id": "pasaman_talamau",
        "name": "Pasaman & Pasaman Barat (Koridor Talamau - Simpang Ampek - Lubuk Sikaping - Rao)",
        "bbox": (99.45, -0.02, 100.35, 0.85),
    },
    {
        "id": "sijunjung_dharmasraya",
        "name": "Sijunjung, Sawahlunto & Dharmasraya (Muaro Sijunjung - Pulau Punjung)",
        "bbox": (100.75, -1.35, 101.85, -0.55),
    },
    {
        "id": "kepulauan_mentawai",
        "name": "Kepulauan Mentawai (Siberut, Sipora/Tuapejat, Pagai Utara & Selatan)",
        "bbox": (98.58, -3.35, 100.52, -0.95),
    },
]

COPERNICUS_SUMBAR_COG_URL = (
    "https://copernicus-dem-30m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_10_S01_00_E100_00_DEM/"
    "Copernicus_DSM_COG_10_S01_00_E100_00_DEM.tif"
)

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)


def _copernicus_tile_url(lat_floor: int, lon_floor: int) -> str:
    ns = "N" if lat_floor >= 0 else "S"
    ew = "E" if lon_floor >= 0 else "W"
    name = f"Copernicus_DSM_COG_10_{ns}{abs(lat_floor):02d}_00_{ew}{abs(lon_floor):03d}_00_DEM"
    return f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"


def clip_demnas_raster(
    src_tif: Path,
    dst_tif: Path,
    bbox: tuple[float, float, float, float] | None = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Clip (or normalize/mosaic) downloaded BIG DEMNAS GeoTIFF(s) into a WGS84 EPSG:4326 raster."""
    from rasterio.merge import merge as rasterio_merge

    dst_tif.parent.mkdir(parents=True, exist_ok=True)

    if src_tif.is_dir():
        tif_files = sorted(src_tif.glob("*.tif")) + sorted(src_tif.glob("*.tiff"))
        if not tif_files:
            raise FileNotFoundError(f"Tidak ditemukan file .tif di folder {src_tif}")
        datasets = [rasterio.open(f) for f in tif_files]
        try:
            mosaic, out_transform = rasterio_merge(datasets)
            profile = datasets[0].profile.copy()
            profile.update(
                driver="GTiff",
                height=mosaic.shape[1],
                width=mosaic.shape[2],
                transform=out_transform,
                crs=datasets[0].crs or "EPSG:4326",
                nodata=datasets[0].nodata if datasets[0].nodata is not None else -9999.0,
                tiled=True,
                blockxsize=256,
                blockysize=256,
                compress="deflate",
            )
            with rasterio.open(dst_tif, "w", **profile) as dst:
                dst.write(mosaic)
        finally:
            for ds in datasets:
                ds.close()
        return dst_tif

    with rasterio.open(src_tif) as src:
        if bbox is not None:
            min_lon = max(bbox[0], float(src.bounds.left))
            min_lat = max(bbox[1], float(src.bounds.bottom))
            max_lon = min(bbox[2], float(src.bounds.right))
            max_lat = min(bbox[3], float(src.bounds.top))
            if min_lon >= max_lon or min_lat >= max_lat:
                raise ValueError(
                    f"Bbox {bbox} tidak beririsan dengan cakupan raster {src.bounds}"
                )
            window = from_bounds(min_lon, min_lat, max_lon, max_lat, src.transform)
            data = src.read(window=window)
            out_transform = src.window_transform(window)
        else:
            data = src.read()
            out_transform = src.transform

        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            height=data.shape[1],
            width=data.shape[2],
            transform=out_transform,
            crs=src.crs or "EPSG:4326",
            nodata=src.nodata if src.nodata is not None else -9999.0,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            compress="deflate",
        )
        with rasterio.open(dst_tif, "w", **profile) as dst:
            dst.write(data)
    return dst_tif


def generate_demo_lembah_anai_gis(
    demnas_out: Path = Path("gis_data/demnas/sumbar_corridor_demnas.tif"),
    osm_out: Path = Path("gis_data/osm/sumbar_roads.geojson"),
) -> tuple[Path, Path]:
    """Generate lightweight offline Lembah Anai DEMNAS raster & OSM road corridor for laptop MVP testing."""
    demnas_out.parent.mkdir(parents=True, exist_ok=True)
    osm_out.parent.mkdir(parents=True, exist_ok=True)

    min_lon, min_lat, max_lon, max_lat = DEFAULT_SUMBAR_BBOX
    res = 0.001
    width = int(round((max_lon - min_lon) / res))
    height = int(round((max_lat - min_lat) / res))
    transform = from_origin(min_lon, max_lat, res, res)

    y_grad = np.linspace(460.0, 320.0, height, dtype=np.float32)[:, None]
    x_valley = np.abs(np.linspace(-1.0, 1.0, width, dtype=np.float32))[None, :] * 45.0
    elev = (y_grad + x_valley).astype(np.float32)

    with rasterio.open(
        demnas_out,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(elev, 1)

    roads_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "name": "Jalan Raya Padang - Bukittinggi (Koridor Lembah Anai)",
                    "highway": "primary",
                    "ref": "N1",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [100.3350, -0.4900],
                        [100.3382, -0.4845],
                        [100.3400, -0.4810],
                        [100.3419, -0.4782],
                        [100.3432, -0.4761],
                        [100.3445, -0.4740],
                        [100.3468, -0.4702],
                        [100.3490, -0.4660],
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "Jalan Akses Nagari Silaiang Bawah",
                    "highway": "secondary",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [100.3419, -0.4782],
                        [100.3440, -0.4786],
                        [100.3465, -0.4790],
                        [100.3510, -0.4805],
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "Jalan Lingkungan Air Terjun Lembah Anai",
                    "highway": "tertiary",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [100.3388, -0.4762],
                        [100.3408, -0.4771],
                        [100.3419, -0.4782],
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "Sungai Batang Anai (Alur Galodo)",
                    "waterway": "river",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [100.3496, -0.4658],
                        [100.3460, -0.4715],
                        [100.3438, -0.4750],
                        [100.3414, -0.4786],
                        [100.3392, -0.4820],
                        [100.3342, -0.4905],
                    ],
                },
            },
        ],
    }
    osm_out.write_text(json.dumps(roads_geojson, indent=2), encoding="utf-8")
    return demnas_out, osm_out


def fetch_real_copernicus_dem(
    demnas_out: Path = Path("gis_data/demnas/sumbar_corridor_demnas.tif"),
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Download single Copernicus 30m DEM slice for Lembah Anai corridor."""
    min_lon, min_lat, max_lon, max_lat = bbox
    demnas_out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(COPERNICUS_SUMBAR_COG_URL) as src:
        window = from_bounds(min_lon, min_lat, max_lon, max_lat, src.transform)
        data = src.read(window=window)
        out_transform = src.window_transform(window)
        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            height=data.shape[1],
            width=data.shape[2],
            transform=out_transform,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            compress="deflate",
        )
        with rasterio.open(demnas_out, "w", **profile) as dst:
            dst.write(data)
    return demnas_out


def fetch_sumbar_province_dem(
    demnas_out: Path = Path("gis_data/demnas/sumbar_corridor_demnas.tif"),
    bbox: tuple[float, float, float, float] = SUMBAR_PROVINCE_BBOX,
    *,
    local_big_dir: Path | None = Path("data/demnas_BIG"),
    resolution_deg: float = 1.0 / 3600.0,  # ~30m native Copernicus spacing
) -> Path:
    """Build full West Sumatra tiled GeoTIFF DEM from Copernicus 30m COGs + local BIG DEMNAS overlay."""
    min_lon, min_lat, max_lon, max_lat = bbox
    demnas_out.parent.mkdir(parents=True, exist_ok=True)

    width = int(math.ceil((max_lon - min_lon) / resolution_deg))
    height = int(math.ceil((max_lat - min_lat) / resolution_deg))
    dst_transform = from_origin(min_lon, max_lat, resolution_deg, resolution_deg)
    mosaic = np.full((height, width), -9999.0, dtype=np.float32)

    lat_start = math.floor(min_lat)
    lat_end = math.floor(max_lat - 1e-9)
    lon_start = math.floor(min_lon)
    lon_end = math.floor(max_lon - 1e-9)

    tiles_loaded = 0
    gdal_env = rasterio.Env(
        AWS_NO_SIGN_REQUEST="YES",
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_TIMEOUT="20",
        GDAL_HTTP_MAX_RETRY="1",
    )
    with gdal_env:
        for lat_f in range(lat_start, lat_end + 1):
            for lon_f in range(lon_start, lon_end + 1):
                # Skip open Indian Ocean southwest of West Sumatra mainland
                if lon_f == 99 and lat_f <= -2:
                    continue
                url = _copernicus_tile_url(lat_f, lon_f)
                try:
                    with rasterio.open(url) as src:
                        t_min_lon = max(min_lon, float(src.bounds.left))
                        t_min_lat = max(min_lat, float(src.bounds.bottom))
                        t_max_lon = min(max_lon, float(src.bounds.right))
                        t_max_lat = min(max_lat, float(src.bounds.top))
                        if t_min_lon >= t_max_lon or t_min_lat >= t_max_lat:
                            continue
                        src_win = from_bounds(t_min_lon, t_min_lat, t_max_lon, t_max_lat, src.transform)
                        arr = src.read(1, window=src_win).astype(np.float32)
                        src_tr = src.window_transform(src_win)

                        dst_win = from_bounds(t_min_lon, t_min_lat, t_max_lon, t_max_lat, dst_transform)
                        r0 = max(0, int(math.floor(dst_win.row_off)))
                        c0 = max(0, int(math.floor(dst_win.col_off)))
                        r1 = min(height, int(math.ceil(dst_win.row_off + dst_win.height)))
                        c1 = min(width, int(math.ceil(dst_win.col_off + dst_win.width)))
                        sub_h, sub_w = r1 - r0, c1 - c0
                        if sub_h <= 0 or sub_w <= 0:
                            continue
                        sub_tr = rasterio.windows.transform(
                            rasterio.windows.Window(c0, r0, sub_w, sub_h), dst_transform
                        )
                        sub_dst = np.full((sub_h, sub_w), -9999.0, dtype=np.float32)
                        reproject(
                            source=arr,
                            destination=sub_dst,
                            src_transform=src_tr,
                            src_crs=src.crs or "EPSG:4326",
                            src_nodata=src.nodata,
                            dst_transform=sub_tr,
                            dst_crs="EPSG:4326",
                            dst_nodata=-9999.0,
                            resampling=Resampling.bilinear,
                        )
                        valid = (sub_dst > -9000.0) & ~np.isnan(sub_dst)
                        mosaic[r0:r1, c0:c1][valid] = sub_dst[valid]
                        tiles_loaded += 1
                        print(f"  [DEM] Loaded Copernicus COG ({lat_f:+d}, {lon_f:+d})", flush=True)
                except Exception as exc:
                    print(
                        f"  [DEM] Skip tile ({lat_f:+d}, {lon_f:+d}): {exc}",
                        flush=True,
                    )

    if tiles_loaded == 0:
        raise RuntimeError("Gagal mengunduh seluruh tile Copernicus 30m DEM untuk Sumatera Barat.")

    # Fill ocean / remaining nodata cells as 0.0 m MSL so coastal queries remain valid
    mosaic = np.where((mosaic <= -9000.0) | np.isnan(mosaic), 0.0, mosaic).astype(np.float32)

    # Overlay higher-resolution local BIG DEMNAS v1.0 tiles if present in data/demnas_BIG/
    if local_big_dir is not None and local_big_dir.exists():
        big_files = sorted(local_big_dir.glob("*.tif")) + sorted(local_big_dir.glob("*.tiff"))
        for big_tif in big_files:
            try:
                with rasterio.open(big_tif) as src:
                    b = src.bounds
                    t_min_lon = max(min_lon, float(b.left))
                    t_min_lat = max(min_lat, float(b.bottom))
                    t_max_lon = min(max_lon, float(b.right))
                    t_max_lat = min(max_lat, float(b.top))
                    if t_min_lon >= t_max_lon or t_min_lat >= t_max_lat:
                        continue
                    arr = src.read(1).astype(np.float32)
                    dst_win = from_bounds(t_min_lon, t_min_lat, t_max_lon, t_max_lat, dst_transform)
                    r0 = max(0, int(math.floor(dst_win.row_off)))
                    c0 = max(0, int(math.floor(dst_win.col_off)))
                    r1 = min(height, int(math.ceil(dst_win.row_off + dst_win.height)))
                    c1 = min(width, int(math.ceil(dst_win.col_off + dst_win.width)))
                    sub_h, sub_w = r1 - r0, c1 - c0
                    if sub_h <= 0 or sub_w <= 0:
                        continue
                    sub_tr = rasterio.windows.transform(
                        rasterio.windows.Window(c0, r0, sub_w, sub_h), dst_transform
                    )
                    sub_dst = np.full((sub_h, sub_w), -9999.0, dtype=np.float32)
                    reproject(
                        source=arr,
                        destination=sub_dst,
                        src_transform=src.transform,
                        src_crs=src.crs or "EPSG:4326",
                        src_nodata=src.nodata,
                        dst_transform=sub_tr,
                        dst_crs="EPSG:4326",
                        dst_nodata=-9999.0,
                        resampling=Resampling.bilinear,
                    )
                    valid = (sub_dst > -9000.0) & ~np.isnan(sub_dst)
                    mosaic[r0:r1, c0:c1][valid] = sub_dst[valid]
                    print(f"  [DEM] Overlaid local BIG DEMNAS 8m: {big_tif.name}", flush=True)
            except Exception as exc:
                print(f"  [DEM] Warning: skipped local BIG tile {big_tif.name}: {exc}", flush=True)

    # Store as int16-precision float32 or quantized 0.1m int? Keep float32 rounded to 0.5m for high deflate compression!
    mosaic_q = np.round(mosaic * 2.0) / 2.0

    with rasterio.open(
        demnas_out,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=dst_transform,
        nodata=-9999.0,
        tiled=True,
        blockxsize=256,
        blockysize=256,
        compress="deflate",
        predictor=3,
    ) as dst:
        dst.write(mosaic_q, 1)

    return demnas_out


def _query_overpass(query: str, *, timeout: int = 45) -> dict[str, Any]:
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={"User-Agent": "AEROGUARD-GALODO-GIS/2.0"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and "elements" in data:
                return data
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Overpass query failed across all endpoints: {last_err}")


def _overpass_way_to_feature(el: dict[str, Any]) -> tuple[int, dict[str, Any]] | None:
    if el.get("type") != "way":
        return None
    geom_pts = el.get("geometry") or []
    if len(geom_pts) < 2:
        return None
    tags = el.get("tags") or {}
    props: dict[str, str] = {}
    if tags.get("name"):
        props["name"] = str(tags["name"])
    if tags.get("ref"):
        props["ref"] = str(tags["ref"])
    if tags.get("highway"):
        props["highway"] = str(tags["highway"])
        if "name" not in props:
            props["name"] = (
                f"Jalan {props.get('ref')}"
                if props.get("ref")
                else f"Ruas {props['highway'].title()}"
            )
    elif tags.get("waterway"):
        props["waterway"] = str(tags["waterway"])
        if "name" not in props:
            props["name"] = "Alur Sungai / Anak Sungai"
    else:
        return None

    coords = [[round(p["lon"], 5), round(p["lat"], 5)] for p in geom_pts]
    # Remove consecutive duplicate rounded coordinates
    dedup_coords = [coords[0]]
    for pt in coords[1:]:
        if pt != dedup_coords[-1]:
            dedup_coords.append(pt)
    if len(dedup_coords) < 2:
        return None

    return int(el["id"]), {
        "type": "Feature",
        "properties": props,
        "geometry": {
            "type": "LineString",
            "coordinates": dedup_coords,
        },
    }


def fetch_real_osm_corridor(
    osm_out: Path = Path("gis_data/osm/sumbar_roads.geojson"),
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Fetch real OpenStreetMap roads and rivers for a single corridor via Overpass API."""
    min_lon, min_lat, max_lon, max_lat = bbox
    query = (
        f"[out:json][timeout:35];("
        f'way["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|residential|track"]'
        f"({min_lat},{min_lon},{max_lat},{max_lon});"
        f'way["waterway"~"river|stream"]({min_lat},{min_lon},{max_lat},{max_lon});'
        f");out geom;"
    )
    raw_data = _query_overpass(query, timeout=40)
    features = []
    for el in raw_data.get("elements", []):
        parsed = _overpass_way_to_feature(el)
        if parsed is not None:
            features.append(parsed[1])

    osm_out.parent.mkdir(parents=True, exist_ok=True)
    osm_out.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return osm_out


def fetch_sumbar_disaster_osm(
    osm_out: Path = Path("gis_data/osm/sumbar_roads.geojson"),
    province_bbox: tuple[float, float, float, float] = SUMBAR_PROVINCE_BBOX,
) -> Path:
    """Fetch provincial arterial roads & rivers across West Sumatra + local roads in disaster hotspots."""
    by_way_id: dict[int, dict[str, Any]] = {}

    # 1. Provincial evacuation backbone (motorway -> tertiary + major rivers) across entire Sumbar
    p_min_lon, p_min_lat, p_max_lon, p_max_lat = province_bbox
    backbone_query = (
        f"[out:json][timeout:60];("
        f'way["highway"~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link)$"]'
        f"({p_min_lat},{p_min_lon},{p_max_lat},{p_max_lon});"
        f'way["waterway"="river"]({p_min_lat},{p_min_lon},{p_max_lat},{p_max_lon});'
        f");out geom;"
    )
    print("  [OSM] Fetching West Sumatra provincial backbone (arterial roads + rivers)...")
    backbone_data = _query_overpass(backbone_query, timeout=75)
    for el in backbone_data.get("elements", []):
        parsed = _overpass_way_to_feature(el)
        if parsed is not None:
            by_way_id[parsed[0]] = parsed[1]
    print(f"  [OSM] Provincial backbone loaded: {len(by_way_id)} ways")

    # 2. Local unclassified roads & tributary streams inside each disaster hotspot cluster
    for spot in SUMBAR_DISASTER_HOTSPOTS:
        s_min_lon, s_min_lat, s_max_lon, s_max_lat = spot["bbox"]
        q = (
            f"[out:json][timeout:45];("
            f'way["highway"~"^(unclassified|living_street)$"]({s_min_lat},{s_min_lon},{s_max_lat},{s_max_lon});'
            f'way["highway"="residential"]["name"]({s_min_lat},{s_min_lon},{s_max_lat},{s_max_lon});'
            f'way["waterway"="stream"]["name"]({s_min_lat},{s_min_lon},{s_max_lat},{s_max_lon});'
            f");out geom;"
        )
        try:
            time.sleep(1.2)  # Polite pacing for public Overpass servers
            spot_data = _query_overpass(q, timeout=50)
            before = len(by_way_id)
            for el in spot_data.get("elements", []):
                parsed = _overpass_way_to_feature(el)
                if parsed is not None:
                    by_way_id[parsed[0]] = parsed[1]
            added = len(by_way_id) - before
            print(f"  [OSM] Hotspot '{spot['id']}': +{added} local ways")
        except Exception as exc:
            print(f"  [OSM] Warning: hotspot '{spot['id']}' partial skip: {exc}")

    features = list(by_way_id.values())
    osm_out.parent.mkdir(parents=True, exist_ok=True)
    osm_out.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"  [OSM] Saved {len(features)} total road/river ways to {osm_out}")
    return osm_out


def build_offline_pmtiles(
    osm_path: Path = Path("gis_data/osm/sumbar_roads.geojson"),
    pmtiles_out: Path = Path("gis_data/tiles/sumbar_offline.pmtiles"),
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
    min_zoom: int = 9,
    max_zoom: int = 13,
    *,
    fetch_overpass_buildings: bool = False,
) -> Path:
    """Build a fast STRtree-indexed offline MVT PMTiles v3 archive for West Sumatra."""
    import mapbox_vector_tile
    import mercantile
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import write as pmtiles_write
    from pyproj import Transformer
    from shapely import STRtree
    from shapely.geometry import LineString, Polygon, box, shape
    from shapely.ops import transform as shapely_transform

    if not osm_path.exists():
        raise FileNotFoundError(f"OSM GeoJSON not found at {osm_path}")

    min_lon, min_lat, max_lon, max_lat = bbox
    raw = json.loads(osm_path.read_text(encoding="utf-8"))
    to_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform

    roads_geoms: list[Any] = []
    roads_props: list[dict[str, str]] = []
    water_geoms: list[Any] = []
    water_props: list[dict[str, str]] = []
    bldg_geoms: list[Any] = []
    bldg_props: list[dict[str, str]] = []

    for feat in raw.get("features", []):
        props = feat.get("properties") or {}
        geom_dict = feat.get("geometry")
        if not geom_dict:
            continue
        geom = shape(geom_dict)
        if geom.is_empty:
            continue
        geom_m = shapely_transform(to_3857, geom)
        clean_props = {str(k): str(v) for k, v in props.items() if v is not None}

        if props.get("highway"):
            roads_geoms.append(geom_m)
            roads_props.append(clean_props)
        elif props.get("waterway"):
            buf_m = 12.0 if props.get("waterway") == "river" else 4.0
            water_geoms.append(geom_m.buffer(buf_m))
            water_props.append(clean_props)
        elif props.get("natural") == "water":
            if isinstance(geom_m, LineString) and geom_m.is_ring:
                geom_m = Polygon(geom_m)
            water_geoms.append(geom_m)
            water_props.append(clean_props)
        elif props.get("building"):
            if isinstance(geom_m, LineString) and geom_m.is_ring:
                geom_m = Polygon(geom_m)
            bldg_geoms.append(geom_m)
            bldg_props.append(clean_props)

    if fetch_overpass_buildings:
        try:
            q = (
                f"[out:json][timeout:25];("
                f'way["building"]({min_lat},{min_lon},{max_lat},{max_lon});'
                f'way["natural"="water"]({min_lat},{min_lon},{max_lat},{max_lon});'
                f");out geom;"
            )
            overpass_data = _query_overpass(q, timeout=30)
            for el in overpass_data.get("elements", []):
                pts = el.get("geometry") or []
                if len(pts) < 4:
                    continue
                coords = [(p["lon"], p["lat"]) for p in pts]
                if coords[0] != coords[-1]:
                    coords.append(coords[0])
                poly_m = shapely_transform(to_3857, Polygon(coords))
                if not poly_m.is_valid:
                    poly_m = poly_m.buffer(0)
                if poly_m.is_empty:
                    continue
                tags = el.get("tags") or {}
                if tags.get("building"):
                    bldg_geoms.append(poly_m)
                    bldg_props.append({"building": str(tags["building"])})
                else:
                    water_geoms.append(poly_m)
                    water_props.append({"water": "yes"})
        except Exception:
            pass

    layers_indexed: list[tuple[str, STRtree | None, list[Any], list[dict[str, str]]]] = [
        ("water", STRtree(water_geoms) if water_geoms else None, water_geoms, water_props),
        ("buildings", STRtree(bldg_geoms) if bldg_geoms else None, bldg_geoms, bldg_props),
        ("roads", STRtree(roads_geoms) if roads_geoms else None, roads_geoms, roads_props),
    ]

    pmtiles_out.parent.mkdir(parents=True, exist_ok=True)
    tile_items: list[tuple[int, bytes]] = []

    for z in range(min_zoom, max_zoom + 1):
        # Simplify geometry gently at low zooms to keep tile payloads tiny & crisp
        simplify_tol = 40.0 if z <= 9 else (18.0 if z <= 11 else 0.0)
        for tile in mercantile.tiles(min_lon, min_lat, max_lon, max_lat, [z]):
            b = mercantile.xy_bounds(tile)
            tile_box = box(b.left, b.bottom, b.right, b.top).buffer(64.0)

            layer_list = []
            for layer_name, tree, geoms, props_list in layers_indexed:
                if tree is None:
                    continue
                hit_indices = tree.query(tile_box, predicate="intersects")
                if len(hit_indices) == 0:
                    continue
                feats_in_tile = []
                for idx_raw in hit_indices:
                    idx = int(idx_raw)
                    p = props_list[idx]
                    # Skip residential/unclassified minor streets at z <= 10 for clean overview
                    if z <= 10 and layer_name == "roads" and p.get("highway") in (
                        "residential",
                        "unclassified",
                        "living_street",
                        "track",
                    ):
                        continue
                    clipped = geoms[idx].intersection(tile_box)
                    if clipped.is_empty:
                        continue
                    if simplify_tol > 0.0:
                        clipped = clipped.simplify(simplify_tol, preserve_topology=True)
                        if clipped.is_empty:
                            continue
                    feats_in_tile.append({"geometry": clipped, "properties": p})
                if feats_in_tile:
                    layer_list.append({"name": layer_name, "features": feats_in_tile})

            if not layer_list:
                continue

            mvt_bytes = mapbox_vector_tile.encode(
                layer_list,
                default_options={
                    "quantize_bounds": (b.left, b.bottom, b.right, b.top),
                    "extents": 4096,
                },
            )
            tile_id = zxy_to_tileid(tile.z, tile.x, tile.y)
            tile_items.append((tile_id, gzip.compress(mvt_bytes, mtime=0)))

    tile_items.sort(key=lambda item: item[0])

    center_lon = (min_lon + max_lon) / 2.0
    center_lat = (min_lat + max_lat) / 2.0
    header = {
        "version": 3,
        "clustered": True,
        "internal_compression": Compression.GZIP,
        "tile_compression": Compression.GZIP,
        "tile_type": TileType.MVT,
        "min_zoom": min_zoom,
        "max_zoom": max_zoom,
        "min_lon_e7": int(round(min_lon * 1e7)),
        "min_lat_e7": int(round(min_lat * 1e7)),
        "max_lon_e7": int(round(max_lon * 1e7)),
        "max_lat_e7": int(round(max_lat * 1e7)),
        "center_zoom": min(11, max_zoom),
        "center_lon_e7": int(round(center_lon * 1e7)),
        "center_lat_e7": int(round(center_lat * 1e7)),
    }
    metadata = {
        "name": "AEROGUARD-GALODO Sumatera Barat Offline Vector Tiles",
        "format": "pbf",
        "vector_layers": [
            {"id": "water", "minzoom": min_zoom, "maxzoom": max_zoom},
            {"id": "buildings", "minzoom": min_zoom, "maxzoom": max_zoom},
            {"id": "roads", "minzoom": min_zoom, "maxzoom": max_zoom},
        ],
    }

    with pmtiles_write(str(pmtiles_out)) as writer:
        for tid, data in tile_items:
            writer.write_tile(tid, data)
        writer.finalize(header, metadata)

    print(f"  [PMTiles] Built {len(tile_items)} vector tiles (z={min_zoom}..{max_zoom}) -> {pmtiles_out}")
    return pmtiles_out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare offline West Sumatra DEMNAS & OSM spatial datasets."
    )
    parser.add_argument(
        "--generate-demo",
        action="store_true",
        help="Generate lightweight offline Lembah Anai demo DEMNAS + OSM files for local testing.",
    )
    parser.add_argument(
        "--fetch-real",
        action="store_true",
        help="Fetch real Copernicus 30m DEM & OpenStreetMap roads/rivers for Koridor Lembah Anai.",
    )
    parser.add_argument(
        "--fetch-sumbar-all",
        action="store_true",
        help="Fetch & build full West Sumatra disaster-prone DEM (Copernicus 30m + local BIG 8m overlay), OSM roads/rivers, and offline PMTiles.",
    )
    parser.add_argument(
        "--build-pmtiles",
        action="store_true",
        help="Compile local OSM GeoJSON into offline PMTiles archive.",
    )
    parser.add_argument(
        "--clip-demnas",
        type=Path,
        default=None,
        help="Source BIG DEMNAS .tif (or folder of .tif tiles) to normalize/clip.",
    )
    parser.add_argument(
        "--full-extent",
        action="store_true",
        help="Keep full extent of source BIG DEMNAS tile(s) instead of clipping to default corridor.",
    )
    parser.add_argument(
        "--big-dir",
        type=Path,
        default=Path("data/demnas_BIG"),
        help="Optional local BIG DEMNAS folder to overlay on top of Copernicus 30m province mosaic.",
    )
    parser.add_argument(
        "--demnas-out",
        type=Path,
        default=Path("gis_data/demnas/sumbar_corridor_demnas.tif"),
    )
    parser.add_argument(
        "--osm-out",
        type=Path,
        default=Path("gis_data/osm/sumbar_roads.geojson"),
    )
    parser.add_argument(
        "--pmtiles-out",
        type=Path,
        default=Path("gis_data/tiles/sumbar_offline.pmtiles"),
    )
    args = parser.parse_args()

    if args.fetch_sumbar_all:
        print("=== AEROGUARD-GALODO: Building Full West Sumatra Disaster GIS Package ===")
        dem = fetch_sumbar_province_dem(
            args.demnas_out,
            bbox=SUMBAR_PROVINCE_BBOX,
            local_big_dir=args.big_dir,
        )
        print(f"Saved West Sumatra DEM: {dem}")
        osm = fetch_sumbar_disaster_osm(args.osm_out, province_bbox=SUMBAR_PROVINCE_BBOX)
        print(f"Saved West Sumatra OSM: {osm}")
        pmt = build_offline_pmtiles(
            args.osm_out,
            args.pmtiles_out,
            bbox=SUMBAR_PROVINCE_BBOX,
            min_zoom=8,
            max_zoom=13,
            fetch_overpass_buildings=False,
        )
        print(f"Saved West Sumatra PMTiles: {pmt}")
    elif args.fetch_real:
        dem = fetch_real_copernicus_dem(args.demnas_out)
        print(f"Fetched real Copernicus 30m DEM: {dem}")
        osm = fetch_real_osm_corridor(args.osm_out)
        print(f"Fetched real OSM corridor GeoJSON: {osm}")
        pmt = build_offline_pmtiles(
            args.osm_out,
            args.pmtiles_out,
            bbox=DEFAULT_SUMBAR_BBOX,
            min_zoom=11,
            max_zoom=15,
            fetch_overpass_buildings=True,
        )
        print(f"Built offline PMTiles archive: {pmt}")
    elif args.build_pmtiles:
        pmt = build_offline_pmtiles(args.osm_out, args.pmtiles_out)
        print(f"Built offline PMTiles archive: {pmt}")
    elif args.generate_demo:
        dem, osm = generate_demo_lembah_anai_gis(args.demnas_out, args.osm_out)
        print(f"Generated demo DEMNAS: {dem}")
        print(f"Generated demo OSM:    {osm}")
    elif args.clip_demnas:
        clip_bbox = None if args.full_extent else DEFAULT_SUMBAR_BBOX
        out = clip_demnas_raster(args.clip_demnas, args.demnas_out, bbox=clip_bbox)
        print(f"Processed BIG DEMNAS saved to: {out}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
