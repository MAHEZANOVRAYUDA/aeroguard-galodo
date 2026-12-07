"""Offline PDF Situation Report (Sitrep) endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from backend.app.dependencies import get_repo
from backend.app.schemas import ApiProblemError
from backend.app.services.pdf_report import generate_mission_sitrep_pdf
from edge.ports.storage_port import MissionRepository

router = APIRouter(prefix="/api/v1", tags=["reports"])


@router.get("/missions/{mission_id}/report.pdf")
def get_mission_sitrep_pdf(
    mission_id: str,
    repo: MissionRepository = Depends(get_repo),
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
    pdf_bytes = generate_mission_sitrep_pdf(mission, polygons, keyframes=keyframes)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="sitrep_{mission_id}.pdf"'
        },
    )
