"""Missions, GeoJSON FeatureCollection, Keyframes, Media, Change Detection, and Laptop Simulation endpoints."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse

from backend.app.dependencies import get_repo, get_settings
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
from edge.config import EdgeSettings
from edge.domain.entities import MissionStatus
from edge.domain.georef import DEFAULT_DISCLAIMER, consolidate_hazard_polygons
from edge.ports.inference_port import load_model_manifest
from edge.ports.storage_port import MissionRepository

router = APIRouter(prefix="/api/v1", tags=["missions"])


def _load_or_zero_mask(mask_path: str | None, shape_hw: tuple[int, int]):
    import cv2
    import numpy as np

    if mask_path:
        p = Path(mask_path)
        if p.exists() and p.is_file():
            loaded = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if loaded is not None:
                if loaded.shape[:2] != shape_hw:
                    loaded = cv2.resize(
                        loaded, (shape_hw[1], shape_hw[0]), interpolation=cv2.INTER_NEAREST
                    )
                return loaded
    return np.zeros(shape_hw, dtype=np.uint8)


def _is_simulation_mission(repo: MissionRepository, mission_id: str, mission_name: str) -> bool:
    media = repo.get_media_file_by_mission(mission_id)
    if media is not None:
        fname = Path(media.video_path).name.lower()
        if fname.startswith(("sim_", "sample_", "api_test_")):
            return True
        return False
    lowered = mission_name.lower()
    return lowered.startswith(("sim ", "sample "))


@router.get("/missions", response_model=MissionListResponse)
def list_missions(
    repo: MissionRepository = Depends(get_repo),
    status: MissionStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MissionListResponse:
    rows = repo.list_missions(status=status, limit=limit, offset=offset)
    total = repo.count_missions(status=status)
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
            is_simulation=_is_simulation_mission(repo, m.mission_id, m.name),
        )
        for m in rows
    ]
    return MissionListResponse(total=total, limit=limit, offset=offset, items=items)


@router.post("/missions/simulate-ingest", response_model=SimulateIngestResponse, status_code=201)
def simulate_ingest(
    request: Request,
    payload: SimulateIngestRequest,
    settings: EdgeSettings = Depends(get_settings),
) -> SimulateIngestResponse:
    if settings.app_env != "laptop_dev":
        raise ApiProblemError(
            status=403,
            title="Simulation Disabled in Field Mode",
            detail="Endpoint simulasi ingest hanya tersedia pada mode pengembangan laptop (APP_ENV=laptop_dev).",
            problem_type="https://aeroguard.local/problems/simulation-disabled",
        )

    # Lazy import keeps RPi 5 field API process decoupled from OpenCV/ONNX/ML-Colab
    from edge.adapters.ingest_watcher import MediaPair, compute_file_sha256
    from edge.main_edge import EdgePipeline
    from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission

    prefix = "sim_baseline" if payload.scenario == "baseline" else "sim_lembah_anai"
    stem = f"{prefix}_{uuid.uuid4().hex[:6]}"
    video_path, srt_path = generate_synthetic_lembah_anai_mission(
        output_dir=settings.watch_dir,
        stem=stem,
        duration_sec=payload.duration_sec,
        fps=payload.fps,
        width=640,
        height=360,
        seed=int(uuid.uuid4().int % 100_000),
        scenario=payload.scenario,
    )

    pipeline = getattr(request.app.state, "sim_pipeline", None)
    if pipeline is None:
        pipeline = EdgePipeline(settings)
        request.app.state.sim_pipeline = pipeline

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


ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".avi"}
MAX_UPLOAD_BYTES = 500 * 1024 * 1024


@router.post("/missions/upload", response_model=SimulateIngestResponse, status_code=201)
async def upload_drone_mission(
    request: Request,
    video: UploadFile = File(...),
    srt: UploadFile = File(...),
    location_name: str = Form(default="Koridor Lembah Anai, Sumatera Barat"),
    settings: EdgeSettings = Depends(get_settings),
) -> SimulateIngestResponse:
    video_ext = Path(video.filename or "").suffix.lower()
    srt_ext = Path(srt.filename or "").suffix.lower()
    if video_ext not in ALLOWED_VIDEO_EXTS:
        raise ApiProblemError(
            status=422,
            title="Format Video Tidak Didukung",
            detail=f"File video harus berekstensi .mp4, .mov, atau .avi (diterima: '{video_ext or '-'}').",
            problem_type="https://aeroguard.local/problems/invalid-video-format",
        )
    if srt_ext != ".srt":
        raise ApiProblemError(
            status=422,
            title="Format Telemetri Tidak Valid",
            detail="File telemetri pendamping wajib berekstensi .srt bawaan drone DJI.",
            problem_type="https://aeroguard.local/problems/invalid-srt-format",
        )

    cleaned_loc = location_name.strip() or "Koridor Lembah Anai, Sumatera Barat"
    raw_stem = Path(video.filename or "drone_flight").stem
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", raw_stem).strip("_") or "drone_flight"
    unique_stem = f"upload_{safe_stem[:40]}_{uuid.uuid4().hex[:6]}"

    settings.watch_dir.mkdir(parents=True, exist_ok=True)
    dst_video = settings.watch_dir / f"{unique_stem}{video_ext}"
    dst_srt = settings.watch_dir / f"{unique_stem}.srt"

    try:
        total_bytes = 0
        with dst_video.open("wb") as out_v:
            while chunk := await video.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise ApiProblemError(
                        status=413,
                        title="Ukuran Video Terlalu Besar",
                        detail="Maksimum ukuran video yang dapat diunggah melalui web adalah 500 MB.",
                        problem_type="https://aeroguard.local/problems/payload-too-large",
                    )
                out_v.write(chunk)
        srt_bytes = await srt.read()
        dst_srt.write_bytes(srt_bytes)
    except Exception:
        dst_video.unlink(missing_ok=True)
        dst_srt.unlink(missing_ok=True)
        raise

    from edge.adapters.ingest_watcher import MediaPair, compute_file_sha256
    from edge.main_edge import EdgePipeline

    pipeline = getattr(request.app.state, "sim_pipeline", None)
    if pipeline is None:
        pipeline = EdgePipeline(settings)
        request.app.state.sim_pipeline = pipeline

    pair = MediaPair(
        video_path=dst_video,
        srt_path=dst_srt,
        sha256=compute_file_sha256(dst_video),
    )
    mission_id = pipeline.process_media_pair(pair, location_name=cleaned_loc[:160])
    if mission_id is None:
        dst_video.unlink(missing_ok=True)
        dst_srt.unlink(missing_ok=True)
        raise ApiProblemError(
            status=409,
            title="Video Drone Duplikat",
            detail="Rekaman video ini (berdasarkan hash SHA-256) sudah pernah diproses sebelumnya.",
            problem_type="https://aeroguard.local/problems/duplicate-media",
        )

    return SimulateIngestResponse(
        mission_id=mission_id,
        status="COMPLETED",
        message="Video drone dan telemetri .SRT berhasil diproses ke peta bahaya.",
    )


@router.delete("/missions/{mission_id}")
def delete_mission(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
    settings: EdgeSettings = Depends(get_settings),
) -> dict[str, str]:
    deleted = repo.delete_mission(mission_id)
    if not deleted:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )
    mission_dir = (settings.storage_dir / "missions" / mission_id).resolve()
    storage_root = settings.storage_dir.resolve()
    if mission_dir.is_relative_to(storage_root) and mission_dir.exists():
        shutil.rmtree(mission_dir, ignore_errors=True)
    return {"status": "deleted", "mission_id": mission_id}


@router.get("/missions/{mission_id}/video")
def get_mission_video(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
) -> FileResponse:
    media = repo.get_media_file_by_mission(mission_id)
    if media is None:
        raise ApiProblemError(
            status=404,
            title="Mission Video Not Found",
            detail=f"Video sumber untuk misi '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/media-not-found",
        )
    video_path = Path(media.video_path)
    if not video_path.exists() or not video_path.is_file():
        raise ApiProblemError(
            status=404,
            title="Video File Missing",
            detail=f"Berkas video '{video_path.name}' sudah tidak ada di penyimpanan lokal.",
            problem_type="https://aeroguard.local/problems/media-not-found",
        )
    return FileResponse(path=video_path, media_type="video/mp4")


@router.get("/missions/{mission_id}/geojson", response_model=GeoJsonFeatureCollection)
def get_mission_geojson(
    mission_id: str,
    consolidated: bool = Query(default=True),
    repo: MissionRepository = Depends(get_repo),
    settings: EdgeSettings = Depends(get_settings),
) -> GeoJsonFeatureCollection:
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
    if consolidated:
        zones = consolidate_hazard_polygons(polygons)
        for zone in zones:
            features.append(
                GeoJsonFeature(
                    type="Feature",
                    id=zone.poly_id,
                    geometry=GeoJsonPolygonGeometry(
                        type="Polygon",
                        coordinates=[zone.ring_wgs84],
                    ),
                    properties=GeoJsonFeatureProperties(
                        hazard_class=zone.hazard_class,
                        confidence_cal=zone.confidence_cal,
                        area_m2=zone.area_m2,
                        intersects_road=zone.intersects_road,
                        road_name=zone.road_name,
                        frame_id=zone.frame_id,
                        review_status=zone.review_status,  # type: ignore[arg-type]
                        source_count=zone.source_count,
                        member_poly_ids=list(zone.member_poly_ids),
                    ),
                )
            )
    else:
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
                        source_count=1,
                        member_poly_ids=[poly.poly_id],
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
def get_mission_keyframes(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
) -> KeyframeListResponse:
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
    mission_id: str,
    kind: Literal["raw", "overlay", "warped"],
    filename: str,
    settings: EdgeSettings = Depends(get_settings),
) -> FileResponse:
    # Prevent path traversal strictly via Path.is_relative_to
    if "/" in filename or "\\" in filename or ".." in filename or ".." in mission_id:
        raise ApiProblemError(
            status=400,
            title="Invalid Media Path",
            detail="Nama berkas media tidak valid.",
            problem_type="https://aeroguard.local/problems/invalid-media-path",
        )

    base_dir = (settings.storage_dir / "missions" / mission_id / kind).resolve()
    target = (base_dir / filename).resolve()
    if not target.is_relative_to(base_dir) or not target.exists() or not target.is_file():
        raise ApiProblemError(
            status=404,
            title="Media File Not Found",
            detail=f"Berkas media '{filename}' tidak ditemukan untuk misi '{mission_id}'.",
            problem_type="https://aeroguard.local/problems/media-not-found",
        )

    return FileResponse(path=target, media_type="image/jpeg")


@router.get("/missions/{mission_id}/changes", response_model=MissionChangesResponse)
def get_mission_changes(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
    settings: EdgeSettings = Depends(get_settings),
    baseline_mission_id: str | None = Query(default=None),
    max_distance_m: float = Query(default=20.0, ge=1.0, le=200.0),
) -> MissionChangesResponse:
    import cv2

    from edge.adapters.cv_preprocess import CvPreprocessor, load_camera_intrinsics
    from edge.domain.change_detection import align_and_detect_changes, match_closest_keyframes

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

    intrinsics = (
        load_camera_intrinsics(settings.camera_intrinsics_path)
        if settings.camera_intrinsics_path.exists()
        else None
    )
    preprocessor = CvPreprocessor(intrinsics=intrinsics, enable_clahe=False)

    matched = match_closest_keyframes(
        [{"frame_id": k.frame_id, "lat": k.lat, "lon": k.lon} for k in kfs_base],
        [{"frame_id": k.frame_id, "lat": k.lat, "lon": k.lon} for k in kfs_cur],
        max_distance_m=max_distance_m,
    )

    warped_dir = settings.storage_dir / "missions" / mission_id / "warped"
    pair_responses: list[ChangePairResponse] = []
    aligned_count = 0

    for m in matched[:10]:
        kf0 = base_by_id[m["baseline_frame_id"]]
        kf1 = cur_by_id[m["current_frame_id"]]
        img0 = cv2.imread(kf0.raw_img_path, cv2.IMREAD_COLOR)
        img1 = cv2.imread(kf1.raw_img_path, cv2.IMREAD_COLOR)

        before_ov_url = f"/api/v1/media/{base_id}/overlay/{Path(kf0.overlay_img_path).name}"
        after_ov_url = f"/api/v1/media/{mission_id}/overlay/{Path(kf1.overlay_img_path).name}"
        before_raw_url = f"/api/v1/media/{base_id}/raw/{Path(kf0.raw_img_path).name}"
        after_raw_url = f"/api/v1/media/{mission_id}/raw/{Path(kf1.raw_img_path).name}"

        if img0 is None or img1 is None:
            pair_responses.append(
                ChangePairResponse(
                    baseline_frame_id=kf0.frame_id,
                    current_frame_id=kf1.frame_id,
                    distance_m=m["distance_m"],
                    alignment_status="UNALIGNED",
                    detector_used="NONE",
                    inliers=0,
                    before_img_url=before_ov_url,
                    after_img_url=after_ov_url,
                    before_raw_img_url=before_raw_url,
                    after_raw_img_url=after_raw_url,
                    deltas=[],
                )
            )
            continue

        mask0 = _load_or_zero_mask(kf0.mask_img_path, img0.shape[:2])
        mask1 = _load_or_zero_mask(kf1.mask_img_path, img1.shape[:2])
        res = align_and_detect_changes(img0, mask0, img1, mask1, min_inliers=15)

        warped_ov_url: str | None = None
        warped_raw_url: str | None = None
        if res.alignment_status == "ALIGNED" and res.homography is not None:
            aligned_count += 1
            h1, w1 = img1.shape[:2]
            warped_dir.mkdir(parents=True, exist_ok=True)
            safe_pair_tag = f"{kf0.frame_id}__{kf1.frame_id}"

            w_raw_file = warped_dir / f"{safe_pair_tag}_raw.jpg"
            if not w_raw_file.exists():
                warped_raw = cv2.warpPerspective(img0, res.homography, (w1, h1))
                cv2.imwrite(str(w_raw_file), warped_raw, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            warped_raw_url = f"/api/v1/media/{mission_id}/warped/{w_raw_file.name}"

            ov0 = cv2.imread(kf0.overlay_img_path, cv2.IMREAD_COLOR)
            if ov0 is not None:
                w_ov_file = warped_dir / f"{safe_pair_tag}_overlay.jpg"
                if not w_ov_file.exists():
                    warped_ov = cv2.warpPerspective(ov0, res.homography, (w1, h1))
                    cv2.imwrite(str(w_ov_file), warped_ov, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                warped_ov_url = f"/api/v1/media/{mission_id}/warped/{w_ov_file.name}"

        h1, w1 = img1.shape[:2]
        cam_k = preprocessor.get_effective_camera_matrix(w1, h1)
        fx_eff = float(cam_k[0, 0])
        fy_eff = float(cam_k[1, 1])
        px_area_m2 = (kf1.alt_agl / max(fx_eff, 1.0)) * (kf1.alt_agl / max(fy_eff, 1.0))

        pair_responses.append(
            ChangePairResponse(
                baseline_frame_id=kf0.frame_id,
                current_frame_id=kf1.frame_id,
                distance_m=m["distance_m"],
                alignment_status=res.alignment_status,
                detector_used=res.detector_used,
                inliers=res.inliers,
                before_img_url=before_ov_url,
                after_img_url=after_ov_url,
                before_raw_img_url=before_raw_url,
                after_raw_img_url=after_raw_url,
                warped_before_overlay_url=warped_ov_url,
                warped_before_raw_url=warped_raw_url,
                deltas=[
                    ChangeDeltaResponse(
                        change_type=d.change_type,
                        pixel_count=d.pixel_count,
                        area_m2=round(float(d.pixel_count * px_area_m2), 2),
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
