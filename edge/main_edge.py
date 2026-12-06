"""Standalone headless Edge Inference Daemon for AEROGUARD-GALODO.

Strictly decoupled from FastAPI/Uvicorn and GUI libraries (target < 200 MB RAM on RPi 5).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Support direct execution (`python edge/main_edge.py --once`) as well as module execution
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import cv2
import numpy as np
import psutil

from edge.adapters.cv_preprocess import (
    CvPreprocessor,
    extract_keyframes_from_video,
    load_camera_intrinsics,
)
from edge.adapters.demnas_raster import DemnasRasterAdapter
from edge.adapters.factory import create_inference_engine
from edge.adapters.ingest_watcher import IngestWatcher, MediaPair, discover_media_pairs
from edge.adapters.osm_roads import OsmRoadNetworkAdapter
from edge.adapters.sqlite_repo import SqliteRepository
from edge.adapters.srt_parser import parse_srt_file
from edge.config import EdgeSettings, load_settings
from edge.domain.entities import (
    HAZARD_CLASS_COLORS,
    HazardClass,
    HazardPolygon,
    Keyframe,
    MediaFile,
    Mission,
    NetworkState,
    SystemTelemetry,
)
from edge.domain.georef import (
    ProjectedHazardPolygon,
    build_feature_collection,
    mask_to_hazard_polygons,
    resolve_agl_altitude,
)


def _hex_to_bgr(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return (b, g, r)


_CLASS_BGR_PALETTE: dict[int, tuple[int, int, int]] = {
    int(cls): _hex_to_bgr(color)
    for cls, color in HAZARD_CLASS_COLORS.items()
    if cls != HazardClass.BACKGROUND
}


def render_segmentation_overlay(
    raw_bgr: np.ndarray,
    class_mask: np.ndarray,
    *,
    alpha: float = 0.45,
) -> np.ndarray:
    """Alpha-blend non-background Galodo hazard classes onto raw aerial BGR frame."""
    overlay = raw_bgr.copy()
    color_layer = np.zeros_like(raw_bgr)
    active = np.zeros(class_mask.shape, dtype=bool)

    for class_id, bgr_color in _CLASS_BGR_PALETTE.items():
        cls_pixels = class_mask == class_id
        if np.any(cls_pixels):
            color_layer[cls_pixels] = bgr_color
            active |= cls_pixels

    if np.any(active):
        blended = cv2.addWeighted(raw_bgr, 1.0 - alpha, color_layer, alpha, 0.0)
        overlay[active] = blended[active]
    return overlay


def _read_linux_cpu_temp_c() -> float | None:
    thermal_file = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_file.exists():
        try:
            return round(float(thermal_file.read_text(encoding="utf-8").strip()) / 1000.0, 1)
        except Exception:
            return None
    return None


def collect_system_telemetry(
    storage_dir: Path,
    *,
    network_state: NetworkState = "offline",
) -> SystemTelemetry:
    """Measure current Edge Daemon RAM footprint, disk free space, and optional thermal stats."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process()
    ram_used_mb = round(proc.memory_info().rss / (1024.0 * 1024.0), 2)
    disk = psutil.disk_usage(str(storage_dir.resolve()))
    ssd_free_gb = round(disk.free / (1024.0 ** 3), 2)

    return SystemTelemetry(
        recorded_at=datetime.now(timezone.utc).isoformat(),
        cpu_temp_c=_read_linux_cpu_temp_c(),
        npu_temp_c=None,
        ram_used_mb=ram_used_mb,
        ssd_free_gb=ssd_free_gb,
        battery_pct=None,
        network_state=network_state,
    )


