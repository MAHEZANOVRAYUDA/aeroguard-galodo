"""Missions, GeoJSON FeatureCollection, Keyframes, Media, and Laptop Simulation endpoints."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse

from backend.app.schemas import (
    ApiProblemError,
    ChangeDeltaResponse,
    ChangePairResponse,
    GeoJsonFeature,
    GeoJsonFeatureCollection,
    GeoJsonFeatureProperties,
    GeoJsonMetadata,
    GeoJsonPolygonGeometry,
    KeyframeListResponse,
    KeyframeResponse,
    MissionChangesResponse,
    MissionListResponse,
    MissionSummaryResponse,
    SimulateIngestRequest,
    SimulateIngestResponse,
)
from edge.adapters.ingest_watcher import MediaPair, compute_file_sha256
from edge.adapters.sqlite_repo import SqliteRepository
from edge.config import EdgeSettings
from edge.domain.change_detection import align_and_detect_changes, match_closest_keyframes
from edge.domain.entities import MissionStatus
from edge.domain.georef import DEFAULT_DISCLAIMER
from edge.main_edge import EdgePipeline
from edge.ports.inference_port import load_model_manifest
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission

router = APIRouter(prefix="/api/v1", tags=["missions"])


def _get_repo(request: Request) -> SqliteRepository:
    return request.app.state.repo


def _get_settings(request: Request) -> EdgeSettings:
    return request.app.state.settings


@router.get("/missions", response_model=MissionListResponse)
def list_missions(
    request: Request,
    status: MissionStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MissionListResponse:
    repo = _get_repo(request)
    rows = repo.list_missions(status=status, limit=limit, offset=offset)
    items = [
        MissionSummaryResponse(
            mission_id=m.mission_id,
            name=m.name,
            location_name=m.location_name,
            flight_mode=m.flight_mode,
            recorded_at=m.recorded_at,
            ingested_at=m.ingested_at,
            status=m.status,
            total_flood_m2=m.total_flood_m2,
            total_landslide_m2=m.total_landslide_m2,
            blocked_roads_count=m.blocked_roads_count,
            baseline_mission_id=m.baseline_mission_id,
        )
        for m in rows
    ]
    return MissionListResponse(total=len(items), limit=limit, offset=offset, items=items)


@router.post("/missions/simulate-ingest", response_model=SimulateIngestResponse, status_code=201)
def simulate_ingest(
    request: Request,
    payload: SimulateIngestRequest,
) -> SimulateIngestResponse:
    settings = _get_settings(request)
    if settings.app_env != "laptop_dev":
        raise ApiProblemError(
            status=403,
            title="Simulation Disabled in Field Mode",
            detail="Endpoint simulasi ingest hanya tersedia pada mode pengembangan laptop (APP_ENV=laptop_dev).",
            problem_type="https://aeroguard.local/problems/simulation-disabled",
        )

    stem = f"sim_lembah_anai_{uuid.uuid4().hex[:6]}"
    video_path, srt_path = generate_synthetic_lembah_anai_mission(
        output_dir=settings.watch_dir,
        stem=stem,
        duration_sec=payload.duration_sec,
        fps=payload.fps,
        width=640,
        height=360,
        seed=int(uuid.uuid4().int % 100_000),
    )

    pipeline = EdgePipeline(settings)
    pair = MediaPair(
        video_path=video_path,
        srt_path=srt_path,
        sha256=compute_file_sha256(video_path),
    )
    mission_id = pipeline.process_media_pair(pair, location_name=payload.location_name)
    if mission_id is None:
        raise ApiProblemError(
            status=409,
            title="Duplicate Media File",
            detail="File simulasi yang identik sudah pernah diproses sebelumnya.",
            problem_type="https://aeroguard.local/problems/duplicate-media",
        )

    return SimulateIngestResponse(
        mission_id=mission_id,
        status="COMPLETED",
        message="Misi simulasi Lembah Anai berhasil diproses end-to-end dan siap ditampilkan di peta.",
    )


@router.get("/missions/{mission_id}/geojson", response_model=GeoJsonFeatureCollection)
def get_mission_geojson(request: Request, mission_id: str) -> GeoJsonFeatureCollection:
    repo = _get_repo(request)
    settings = _get_settings(request)

    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan di basis data lokal.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    polygons = repo.list_polygons_by_mission(mission_id)
    model_version = "unknown"
    if settings.model_manifest_path.exists():
        model_version = load_model_manifest(settings.model_manifest_path).model_version

    features: list[GeoJsonFeature] = []
    for poly in polygons:
        raw_geom = json.loads(poly.geojson_text)
        features.append(
            GeoJsonFeature(
                type="Feature",
                id=poly.poly_id,
                geometry=GeoJsonPolygonGeometry(
                    type="Polygon",
                    coordinates=raw_geom["coordinates"],
                ),
                properties=GeoJsonFeatureProperties(
                    hazard_class=poly.hazard_class,
                    confidence_cal=poly.confidence_cal,
                    area_m2=poly.area_m2,
                    intersects_road=poly.intersects_road,
                    road_name=poly.road_name,
                    frame_id=poly.frame_id,
                    review_status=poly.review_status,
                ),
            )
        )

    return GeoJsonFeatureCollection(
        type="FeatureCollection",
        metadata=GeoJsonMetadata(
            mission_id=mission.mission_id,
            location=mission.location_name,
            generated_at=mission.ingested_at,
            inference_backend=settings.inference_backend,
            model_version=model_version,
            disclaimer=DEFAULT_DISCLAIMER,
        ),
        features=features,
    )


@router.get("/missions/{mission_id}/keyframes", response_model=KeyframeListResponse)
def get_mission_keyframes(request: Request, mission_id: str) -> KeyframeListResponse:
    repo = _get_repo(request)
    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan di basis data lokal.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    kfs = repo.list_keyframes_by_mission(mission_id)
    items = [
        KeyframeResponse(
            frame_id=kf.frame_id,
            mission_id=kf.mission_id,
            timestamp_sec=kf.timestamp_sec,
            lat=kf.lat,
            lon=kf.lon,
            alt_msl=kf.alt_msl,
            alt_agl=kf.alt_agl,
            heading_deg=kf.heading_deg,
            blur_score=kf.blur_score,
            inference_ms=kf.inference_ms,
            raw_img_url=f"/api/v1/media/{mission_id}/raw/{Path(kf.raw_img_path).name}",
            overlay_img_url=f"/api/v1/media/{mission_id}/overlay/{Path(kf.overlay_img_path).name}",
        )
        for kf in kfs
    ]
    return KeyframeListResponse(mission_id=mission_id, total=len(items), items=items)


@router.get("/media/{mission_id}/{kind}/{filename}")
def get_mission_media(
    request: Request,
    mission_id: str,
    kind: Literal["raw", "overlay"],
    filename: str,
) -> FileResponse:
    settings = _get_settings(request)
    # Prevent path traversal strictly
    if "/" in filename or "\\" in filename or ".." in filename or ".." in mission_id:
        raise ApiProblemError(
            status=400,
            title="Invalid Media Path",
            detail="Nama berkas media tidak valid.",
            problem_type="https://aeroguard.local/problems/invalid-media-path",
        )

    base_dir = (settings.storage_dir / "missions" / mission_id / kind).resolve()
    target = (base_dir / filename).resolve()
    if not str(target).startswith(str(base_dir)) or not target.exists() or not target.is_file():
        raise ApiProblemError(
            status=404,
            title="Media File Not Found",
            detail=f"Berkas media '{filename}' tidak ditemukan untuk misi '{mission_id}'.",
            problem_type="https://aeroguard.local/problems/media-not-found",
        )

    return FileResponse(path=target, media_type="image/jpeg")


@router.get("/missions/{mission_id}/changes", response_model=MissionChangesResponse)
def get_mission_changes(
    request: Request,
    mission_id: str,
    baseline_mission_id: str | None = Query(default=None),
    max_distance_m: float = Query(default=20.0, ge=1.0, le=200.0),
) -> MissionChangesResponse:
    import cv2
    import numpy as np

    repo = _get_repo(request)
    cur_mission = repo.get_mission(mission_id)
    if cur_mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    base_id = baseline_mission_id or cur_mission.baseline_mission_id
    if not base_id:
        # Fallback to another completed mission if available, else compare with itself for preview
        all_missions = repo.list_missions(limit=50)
        other = next((m for m in all_missions if m.mission_id != mission_id), None)
        base_id = other.mission_id if other is not None else mission_id

    base_mission = repo.get_mission(base_id)
    if base_mission is None:
        raise ApiProblemError(
            status=404,
            title="Baseline Mission Not Found",
            detail=f"Misi baseline '{base_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/baseline-not-found",
        )

    kfs_base = repo.list_keyframes_by_mission(base_id)
    kfs_cur = repo.list_keyframes_by_mission(mission_id)
    base_by_id = {k.frame_id: k for k in kfs_base}
    cur_by_id = {k.frame_id: k for k in kfs_cur}

    matched = match_closest_keyframes(
        [{"frame_id": k.frame_id, "lat": k.lat, "lon": k.lon} for k in kfs_base],
        [{"frame_id": k.frame_id, "lat": k.lat, "lon": k.lon} for k in kfs_cur],
        max_distance_m=max_distance_m,
    )

    pair_responses: list[ChangePairResponse] = []
    aligned_count = 0

    for m in matched[:10]:
        kf0 = base_by_id[m["baseline_frame_id"]]
        kf1 = cur_by_id[m["current_frame_id"]]
        img0 = cv2.imread(kf0.raw_img_path, cv2.IMREAD_COLOR)
        img1 = cv2.imread(kf1.raw_img_path, cv2.IMREAD_COLOR)

        if img0 is None or img1 is None:
            pair_responses.append(
                ChangePairResponse(
                    baseline_frame_id=kf0.frame_id,
                    current_frame_id=kf1.frame_id,
                    distance_m=m["distance_m"],
                    alignment_status="UNALIGNED",
                    detector_used="NONE",
                    inliers=0,
                    before_img_url=f"/api/v1/media/{base_id}/overlay/{Path(kf0.overlay_img_path).name}",
                    after_img_url=f"/api/v1/media/{mission_id}/overlay/{Path(kf1.overlay_img_path).name}",
                    deltas=[],
                )
            )
            continue

        mask0 = np.zeros(img0.shape[:2], dtype=np.uint8)
        mask1 = np.zeros(img1.shape[:2], dtype=np.uint8)
        res = align_and_detect_changes(img0, mask0, img1, mask1, min_inliers=15)
        if res.alignment_status == "ALIGNED":
            aligned_count += 1

        pair_responses.append(
            ChangePairResponse(
                baseline_frame_id=kf0.frame_id,
                current_frame_id=kf1.frame_id,
                distance_m=m["distance_m"],
                alignment_status=res.alignment_status,
                detector_used=res.detector_used,
                inliers=res.inliers,
                before_img_url=f"/api/v1/media/{base_id}/overlay/{Path(kf0.overlay_img_path).name}",
                after_img_url=f"/api/v1/media/{mission_id}/overlay/{Path(kf1.overlay_img_path).name}",
                deltas=[
                    ChangeDeltaResponse(
                        change_type=d.change_type,
                        pixel_count=d.pixel_count,
                        area_ratio=d.area_ratio,
                        bbox_xywh=list(d.bbox_xywh),
                    )
                    for d in res.deltas
                ],
            )
        )

    return MissionChangesResponse(
        mission_id=mission_id,
        baseline_mission_id=base_id,
        total_pairs=len(pair_responses),
        aligned_pairs=aligned_count,
        pairs=pair_responses,
    )
