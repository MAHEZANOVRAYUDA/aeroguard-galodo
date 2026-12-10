"""Offline PDF Situation Report (Sitrep) & CSV Scientific Metrics endpoints."""

from __future__ import annotations

import csv
import io
import json
import re

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from backend.app.dependencies import get_repo, get_settings, require_operator
from backend.app.schemas import ApiProblemError
from backend.app.services.pdf_report import generate_mission_sitrep_pdf
from edge.config import EdgeSettings
from edge.domain.georef import consolidate_hazard_polygons
from edge.ports.storage_port import MissionRepository

router = APIRouter(prefix="/api/v1", tags=["reports"], dependencies=[Depends(require_operator)])


@router.get("/missions/{mission_id}/report.pdf")
def get_mission_sitrep_pdf(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
    settings: EdgeSettings = Depends(get_settings),
) -> Response:
    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    polygons = repo.list_polygons_by_mission(mission_id)
    keyframes = repo.list_keyframes_by_mission(mission_id)

    model_version = "unknown"
    temperature = 1.0
    if settings.model_manifest_path.exists():
        try:
            mf = json.loads(settings.model_manifest_path.read_text(encoding="utf-8"))
            model_version = str(mf.get("model_version", "unknown"))
            temperature = float(mf.get("temperature", 1.0))
        except Exception:
            pass
    model_size = settings.model_path.stat().st_size if settings.model_path.exists() else 0
    is_mvp_stub = settings.inference_backend != "mock" and (0 < model_size < 10_240)
    camera_calibrated = False
    if settings.camera_intrinsics_path.exists():
        try:
            ci = json.loads(settings.camera_intrinsics_path.read_text(encoding="utf-8"))
            camera_calibrated = bool(ci.get("is_calibrated", False))
        except Exception:
            pass

    pdf_bytes = generate_mission_sitrep_pdf(
        mission,
        polygons,
        keyframes=keyframes,
        model_version=model_version,
        temperature=temperature,
        is_mvp_stub=is_mvp_stub,
        camera_calibrated=camera_calibrated,
    )
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", mission_id).strip("_") or "mission"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="sitrep_{safe_id}.pdf"'
        },
    )


def _csv_safe(value: str) -> str:
    """Neutralize OWASP CSV formula injection prefixes (=, +, -, @, tab, CR)."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


@router.get("/missions/{mission_id}/metrics.csv")
def get_mission_metrics_csv(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
) -> Response:
    """Export consolidated hazard zone metrics as UTF-8 CSV (Excel/SPSS/QGIS ready)."""
    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    polygons = repo.list_polygons_by_mission(mission_id)
    zones = consolidate_hazard_polygons(polygons)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "zone_id",
            "hazard_class",
            "area_m2",
            "confidence_cal",
            "review_status",
            "intersects_road",
            "road_name",
            "centroid_lat",
            "centroid_lon",
            "source_frames",
        ]
    )
    for z in zones:
        writer.writerow(
            [
                _csv_safe(z.poly_id),
                _csv_safe(z.hazard_class),
                f"{z.area_m2:.2f}",
                f"{z.confidence_cal:.4f}",
                _csv_safe(z.review_status),
                "true" if z.intersects_road else "false",
                _csv_safe(z.road_name or ""),
                f"{z.centroid_lat:.6f}",
                f"{z.centroid_lon:.6f}",
                z.source_count,
            ]
        )

    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", mission_id).strip("_") or "mission"
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="metrics_{safe_id}.csv"'
        },
    )