def _probe_video_metadata(video_path: Path) -> tuple[float, str]:
    cap = cv2.VideoCapture(str(video_path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration = round(frame_count / fps, 2) if fps > 0 else 0.0
        return duration, f"{width}x{height}"
    finally:
        cap.release()


class EdgePipeline:
    """End-to-end deterministic Edge pipeline: Ingest -> CV -> HAL AI -> Georef -> SQLite WAL."""

    def __init__(self, settings: EdgeSettings) -> None:
        self._settings = settings
        self._repo = SqliteRepository(
            settings.sqlite_db_path,
            max_payload_bytes=settings.max_sync_payload_bytes,
        )
        self._repo.initialize()

        intrinsics = (
            load_camera_intrinsics(settings.camera_intrinsics_path)
            if settings.camera_intrinsics_path.exists()
            else None
        )
        self._intrinsics = intrinsics
        self._preprocessor = CvPreprocessor(
            intrinsics=intrinsics,
            enable_clahe=settings.enable_clahe,
        )
        self._dem = DemnasRasterAdapter(settings.demnas_raster_path)
        self._roads = OsmRoadNetworkAdapter(settings.osm_roads_path)
        self._engine = create_inference_engine(settings)
        self._engine.load()

    def process_media_pair(
        self,
        pair: MediaPair,
        *,
        location_name: str = "Koridor Lembah Anai, Sumatera Barat",
    ) -> str | None:
        """Process a single (video, .srt) pair idempotently and return mission_id (or None if skipped)."""
        if self._repo.exists_media_by_sha256(pair.sha256):
            return None

        now_iso = datetime.now(timezone.utc).isoformat()
        mission_id = f"MSN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        mission_dir = self._settings.storage_dir / "missions" / mission_id
        raw_dir = mission_dir / "raw"
        overlay_dir = mission_dir / "overlay"
        raw_dir.mkdir(parents=True, exist_ok=True)
        overlay_dir.mkdir(parents=True, exist_ok=True)

        duration_sec, resolution = _probe_video_metadata(pair.video_path)

        mission = Mission(
            mission_id=mission_id,
            name=pair.video_path.stem.replace("_", " ").title(),
            location_name=location_name,
            flight_mode="nadir",
            recorded_at=now_iso,
            ingested_at=now_iso,
            status="PROCESSING",
        )
        self._repo.create_mission(mission)

        try:
            telemetry_points = parse_srt_file(pair.srt_path)
            keyframes = extract_keyframes_from_video(
                video_path=pair.video_path,
                telemetry_points=telemetry_points,
                preprocessor=self._preprocessor,
                min_gps_step_meters=self._settings.min_gps_step_meters,
                blur_threshold=self._settings.blur_variance_threshold,
            )

            all_projected: list[ProjectedHazardPolygon] = []
            total_flood_m2 = 0.0
            total_landslide_m2 = 0.0
            blocked_road_names: set[str] = set()
            last_backend = self._settings.inference_backend

            for idx, kf in enumerate(keyframes, start=1):
                frame_id = f"{mission_id}-FRM-{idx:04d}"
                seg = self._engine.predict(kf.rgb_frame)
                last_backend = seg.backend_name

                alt_agl, _elev_source = resolve_agl_altitude(
                    abs_alt=kf.telemetry.abs_alt,
                    rel_alt=kf.telemetry.rel_alt,
                    lat=kf.telemetry.lat,
                    lon=kf.telemetry.lon,
                    dem_port=self._dem,
                )

                raw_path = raw_dir / f"frm_{idx:04d}.jpg"
                overlay_path = overlay_dir / f"frm_{idx:04d}.jpg"
                cv2.imwrite(str(raw_path), kf.raw_bgr_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                overlay_img = render_segmentation_overlay(kf.raw_bgr_frame, seg.class_mask)
                cv2.imwrite(str(overlay_path), overlay_img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

                self._repo.save_keyframe(
                    Keyframe(
                        frame_id=frame_id,
                        mission_id=mission_id,
                        timestamp_sec=kf.timestamp_sec,
                        lat=kf.telemetry.lat,
                        lon=kf.telemetry.lon,
                        alt_msl=kf.telemetry.abs_alt,
                        alt_agl=alt_agl,
                        heading_deg=kf.telemetry.heading_deg,
                        blur_score=kf.blur_score,
                        raw_img_path=str(raw_path),
                        overlay_img_path=str(overlay_path),
                        inference_ms=seg.inference_ms,
                    )
                )

                h, w = kf.rgb_frame.shape[:2]
                if self._intrinsics is not None:
                    cam_k = self._intrinsics.scaled_camera_matrix(w, h)
                else:
                    cam_k = np.array(
                        [[float(w) * 0.74, 0.0, w / 2.0], [0.0, float(w) * 0.74, h / 2.0], [0.0, 0.0, 1.0]],
                        dtype=np.float64,
                    )

                projected = mask_to_hazard_polygons(
                    class_mask=seg.class_mask,
                    confidence_map=seg.confidence_map,
                    frame_id=frame_id,
                    center_lat=kf.telemetry.lat,
                    center_lon=kf.telemetry.lon,
                    alt_agl=alt_agl,
                    heading_deg=kf.telemetry.heading_deg,
                    camera_matrix=cam_k,
                    road_port=self._roads,
                )

                for poly in projected:
                    all_projected.append(poly)
                    if poly.hazard_class == "flood_galodo":
                        total_flood_m2 += poly.area_m2
                    elif poly.hazard_class == "landslide_scar":
                        total_landslide_m2 += poly.area_m2
                    if poly.intersects_road:
                        blocked_road_names.add(poly.road_name or poly.poly_id)

                    self._repo.save_polygon(
                        HazardPolygon(
                            poly_id=poly.poly_id,
                            mission_id=mission_id,
                            frame_id=frame_id,
                            hazard_class=poly.hazard_class,
                            confidence_cal=poly.confidence_cal,
                            area_m2=poly.area_m2,
                            centroid_lat=poly.centroid_lat,
                            centroid_lon=poly.centroid_lon,
                            geojson_text=poly.to_geojson_text(),
                            intersects_road=poly.intersects_road,
                            road_name=poly.road_name,
                            review_status="pending",
                        )
                    )

            # Record media file for SHA-256 idempotency
            self._repo.record_media_file(
                MediaFile(
                    file_id=f"FILE-{uuid.uuid4().hex[:8].upper()}",
                    mission_id=mission_id,
                    video_path=str(pair.video_path),
                    srt_path=str(pair.srt_path),
                    sha256=pair.sha256,
                    duration_sec=duration_sec,
                    resolution=resolution,
                    processed_frames=len(keyframes),
                )
            )

            # Write offline GeoJSON FeatureCollection artifact
            health_info = self._engine.health()
            fc = build_feature_collection(
                polygons=all_projected,
                mission_id=mission_id,
                location=location_name,
                inference_backend=last_backend,
                model_version=str(health_info.get("model_version", "unknown")),
            )
            geojson_path = mission_dir / "hazards.geojson"
            geojson_path.write_text(json.dumps(fc, ensure_ascii=False, indent=2), encoding="utf-8")

            blocked_count = len(blocked_road_names)
            self._repo.update_mission_summary(
                mission_id=mission_id,
                status="COMPLETED",
                total_flood_m2=round(total_flood_m2, 2),
                total_landslide_m2=round(total_landslide_m2, 2),
                blocked_roads_count=blocked_count,
            )

            # Enqueue compact < 50 KB Store-and-Forward summary payload
            summary_payload = {
                "mission_id": mission_id,
                "name": mission.name,
                "location_name": location_name,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "keyframes_count": len(keyframes),
                "polygons_count": len(all_projected),
                "total_flood_m2": round(total_flood_m2, 2),
                "total_landslide_m2": round(total_landslide_m2, 2),
                "blocked_roads_count": blocked_count,
                "blocked_roads": sorted(blocked_road_names)[:20],
                "inference_backend": last_backend,
            }
            self._repo.enqueue(topic="mission.completed", payload=summary_payload)

            # Record Edge telemetry (RAM, SSD, CPU temp)
            self._repo.record_telemetry(
                collect_system_telemetry(self._settings.storage_dir, network_state="offline")
            )
            return mission_id

        except Exception:
            self._repo.update_mission_summary(
                mission_id=mission_id,
                status="FAILED",
                total_flood_m2=0.0,
                total_landslide_m2=0.0,
                blocked_roads_count=0,
            )
            raise

    def scan_and_process_once(self) -> list[str]:
        """Scan WATCH_DIR once and process all new (video, .srt) pairs."""
        processed_ids: list[str] = []
        for pair in discover_media_pairs(self._settings.watch_dir):
            mission_id = self.process_media_pair(pair)
            if mission_id is not None:
                processed_ids.append(mission_id)
        return processed_ids

    def run_forever(self) -> None:
        """Process existing files and continuously watch WATCH_DIR for incoming flights."""
        self.scan_and_process_once()
        watcher = IngestWatcher(self._settings.watch_dir, self.process_media_pair)
        watcher.start()
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        finally:
            watcher.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="AEROGUARD-GALODO Standalone Edge Inference Daemon")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Scan WATCH_DIR once, process new pairs, and exit.",
    )
    args = parser.parse_args()

    settings = load_settings()
    pipeline = EdgePipeline(settings)

    if args.once:
        processed = pipeline.scan_and_process_once()
        telemetry = collect_system_telemetry(settings.storage_dir)
        print(
            f"[AEROGUARD-EDGE] Processed {len(processed)} mission(s): {processed} "
            f"| RAM={telemetry.ram_used_mb:.1f} MB | SSD_free={telemetry.ssd_free_gb:.1f} GB"
        )
    else:
        print(f"[AEROGUARD-EDGE] Watching '{settings.watch_dir}' (backend={settings.inference_backend})...")
        pipeline.run_forever()


if __name__ == "__main__":
    main()
