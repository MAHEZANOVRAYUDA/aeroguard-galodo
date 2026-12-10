"""Direct Georeferencing domain engine: Nadir (-90°) pixel -> UTM 47S (EPSG:32747) -> WGS84 GeoJSON."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

import cv2
import numpy as np
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import unary_union

from edge.domain.entities import HAZARD_CLASS_NAMES, HazardClass, HazardPolygon
from edge.ports.spatial_port import DemElevationPort, RoadNetworkPort

# Official metric projection for West Sumatra: WGS84 / UTM Zone 47S
WGS84_CRS = "EPSG:4326"
UTM47S_CRS = "EPSG:32747"

_WGS84_TO_UTM47S = Transformer.from_crs(WGS84_CRS, UTM47S_CRS, always_xy=True)
_UTM47S_TO_WGS84 = Transformer.from_crs(UTM47S_CRS, WGS84_CRS, always_xy=True)

DEFAULT_HAZARD_CLASSES: tuple[HazardClass, ...] = (
    HazardClass.FLOOD_GALODO,
    HazardClass.LANDSLIDE_SCAR,
    HazardClass.DEBRIS_BLOCKED_ROAD,
    HazardClass.AFFECTED_STRUCTURE,
)

DEFAULT_DISCLAIMER = "Indikasi AI — Memerlukan Verifikasi Operator"


@dataclass(frozen=True)
class ProjectedRing:
    ring_wgs84: list[list[float]]  # Closed GeoJSON ring [[lon, lat], ...]
    area_m2: float
    centroid_lat: float
    centroid_lon: float


@dataclass(frozen=True)
class ProjectedHazardPolygon:
    poly_id: str
    frame_id: str
    hazard_class: str
    confidence_cal: float
    area_m2: float
    centroid_lat: float
    centroid_lon: float
    ring_wgs84: list[list[float]]
    intersects_road: bool = False
    road_name: str | None = None
    review_status: str = "pending"
    change_type: str | None = None

    def to_geojson_geometry(self) -> dict[str, Any]:
        return {"type": "Polygon", "coordinates": [self.ring_wgs84]}

    def to_geojson_text(self) -> str:
        return json.dumps(self.to_geojson_geometry(), separators=(",", ":"))


def resolve_agl_altitude(
    *,
    abs_alt: float | None,
    rel_alt: float | None,
    lat: float,
    lon: float,
    dem_port: DemElevationPort | None = None,
    default_agl_m: float = 70.0,
) -> tuple[float, str]:
    """Resolve Height Above Ground Level (H_AGL) prioritizing DEMNAS BIG with sanity guard.

    Protects against WGS84 ellipsoidal vs EGM2008 geoid datum mismatch or uncalibrated
    barometric abs_alt by cross-checking DEMNAS AGL against DJI SRT rel_alt.
    """
    if abs_alt is not None and dem_port is not None:
        dem_elev = dem_port.get_elevation_m(lat, lon)
        if dem_elev is not None:
            agl = float(abs_alt) - float(dem_elev)
            if agl > 0.5:
                if rel_alt is not None and rel_alt > 5.0:
                    ratio = agl / float(rel_alt)
                    if ratio < 0.35 or ratio > 2.5:
                        return float(rel_alt), "srt_rel_alt_sanity_fallback"
                return agl, "demnas_big"

    if rel_alt is not None and rel_alt > 0.5:
        return float(rel_alt), "srt_rel_alt"

    return float(default_agl_m), "default_fallback"


def estimate_scale_uncertainty_pct(
    alt_agl_m: float,
    *,
    alt_source: str = "demnas_big",
) -> float:
    """Estimate potential area scale uncertainty (%) from DEM/baro elevation delta.

    Under Nadir (-90°) projection, area error scales as ~2 * dZ / H_AGL.
    """
    safe_agl = max(float(alt_agl_m), 10.0)
    if alt_source == "demnas_big":
        dz_m = 2.5
    elif alt_source in {"srt_rel_alt", "srt_rel_alt_sanity_fallback"}:
        dz_m = 4.0
    else:
        return 25.0
    return round(min(30.0, (2.0 * dz_m / safe_agl) * 100.0), 1)


def compute_polygon_metrics_utm47s(
    ring_wgs84: Sequence[Sequence[float]],
) -> tuple[list[list[float]], float, float, float]:
    """Normalize a WGS84 outer ring and compute exact UTM 47S area (m²) and WGS84 centroid.

    Returns (closed_ring_wgs84, area_m2, centroid_lat, centroid_lon).
    """
    if len(ring_wgs84) < 3:
        raise ValueError("Poligon membutuhkan minimal 3 titik koordinat.")
    closed_ring = [[float(pt[0]), float(pt[1])] for pt in ring_wgs84]
    if closed_ring[0] != closed_ring[-1]:
        closed_ring.append(closed_ring[0])
    if len(closed_ring) < 4:
        raise ValueError("Ring poligon tertutup membutuhkan minimal 4 titik koordinat.")

    utm_pts = [_WGS84_TO_UTM47S.transform(lon, lat) for lon, lat in closed_ring]
    shp = ShapelyPolygon(utm_pts)
    if not shp.is_valid:
        shp = shp.buffer(0)
    if shp.is_empty or shp.area <= 0.0:
        raise ValueError("Poligon tidak valid atau memiliki luas 0 m².")

    centroid_utm = shp.centroid
    centroid_lon, centroid_lat = _UTM47S_TO_WGS84.transform(centroid_utm.x, centroid_utm.y)
    return closed_ring, float(shp.area), float(centroid_lat), float(centroid_lon)


def compute_deduplicated_area_m2(
    wgs84_rings: Sequence[Sequence[Sequence[float]]],
) -> float:
    """Compute spatially deduplicated union area (m²) in UTM 47S (EPSG:32747).

    Prevents 5x-10x area double-counting across overlapping consecutive drone keyframes.
    """
    utm_polys: list[ShapelyPolygon] = []
    for ring in wgs84_rings:
        if len(ring) < 3:
            continue
        utm_pts = [
            _WGS84_TO_UTM47S.transform(float(coord[0]), float(coord[1]))
            for coord in ring
        ]
        if utm_pts[0] != utm_pts[-1]:
            utm_pts.append(utm_pts[0])
        poly = ShapelyPolygon(utm_pts)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if not poly.is_empty and poly.area > 0.0:
            utm_polys.append(poly)

    if not utm_polys:
        return 0.0
    merged = unary_union(utm_polys)
    return round(float(merged.area), 2)


@dataclass(frozen=True)
class ConsolidatedHazardZone:
    """Spatially consolidated hazard zone across overlapping drone keyframes."""

    poly_id: str
    frame_id: str
    hazard_class: str
    confidence_cal: float
    area_m2: float
    centroid_lat: float
    centroid_lon: float
    ring_wgs84: list[list[float]]
    intersects_road: bool
    road_name: str | None
    review_status: str
    source_count: int
    member_poly_ids: tuple[str, ...]
    geometry_type: Literal["Polygon", "MultiPolygon"] = "Polygon"
    coordinates_wgs84: list[Any] = field(default_factory=list)


def _utm_ring_to_wgs84(coords: Sequence[tuple[float, float]]) -> list[list[float]]:
    ring: list[list[float]] = []
    for easting, northing in coords:
        lon, lat = _UTM47S_TO_WGS84.transform(float(easting), float(northing))
        ring.append([round(float(lon), 7), round(float(lat), 7)])
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return ring


def _utm_polygon_to_wgs84_rings(poly: ShapelyPolygon) -> list[list[list[float]]]:
    rings: list[list[list[float]]] = [_utm_ring_to_wgs84(list(poly.exterior.coords))]
    for interior in poly.interiors:
        hole_ring = _utm_ring_to_wgs84(list(interior.coords))
        if len(hole_ring) >= 4:
            rings.append(hole_ring)
    return rings


def _utm_geom_to_geojson_wgs84(
    geom: Any,
) -> tuple[Literal["Polygon", "MultiPolygon"], list[Any], list[list[float]]] | None:
    if geom.geom_type == "Polygon":
        rings = _utm_polygon_to_wgs84_rings(geom)
        return "Polygon", rings, rings[0]
    if geom.geom_type == "MultiPolygon":
        polys = [g for g in geom.geoms if not g.is_empty and g.area > 0.0]
        if not polys:
            return None
        if len(polys) == 1:
            rings = _utm_polygon_to_wgs84_rings(polys[0])
            return "Polygon", rings, rings[0]
        largest = max(polys, key=lambda g: g.area)
        largest_ext = _utm_ring_to_wgs84(list(largest.exterior.coords))
        multi_coords = [_utm_polygon_to_wgs84_rings(g) for g in polys]
        return "MultiPolygon", multi_coords, largest_ext
    return None


def consolidate_hazard_polygons(
    polygons: Sequence[HazardPolygon],
    *,
    merge_tolerance_m: float = 0.0,
) -> list[ConsolidatedHazardZone]:
    """Merge overlapping same-class, same-review-status polygons into clean spatial zones.

    Uses Shapely STRtree spatial indexing (avoiding O(N^2) pairwise checks) and preserves
    both Polygon interior holes and MultiPolygon geometries so area_m2 matches geometry exactly.
    """
    grouped: dict[tuple[str, str], list[tuple[HazardPolygon, ShapelyPolygon]]] = {}
    for poly in polygons:
        try:
            geom_json = json.loads(poly.geojson_text)
            coords = geom_json.get("coordinates") or []
            ring = coords[0] if coords else []
        except Exception:
            continue
        if len(ring) < 3:
            continue

        utm_pts = [_WGS84_TO_UTM47S.transform(float(c[0]), float(c[1])) for c in ring]
        if utm_pts[0] != utm_pts[-1]:
            utm_pts.append(utm_pts[0])
        shp = ShapelyPolygon(utm_pts)
        if not shp.is_valid:
            shp = shp.buffer(0)
        if shp.is_empty or shp.area <= 0.0:
            continue

        key = (poly.hazard_class, poly.review_status)
        grouped.setdefault(key, []).append((poly, shp))

    zones: list[ConsolidatedHazardZone] = []
    for (_hclass, _rstatus), entries in grouped.items():
        n = len(entries)
        visited = [False] * n
        test_geoms = [
            shp.buffer(merge_tolerance_m) if merge_tolerance_m > 0.0 else shp
            for _p, shp in entries
        ]
        tree = STRtree(test_geoms)

        for start in range(n):
            if visited[start]:
                continue
            queue = [start]
            visited[start] = True
            comp_indices: list[int] = []
            while queue:
                idx = queue.pop()
                comp_indices.append(idx)
                for nxt in tree.query(test_geoms[idx], predicate="intersects"):
                    nxt_i = int(nxt)
                    if not visited[nxt_i]:
                        visited[nxt_i] = True
                        queue.append(nxt_i)

            members = [entries[i][0] for i in comp_indices]
            member_shps = [entries[i][1] for i in comp_indices]
            primary = max(members, key=lambda m: (m.area_m2, m.poly_id))

            merged_utm = unary_union(member_shps)
            if not merged_utm.is_valid:
                merged_utm = merged_utm.buffer(0)

            area_m2 = round(float(merged_utm.area), 2)
            converted = _utm_geom_to_geojson_wgs84(merged_utm)
            if converted is None:
                continue
            geom_type, coords_wgs84, wgs84_ring = converted

            centroid_utm = merged_utm.centroid
            c_lon, c_lat = _UTM47S_TO_WGS84.transform(float(centroid_utm.x), float(centroid_utm.y))

            total_weight = sum(max(m.area_m2, 0.01) for m in members)
            weighted_conf = sum(m.confidence_cal * max(m.area_m2, 0.01) for m in members) / total_weight

            intersects_road = any(m.intersects_road for m in members)
            unique_roads: list[str] = []
            for candidate_road in [primary.road_name, *(m.road_name for m in members)]:
                if candidate_road and candidate_road not in unique_roads:
                    unique_roads.append(candidate_road)
            if len(unique_roads) > 1:
                road_name: str | None = f"{unique_roads[0]} (+{len(unique_roads) - 1} ruas)"
            elif unique_roads:
                road_name = unique_roads[0]
            else:
                road_name = None

            zones.append(
                ConsolidatedHazardZone(
                    poly_id=primary.poly_id,
                    frame_id=primary.frame_id,
                    hazard_class=primary.hazard_class,
                    confidence_cal=round(float(weighted_conf), 4),
                    area_m2=area_m2,
                    centroid_lat=float(c_lat),
                    centroid_lon=float(c_lon),
                    ring_wgs84=wgs84_ring,
                    intersects_road=intersects_road,
                    road_name=road_name,
                    review_status=primary.review_status,
                    source_count=len(members),
                    member_poly_ids=tuple(m.poly_id for m in members),
                    geometry_type=geom_type,
                    coordinates_wgs84=coords_wgs84,
                )
            )

    zones.sort(
        key=lambda z: (
            z.review_status == "rejected",
            not z.intersects_road,
            -z.area_m2,
            z.poly_id,
        )
    )
    return zones


def _pixel_to_utm_offset(
    u: float,
    v: float,
    alt_agl: float,
    heading_deg: float,
    camera_matrix: np.ndarray,
) -> tuple[float, float]:
    """Convert image pixel (u, v) to local ENU meter offsets (dE, dN) under Nadir (-90°) assumption."""
    fx = float(camera_matrix[0, 0])
    fy = float(camera_matrix[1, 1])
    cx = float(camera_matrix[0, 2])
    cy = float(camera_matrix[1, 2])

    gsd_x = alt_agl / fx
    gsd_y = alt_agl / fy

    dx_cam = (u - cx) * gsd_x
    dy_cam = (cy - v) * gsd_y

    psi = math.radians(heading_deg)
    cos_p = math.cos(psi)
    sin_p = math.sin(psi)

    delta_e = dx_cam * cos_p + dy_cam * sin_p
    delta_n = -dx_cam * sin_p + dy_cam * cos_p
    return delta_e, delta_n


def pixel_to_wgs84(
    *,
    u: float,
    v: float,
    center_lat: float,
    center_lon: float,
    alt_agl: float,
    heading_deg: float,
    camera_matrix: np.ndarray,
) -> tuple[float, float]:
    """Project a single Nadir image pixel (u, v) to WGS84 (lat, lon) via UTM Zone 47S."""
    center_e, center_n = _WGS84_TO_UTM47S.transform(center_lon, center_lat)
    delta_e, delta_n = _pixel_to_utm_offset(u, v, alt_agl, heading_deg, camera_matrix)
    lon, lat = _UTM47S_TO_WGS84.transform(center_e + delta_e, center_n + delta_n)
    return float(lat), float(lon)


def project_pixel_ring_to_wgs84(
    *,
    pixel_ring: Sequence[tuple[float, float]],
    center_lat: float,
    center_lon: float,
    alt_agl: float,
    heading_deg: float,
    camera_matrix: np.ndarray,
) -> ProjectedRing:
    """Project a closed pixel contour ring to UTM 47S for exact metric area and back to WGS84."""
    if len(pixel_ring) < 3:
        raise ValueError("A polygon ring requires at least 3 vertices.")

    center_e, center_n = _WGS84_TO_UTM47S.transform(center_lon, center_lat)
    utm_coords: list[tuple[float, float]] = []
    wgs84_coords: list[list[float]] = []

    for u, v in pixel_ring:
        de, dn = _pixel_to_utm_offset(float(u), float(v), alt_agl, heading_deg, camera_matrix)
        easting = center_e + de
        northing = center_n + dn
        utm_coords.append((easting, northing))
        lon, lat = _UTM47S_TO_WGS84.transform(easting, northing)
        wgs84_coords.append([round(float(lon), 7), round(float(lat), 7)])

    # Close ring for GeoJSON compliance
    if wgs84_coords[0] != wgs84_coords[-1]:
        wgs84_coords.append(wgs84_coords[0])
    if utm_coords[0] != utm_coords[-1]:
        utm_coords.append(utm_coords[0])

    poly_utm = ShapelyPolygon(utm_coords)
    if not poly_utm.is_valid:
        poly_utm = poly_utm.buffer(0)

    if poly_utm.is_empty or poly_utm.area <= 0.0:
        return ProjectedRing(
            ring_wgs84=wgs84_coords,
            area_m2=0.0,
            centroid_lat=float(center_lat),
            centroid_lon=float(center_lon),
        )

    area_m2 = float(poly_utm.area)
    centroid_utm = poly_utm.centroid
    centroid_lon, centroid_lat = _UTM47S_TO_WGS84.transform(centroid_utm.x, centroid_utm.y)

    return ProjectedRing(
        ring_wgs84=wgs84_coords,
        area_m2=area_m2,
        centroid_lat=float(centroid_lat),
        centroid_lon=float(centroid_lon),
    )


def mask_to_hazard_polygons(
    *,
    class_mask: np.ndarray,
    confidence_map: np.ndarray,
    frame_id: str,
    center_lat: float,
    center_lon: float,
    alt_agl: float,
    heading_deg: float,
    camera_matrix: np.ndarray,
    road_port: RoadNetworkPort | None = None,
    hazard_classes: Sequence[HazardClass] = DEFAULT_HAZARD_CLASSES,
    min_area_m2: float = 2.0,
    approx_epsilon_px: float = 1.5,
) -> list[ProjectedHazardPolygon]:
    """Extract hazard class contours from segmentation mask and project them to WGS84 polygons."""
    results: list[ProjectedHazardPolygon] = []
    poly_seq = 0

    for hazard_cls in hazard_classes:
        binary = (class_mask == int(hazard_cls)).astype(np.uint8)
        if not np.any(binary):
            continue

        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        class_name = HAZARD_CLASS_NAMES[hazard_cls]

        for contour in contours:
            if len(contour) < 3:
                continue

            simplified = cv2.approxPolyDP(contour, epsilon=approx_epsilon_px, closed=True)
            pts = simplified.reshape(-1, 2)
            if len(pts) < 3:
                pts = contour.reshape(-1, 2)
                if len(pts) < 3:
                    continue

            pixel_ring = [(float(pt[0]), float(pt[1])) for pt in pts]
            projected = project_pixel_ring_to_wgs84(
                pixel_ring=pixel_ring,
                center_lat=center_lat,
                center_lon=center_lon,
                alt_agl=alt_agl,
                heading_deg=heading_deg,
                camera_matrix=camera_matrix,
            )

            if projected.area_m2 < min_area_m2:
                continue

            # Compute mean calibrated confidence inside this specific contour
            contour_mask = np.zeros(class_mask.shape, dtype=np.uint8)
            cv2.drawContours(contour_mask, [contour], contourIdx=-1, color=1, thickness=-1)
            conf_values = confidence_map[contour_mask == 1]
            mean_conf = float(np.mean(conf_values)) if conf_values.size > 0 else 0.0

            intersects_road = False
            road_name: str | None = None
            if road_port is not None:
                ring_tuples = [(coord[0], coord[1]) for coord in projected.ring_wgs84]
                intersects_road, road_name = road_port.find_intersecting_road(ring_tuples)

            poly_seq += 1
            poly_id = f"POLY-{frame_id}-{poly_seq:04d}"
            results.append(
                ProjectedHazardPolygon(
                    poly_id=poly_id,
                    frame_id=frame_id,
                    hazard_class=class_name,
                    confidence_cal=round(mean_conf, 4),
                    area_m2=round(projected.area_m2, 2),
                    centroid_lat=projected.centroid_lat,
                    centroid_lon=projected.centroid_lon,
                    ring_wgs84=projected.ring_wgs84,
                    intersects_road=intersects_road,
                    road_name=road_name,
                )
            )

    return results


def build_feature_collection(
    *,
    polygons: Sequence[ProjectedHazardPolygon],
    mission_id: str,
    location: str,
    inference_backend: str,
    model_version: str,
    generated_at: str | None = None,
    disclaimer: str = DEFAULT_DISCLAIMER,
) -> dict[str, Any]:
    """Build standard BPBD / QGIS / MapLibre compatible GeoJSON FeatureCollection."""
    timestamp = generated_at or datetime.now(timezone.utc).isoformat()
    features: list[dict[str, Any]] = []

    for poly in polygons:
        props: dict[str, Any] = {
            "hazard_class": poly.hazard_class,
            "confidence_cal": poly.confidence_cal,
            "area_m2": poly.area_m2,
            "intersects_road": poly.intersects_road,
            "road_name": poly.road_name,
            "frame_id": poly.frame_id,
            "review_status": poly.review_status,
        }
        if poly.change_type is not None:
            props["change_type"] = poly.change_type

        features.append(
            {
                "type": "Feature",
                "id": poly.poly_id,
                "geometry": poly.to_geojson_geometry(),
                "properties": props,
            }
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            "mission_id": mission_id,
            "location": location,
            "generated_at": timestamp,
            "inference_backend": inference_backend,
            "model_version": model_version,
            "disclaimer": disclaimer,
        },
        "features": features,
    }
