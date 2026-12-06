"""Utility to clip West Sumatra DEMNAS GeoTIFF & OSM roads, or generate offline Lembah Anai demo GIS data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import from_bounds

# Default bounding box: Koridor Lembah Anai - Padang Panjang (min_lon, min_lat, max_lon, max_lat)
DEFAULT_SUMBAR_BBOX = (100.28, -0.55, 100.44, -0.42)


def clip_demnas_raster(
    src_tif: Path,
    dst_tif: Path,
    bbox: tuple[float, float, float, float] = DEFAULT_SUMBAR_BBOX,
) -> Path:
    """Clip a downloaded BIG DEMNAS GeoTIFF to the study corridor bounding box."""
    min_lon, min_lat, max_lon, max_lat = bbox
    dst_tif.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(src_tif) as src:
        window = from_bounds(min_lon, min_lat, max_lon, max_lat, src.transform)
        data = src.read(window=window)
        out_transform = src.window_transform(window)
        profile = src.profile.copy()
        profile.update(
            height=data.shape[1],
            width=data.shape[2],
            transform=out_transform,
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
                        [100.3400, -0.4810],
                        [100.3419, -0.4782],
                        [100.3445, -0.4740],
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
                        [100.3465, -0.4790],
                        [100.3510, -0.4805],
                    ],
                },
            },
        ],
    }
    osm_out.write_text(json.dumps(roads_geojson, indent=2), encoding="utf-8")
    return demnas_out, osm_out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare offline West Sumatra DEMNAS & OSM spatial datasets."
    )
    parser.add_argument(
        "--generate-demo",
        action="store_true",
        help="Generate lightweight offline Lembah Anai demo DEMNAS + OSM files for local testing.",
    )
    parser.add_argument("--clip-demnas", type=Path, default=None, help="Source BIG DEMNAS .tif to clip.")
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
    args = parser.parse_args()

    if args.generate_demo:
        dem, osm = generate_demo_lembah_anai_gis(args.demnas_out, args.osm_out)
        print(f"Generated demo DEMNAS: {dem}")
        print(f"Generated demo OSM:    {osm}")
    elif args.clip_demnas:
        out = clip_demnas_raster(args.clip_demnas, args.demnas_out)
        print(f"Clipped DEMNAS saved to: {out}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
