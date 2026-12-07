"""Utility to clip West Sumatra DEMNAS GeoTIFF & OSM roads, or generate offline Lembah Anai demo GIS data."""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import from_bounds

# Default bounding box: Koridor Lembah Anai - Padang Panjang (min_lon, min_lat, max_lon, max_lat)
DEFAULT_SUMBAR_BBOX = (100.28, -0.55, 100.44, -0.42)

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


def clip_demnas_raster(
    src_tif: Path,
    dst_tif: Path,
    bbox: tuple[float, float, float, float] | None = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Clip (or normalize/mosaic) downloaded BIG DEMNAS GeoTIFF(s) into a WGS84 EPSG:4326 raster.

    Handles official BIG DEMNAS v1.0 quirks (missing embedded CRS tag) and clamps bbox safely
    within source raster bounds. If `src_tif` is a directory, merges all `*.tif` tiles inside.
    """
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

    # Realistic Lembah Anai valley elevation gradient (~320m south to ~460m north)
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
    """Download real open-source Copernicus 30m DEM slice for West Sumatra corridor."""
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
            compress="deflate",
        )
        with rasterio.open(demnas_out, "w", **profile) as dst:
            dst.write(data)
    return demnas_out


def fetch_real_osm_corridor(
    osm_out: Path = Path("gis_data/osm/sumbar_roads.geojson"),
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Fetch real OpenStreetMap roads and rivers for Lembah Anai via Overpass API."""
    min_lon, min_lat, max_lon, max_lat = bbox
    query = (
        f"[out:json][timeout:30];("
        f'way["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|residential|track"]'
        f"({min_lat},{min_lon},{max_lat},{max_lon});"
        f'way["waterway"~"river|stream"]({min_lat},{min_lon},{max_lat},{max_lon});'
        f");out geom;"
    )
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")

    raw_data: dict | None = None
    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={"User-Agent": "AEROGUARD-GALODO-GIS/1.0"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw_data = json.loads(resp.read().decode("utf-8"))
            if raw_data and raw_data.get("elements"):
                break
        except Exception as exc:
            last_err = exc
            continue

    if not raw_data or not raw_data.get("elements"):
        raise RuntimeError(f"Failed to fetch Overpass OSM corridor: {last_err}")

    features = []
    for el in raw_data["elements"]:
        if el.get("type") != "way":
            continue
        geom_pts = el.get("geometry") or []
        if len(geom_pts) < 2:
            continue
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

        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[round(p["lon"], 7), round(p["lat"], 7)] for p in geom_pts],
                },
            }
        )

    osm_out.parent.mkdir(parents=True, exist_ok=True)
    osm_out.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    return osm_out


def build_offline_pmtiles(
    osm_path: Path = Path("gis_data/osm/sumbar_roads.geojson"),
    pmtiles_out: Path = Path("gis_data/tiles/sumbar_offline.pmtiles"),
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
    min_zoom: int = 11,
    max_zoom: int = 15,
) -> Path:
    """Build a standard offline MVT PMTiles v3 archive for Koridor Lembah Anai."""
    import gzip
    import mapbox_vector_tile
    import mercantile
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import write as pmtiles_write
    from pyproj import Transformer
    from shapely.geometry import LineString, Polygon, box, shape
    from shapely.ops import transform as shapely_transform

    if not osm_path.exists():
        raise FileNotFoundError(f"OSM GeoJSON not found at {osm_path}")

    min_lon, min_lat, max_lon, max_lat = bbox
    raw = json.loads(osm_path.read_text(encoding="utf-8"))
    to_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform

    roads_3857: list[tuple[object, dict[str, str]]] = []
    water_3857: list[tuple[object, dict[str, str]]] = []
    buildings_3857: list[tuple[object, dict[str, str]]] = []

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
            roads_3857.append((geom_m, clean_props))
        elif props.get("waterway"):
            # Buffer rivers/streams into fillable water polygons for crisp vector rendering
            buf_m = 8.0 if props.get("waterway") == "river" else 3.0
            water_3857.append((geom_m.buffer(buf_m), clean_props))
        elif props.get("natural") == "water":
            if isinstance(geom_m, LineString) and geom_m.is_ring:
                geom_m = Polygon(geom_m)
            water_3857.append((geom_m, clean_props))
        elif props.get("building"):
            if isinstance(geom_m, LineString) and geom_m.is_ring:
                geom_m = Polygon(geom_m)
            buildings_3857.append((geom_m, clean_props))

    # Optionally enrich with OSM buildings & water bodies if Overpass is reachable
    try:
        q = (
            f"[out:json][timeout:25];("
            f'way["building"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f'way["natural"="water"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f'way["waterway"="riverbank"]({min_lat},{min_lon},{max_lat},{max_lon});'
            f");out geom;"
        )
        payload = urllib.parse.urlencode({"data": q}).encode("utf-8")
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                req = urllib.request.Request(
                    endpoint,
                    data=payload,
                    headers={"User-Agent": "AEROGUARD-GALODO-PMTiles/1.0"},
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    overpass_data = json.loads(resp.read().decode("utf-8"))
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
                        buildings_3857.append((poly_m, {"building": str(tags["building"])}))
                    else:
                        water_3857.append((poly_m, {"water": "yes"}))
                break
            except Exception:
                continue
    except Exception:
        pass

    pmtiles_out.parent.mkdir(parents=True, exist_ok=True)
    tile_items: list[tuple[int, bytes]] = []

    for z in range(min_zoom, max_zoom + 1):
        for tile in mercantile.tiles(min_lon, min_lat, max_lon, max_lat, [z]):
            b = mercantile.xy_bounds(tile)
            tile_box = box(b.left, b.bottom, b.right, b.top).buffer(64.0)

            layer_list = []
            for layer_name, items in (
                ("water", water_3857),
                ("buildings", buildings_3857),
                ("roads", roads_3857),
            ):
                feats_in_tile = []
                for geom_m, props in items:
                    if not geom_m.intersects(tile_box):
                        continue
                    clipped = geom_m.intersection(tile_box)
                    if clipped.is_empty:
                        continue
                    feats_in_tile.append({"geometry": clipped, "properties": props})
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
        "center_zoom": min(14, max_zoom),
        "center_lon_e7": int(round(center_lon * 1e7)),
        "center_lat_e7": int(round(center_lat * 1e7)),
    }
    metadata = {
        "name": "AEROGUARD-GALODO Sumbar Offline Vector Tiles",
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
        "--build-pmtiles",
        action="store_true",
        help="Compile local OSM GeoJSON (+ buildings/water) into offline PMTiles archive.",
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

    if args.fetch_real:
        dem = fetch_real_copernicus_dem(args.demnas_out)
        print(f"Fetched real Copernicus 30m DEM: {dem}")
        osm = fetch_real_osm_corridor(args.osm_out)
        print(f"Fetched real OSM corridor GeoJSON: {osm}")
        pmt = build_offline_pmtiles(args.osm_out, args.pmtiles_out)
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
