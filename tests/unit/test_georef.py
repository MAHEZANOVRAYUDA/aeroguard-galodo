"""Unit tests for Task 4: Direct Georeferencing (DEMNAS + UTM 47S -> GeoJSON) & OSM Road Overlay."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from edge.adapters.demnas_raster import DemnasRasterAdapter
from edge.adapters.osm_roads import OsmRoadNetworkAdapter
from edge.domain.entities import HazardClass
from edge.domain.georef import (
    build_feature_collection,
    compute_polygon_metrics_utm47s,
    estimate_scale_uncertainty_pct,
    mask_to_hazard_polygons,
    pixel_to_wgs84,
    project_pixel_ring_to_wgs84,
    resolve_agl_altitude,
)

# Nominal DJI Mini 4 Pro 1080p camera matrix (fx=fy=1420, cx=960, cy=540)
NOMINAL_K = np.array(
    [
        [1420.0, 0.0, 960.0],
        [0.0, 1420.0, 540.0],
        [0.0, 0.0, 1.0],
    ],
    dtype=np.float64,
)

LEMBAH_ANAI_LAT = -0.478215
LEMBAH_ANAI_LON = 100.341892


def _write_test_demnas_geotiff(path: Path, elevation_m: float = 342.5) -> Path:
    """Create a small single-band WGS84 GeoTIFF covering Lembah Anai."""
    width, height = 40, 40
    # Top-left corner covering lon [100.32, 100.36], lat [-0.46, -0.50]
    transform = from_origin(100.32, -0.46, 0.001, 0.001)
    data = np.full((1, height, width), elevation_m, dtype=np.float32)

    with rasterio.open(
        path,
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
        dst.write(data)
    return path


def _write_test_osm_roads_geojson(path: Path) -> Path:
    """Create a minimal OSM road GeoJSON crossing Lembah Anai center."""
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "name": "Jalan Raya Padang - Bukittinggi",
                    "highway": "primary",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [100.3410, -0.478215],
                        [100.3430, -0.478215],
                    ],
                },
            }
        ],
    }
    path.write_text(json.dumps(geojson), encoding="utf-8")
    return path


class TestDirectGeorefMetrology:
    def test_synthetic_4x4m_target_at_70m_agl_has_under_1pct_area_error(self) -> None:
        # At H_AGL = 70m and fx = fy = 1420 px -> GSD = 70 / 1420 m/px
        # A 4m x 4m square spans exactly 4.0 / GSD = 81.142857 pixels on each side.
        alt_agl = 70.0
        gsd = alt_agl / 1420.0
        side_px = 4.0 / gsd
        half = side_px / 2.0

        pixel_ring = [
            (960.0 - half, 540.0 - half),
            (960.0 + half, 540.0 - half),
            (960.0 + half, 540.0 + half),
            (960.0 - half, 540.0 + half),
        ]

        projected = project_pixel_ring_to_wgs84(
            pixel_ring=pixel_ring,
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=alt_agl,
            heading_deg=35.0,
            camera_matrix=NOMINAL_K,
        )

        # Area error must be < 1% of true 16.0 m²
        rel_error = abs(projected.area_m2 - 16.0) / 16.0
        assert rel_error < 0.01, f"Area error {rel_error:.4%} exceeded 1% (got {projected.area_m2:.4f} m²)"
        # Centroid must land right at Lembah Anai center
        assert projected.centroid_lat == pytest.approx(LEMBAH_ANAI_LAT, abs=1e-5)
        assert projected.centroid_lon == pytest.approx(LEMBAH_ANAI_LON, abs=1e-5)

    def test_heading_rotation_maps_top_of_frame_to_compass_heading(self) -> None:
        # Pixel above optical center (u=cx, v=cy-100) is forward along drone heading
        lat_n, lon_n = pixel_to_wgs84(
            u=960.0,
            v=440.0,
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=0.0,  # Facing North
            camera_matrix=NOMINAL_K,
        )
        assert lat_n > LEMBAH_ANAI_LAT
        assert lon_n == pytest.approx(LEMBAH_ANAI_LON, abs=1e-5)

        lat_e, lon_e = pixel_to_wgs84(
            u=960.0,
            v=440.0,
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=90.0,  # Facing East
            camera_matrix=NOMINAL_K,
        )
        assert lon_e > LEMBAH_ANAI_LON
        assert lat_e == pytest.approx(LEMBAH_ANAI_LAT, abs=1e-5)


class TestDemnasAndAglResolution:
    def test_demnas_adapter_reads_elevation_and_computes_agl_with_priority(
        self, tmp_path: Path
    ) -> None:
        tif_path = _write_test_demnas_geotiff(tmp_path / "sumbar_demnas.tif", elevation_m=342.5)
        dem = DemnasRasterAdapter(tif_path)

        elev = dem.get_elevation_m(LEMBAH_ANAI_LAT, LEMBAH_ANAI_LON)
        assert elev == pytest.approx(342.5, abs=0.1)

        alt_agl, source = resolve_agl_altitude(
            abs_alt=412.5,
            rel_alt=68.0,
            lat=LEMBAH_ANAI_LAT,
            lon=LEMBAH_ANAI_LON,
            dem_port=dem,
        )
        assert alt_agl == pytest.approx(70.0, abs=0.1)
        assert source == "demnas_big"

    def test_falls_back_gracefully_to_srt_rel_alt_when_out_of_bounds_or_missing(
        self, tmp_path: Path
    ) -> None:
        tif_path = _write_test_demnas_geotiff(tmp_path / "sumbar_demnas.tif", elevation_m=342.5)
        dem = DemnasRasterAdapter(tif_path)

        # Far outside raster bounds (Jakarta) -> falls back to srt_rel_alt
        alt_agl, source = resolve_agl_altitude(
            abs_alt=412.5,
            rel_alt=68.0,
            lat=-6.2,
            lon=106.8,
            dem_port=dem,
        )
        assert alt_agl == pytest.approx(68.0)
        assert source == "srt_rel_alt"

        # Missing DEMNAS file -> never crashes, falls back cleanly
        missing_dem = DemnasRasterAdapter(tmp_path / "nonexistent.tif")
        alt_agl2, source2 = resolve_agl_altitude(
            abs_alt=412.5,
            rel_alt=71.2,
            lat=LEMBAH_ANAI_LAT,
            lon=LEMBAH_ANAI_LON,
            dem_port=missing_dem,
        )
        assert alt_agl2 == pytest.approx(71.2)
        assert source2 == "srt_rel_alt"

    def test_sanity_guard_falls_back_to_rel_alt_when_dem_datum_mismatch_causes_tiny_agl(
        self, tmp_path: Path
    ) -> None:
        # Simulate datum mismatch where abs_alt=412.5 and DEM=407.2 -> raw AGL=5.3m vs rel_alt=70.0m
        tif_path = _write_test_demnas_geotiff(tmp_path / "sumbar_demnas_high.tif", elevation_m=407.2)
        dem = DemnasRasterAdapter(tif_path)

        alt_agl, source = resolve_agl_altitude(
            abs_alt=412.5,
            rel_alt=70.0,
            lat=LEMBAH_ANAI_LAT,
            lon=LEMBAH_ANAI_LON,
            dem_port=dem,
        )
        assert alt_agl == pytest.approx(70.0)
        assert source == "srt_rel_alt_sanity_fallback"

    def test_deduplicated_area_prevents_double_counting_overlapping_polygons(self) -> None:
        from edge.domain.georef import compute_deduplicated_area_m2

        # Two identical 4x4m rings -> union area must be ~16 m², NOT 32 m²
        gsd = 70.0 / 1420.0
        half = (4.0 / gsd) / 2.0
        ring = project_pixel_ring_to_wgs84(
            pixel_ring=[
                (960.0 - half, 540.0 - half),
                (960.0 + half, 540.0 - half),
                (960.0 + half, 540.0 + half),
                (960.0 - half, 540.0 + half),
            ],
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=0.0,
            camera_matrix=NOMINAL_K,
        ).ring_wgs84

        dedup_area = compute_deduplicated_area_m2([ring, ring, ring])
        assert dedup_area == pytest.approx(16.0, rel=0.02)

    def test_consolidate_hazard_polygons_merges_overlapping_same_class_and_status(self) -> None:
        from edge.domain.entities import HazardPolygon
        from edge.domain.georef import consolidate_hazard_polygons

        gsd = 70.0 / 1420.0
        half = (4.0 / gsd) / 2.0
        ring1 = project_pixel_ring_to_wgs84(
            pixel_ring=[
                (960.0 - half, 540.0 - half),
                (960.0 + half, 540.0 - half),
                (960.0 + half, 540.0 + half),
                (960.0 - half, 540.0 + half),
            ],
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=0.0,
            camera_matrix=NOMINAL_K,
        )
        ring2 = project_pixel_ring_to_wgs84(
            pixel_ring=[
                (970.0 - half, 540.0 - half),
                (970.0 + half, 540.0 - half),
                (970.0 + half, 540.0 + half),
                (970.0 - half, 540.0 + half),
            ],
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=0.0,
            camera_matrix=NOMINAL_K,
        )

        p1 = HazardPolygon(
            poly_id="POLY-1",
            mission_id="MSN-1",
            frame_id="FRM-1",
            hazard_class="flood_galodo",
            confidence_cal=0.80,
            area_m2=round(ring1.area_m2, 2),
            centroid_lat=ring1.centroid_lat,
            centroid_lon=ring1.centroid_lon,
            geojson_text=json.dumps({"type": "Polygon", "coordinates": [ring1.ring_wgs84]}),
            intersects_road=True,
            road_name="Jalan Raya Lembah Anai",
            review_status="pending",
        )
        p2 = HazardPolygon(
            poly_id="POLY-2",
            mission_id="MSN-1",
            frame_id="FRM-2",
            hazard_class="flood_galodo",
            confidence_cal=0.90,
            area_m2=round(ring2.area_m2, 2),
            centroid_lat=ring2.centroid_lat,
            centroid_lon=ring2.centroid_lon,
            geojson_text=json.dumps({"type": "Polygon", "coordinates": [ring2.ring_wgs84]}),
            intersects_road=False,
            road_name=None,
            review_status="pending",
        )

        zones = consolidate_hazard_polygons([p1, p2])
        assert len(zones) == 1
        z = zones[0]
        assert z.source_count == 2
        assert set(z.member_poly_ids) == {"POLY-1", "POLY-2"}
        assert z.intersects_road is True
        assert z.road_name == "Jalan Raya Lembah Anai"
        assert 15.5 < z.area_m2 < 20.0


class TestOsmRoadIntersectionAndGeoJson:
    def test_mask_to_polygons_flags_intersecting_osm_road_and_builds_valid_geojson(
        self, tmp_path: Path
    ) -> None:
        roads_path = _write_test_osm_roads_geojson(tmp_path / "sumbar_roads.geojson")
        road_port = OsmRoadNetworkAdapter(roads_path)

        # Build a 1080p segmentation mask with:
        # 1) A flood_galodo blob crossing the center (intersects road at lat=-0.478215)
        # 2) A landslide_scar blob far North-East of the road (does NOT intersect road)
        mask = np.zeros((1080, 1920), dtype=np.uint8)
        conf = np.full((1080, 1920), 0.87, dtype=np.float32)

        mask[480:600, 900:1020] = int(HazardClass.FLOOD_GALODO)
        mask[50:170, 1400:1520] = int(HazardClass.LANDSLIDE_SCAR)
        conf[50:170, 1400:1520] = 0.92

        polygons = mask_to_hazard_polygons(
            class_mask=mask,
            confidence_map=conf,
            frame_id="FRM-0042",
            center_lat=LEMBAH_ANAI_LAT,
            center_lon=LEMBAH_ANAI_LON,
            alt_agl=70.0,
            heading_deg=0.0,
            camera_matrix=NOMINAL_K,
            road_port=road_port,
            min_area_m2=1.0,
        )

        assert len(polygons) == 2
        by_class = {p.hazard_class: p for p in polygons}

        flood = by_class["flood_galodo"]
        assert flood.intersects_road is True
        assert flood.road_name == "Jalan Raya Padang - Bukittinggi"
        assert flood.confidence_cal == pytest.approx(0.87, abs=0.01)
        assert flood.area_m2 > 20.0

        landslide = by_class["landslide_scar"]
        assert landslide.intersects_road is False
        assert landslide.road_name is None
        assert landslide.confidence_cal == pytest.approx(0.92, abs=0.01)

        fc = build_feature_collection(
            polygons=polygons,
            mission_id="MSN-20260812-001",
            location="Koridor Lembah Anai, Sumatera Barat",
            inference_backend="onnx-cpu",
            model_version="galodo-seg-v1",
        )

        assert fc["type"] == "FeatureCollection"
        assert fc["metadata"]["mission_id"] == "MSN-20260812-001"
        assert "Verifikasi Operator" in fc["metadata"]["disclaimer"]
        assert len(fc["features"]) == 2
        first_feat = fc["features"][0]
        assert first_feat["type"] == "Feature"
        assert first_feat["geometry"]["type"] == "Polygon"
        assert "hazard_class" in first_feat["properties"]
        assert "area_m2" in first_feat["properties"]
        assert "intersects_road" in first_feat["properties"]

    def test_osm_road_adapter_prioritizes_trunk_over_residential_and_ignores_footway(
        self, tmp_path: Path
    ) -> None:
        roads_file = tmp_path / "priority_roads.geojson"
        roads_file.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"highway": "footway", "name": "Setapak Sawah"},
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [LEMBAH_ANAI_LON - 0.001, LEMBAH_ANAI_LAT],
                                    [LEMBAH_ANAI_LON + 0.001, LEMBAH_ANAI_LAT],
                                ],
                            },
                        },
                        {
                            "type": "Feature",
                            "properties": {"highway": "residential", "name": "Gang Kecil"},
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [LEMBAH_ANAI_LON - 0.001, LEMBAH_ANAI_LAT],
                                    [LEMBAH_ANAI_LON + 0.001, LEMBAH_ANAI_LAT],
                                ],
                            },
                        },
                        {
                            "type": "Feature",
                            "properties": {
                                "highway": "trunk",
                                "name": "Jl. Lintas Padang - Bukittinggi",
                            },
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [LEMBAH_ANAI_LON - 0.001, LEMBAH_ANAI_LAT],
                                    [LEMBAH_ANAI_LON + 0.001, LEMBAH_ANAI_LAT],
                                ],
                            },
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        adapter = OsmRoadNetworkAdapter(roads_file)
        ring = [
            (LEMBAH_ANAI_LON - 0.0001, LEMBAH_ANAI_LAT - 0.0001),
            (LEMBAH_ANAI_LON + 0.0001, LEMBAH_ANAI_LAT - 0.0001),
            (LEMBAH_ANAI_LON + 0.0001, LEMBAH_ANAI_LAT + 0.0001),
            (LEMBAH_ANAI_LON - 0.0001, LEMBAH_ANAI_LAT + 0.0001),
            (LEMBAH_ANAI_LON - 0.0001, LEMBAH_ANAI_LAT - 0.0001),
        ]
        hit, name = adapter.find_intersecting_road(ring)
        assert hit is True
        assert name == "Jl. Lintas Padang - Bukittinggi"

    def test_scale_uncertainty_and_utm47s_polygon_metrics(self) -> None:
        assert estimate_scale_uncertainty_pct(100.0, alt_source="demnas_big") == pytest.approx(5.0)
        assert estimate_scale_uncertainty_pct(100.0, alt_source="srt_rel_alt") == pytest.approx(8.0)
        assert estimate_scale_uncertainty_pct(70.0, alt_source="default_fallback") == pytest.approx(25.0)

        ring = [
            [LEMBAH_ANAI_LON - 0.00045, LEMBAH_ANAI_LAT - 0.00045],
            [LEMBAH_ANAI_LON + 0.00045, LEMBAH_ANAI_LAT - 0.00045],
            [LEMBAH_ANAI_LON + 0.00045, LEMBAH_ANAI_LAT + 0.00045],
            [LEMBAH_ANAI_LON - 0.00045, LEMBAH_ANAI_LAT + 0.00045],
        ]
        closed, area_m2, clat, clon = compute_polygon_metrics_utm47s(ring)
        assert len(closed) == 5
        assert closed[0] == closed[-1]
        assert 9500.0 < area_m2 < 10500.0
        assert clat == pytest.approx(LEMBAH_ANAI_LAT, abs=1e-5)
        assert clon == pytest.approx(LEMBAH_ANAI_LON, abs=1e-5)
