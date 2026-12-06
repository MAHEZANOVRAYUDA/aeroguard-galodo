"""Offline PDF Situation Report (Sitrep) endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response

from backend.app.schemas import ApiProblemError
from backend.app.services.pdf_report import generate_mission_sitrep_pdf
from edge.adapters.sqlite_repo import SqliteRepository

router = APIRouter(prefix="/api/v1", tags=["reports"])


def _get_repo(request: Request) -> SqliteRepository:
    return request.app.state.repo


@router.get("/missions/{mission_id}/report.pdf")
def get_mission_sitrep_pdf(request: Request, mission_id: str) -> Response:
    repo = _get_repo(request)
    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    polygons = repo.list_polygons_by_mission(mission_id)
    pdf_bytes = generate_mission_sitrep_pdf(mission, polygons)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="sitrep_{mission_id}.pdf"'
        },
    )
