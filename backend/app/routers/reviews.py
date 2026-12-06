"""Human-in-the-Loop (HITL) operator verification & Active Learning ZIP export endpoints."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import Response

from backend.app.schemas import (
    ApiProblemError,
    PolygonReviewRequest,
    PolygonReviewResponse,
)
from edge.adapters.sqlite_repo import SqliteRepository
from edge.domain.entities import OperatorReview

router = APIRouter(prefix="/api/v1", tags=["reviews"])


def _get_repo(request: Request) -> SqliteRepository:
    return request.app.state.repo


@router.post("/polygons/{poly_id}/review", response_model=PolygonReviewResponse)
def submit_polygon_review(
    request: Request,
    poly_id: str,
    payload: PolygonReviewRequest,
) -> PolygonReviewResponse:
    repo = _get_repo(request)
    poly = repo.get_polygon(poly_id)
    if poly is None:
        raise ApiProblemError(
            status=404,
            title="Polygon Not Found",
            detail=f"Poligon bahaya '{poly_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/polygon-not-found",
        )

    is_hard_neg = (
        payload.is_hard_negative
        if payload.is_hard_negative is not None
        else (payload.verdict == "rejected" or payload.corrected_class is not None)
    )
    reviewed_at = datetime.now(timezone.utc).isoformat()
    review = OperatorReview(
        review_id=f"REV-{uuid.uuid4().hex[:10].upper()}",
        poly_id=poly_id,
        verdict=payload.verdict,
        corrected_class=payload.corrected_class,
        operator_note=payload.operator_note,
        is_hard_negative=is_hard_neg,
        reviewed_at=reviewed_at,
    )
    repo.save_operator_review(review)

    updated_class = payload.corrected_class or poly.hazard_class
    return PolygonReviewResponse(
        review_id=review.review_id,
        poly_id=poly_id,
        verdict=review.verdict,
        hazard_class=updated_class,
        is_hard_negative=review.is_hard_negative,
        reviewed_at=review.reviewed_at,
    )


@router.get("/missions/{mission_id}/active-learning.zip")
def export_active_learning_zip(request: Request, mission_id: str) -> Response:
    repo = _get_repo(request)
    mission = repo.get_mission(mission_id)
    if mission is None:
        raise ApiProblemError(
            status=404,
            title="Mission Not Found",
            detail=f"Misi dengan ID '{mission_id}' tidak ditemukan.",
            problem_type="https://aeroguard.local/problems/mission-not-found",
        )

    reviews = repo.list_reviews_by_mission(mission_id)
    buf = io.BytesIO()
    metadata_records = []
    added_files: set[str] = set()

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rev in reviews:
            raw_path = Path(rev["raw_img_path"]) if rev.get("raw_img_path") else None
            arc_img = None
            if raw_path is not None and raw_path.exists() and raw_path.is_file():
                arc_img = f"images/{raw_path.name}"
                if arc_img not in added_files:
                    zf.write(raw_path, arcname=arc_img)
                    added_files.add(arc_img)

            metadata_records.append(
                {
                    "review_id": rev["review_id"],
                    "poly_id": rev["poly_id"],
                    "frame_id": rev["frame_id"],
                    "verdict": rev["verdict"],
                    "original_or_current_class": rev["hazard_class"],
                    "corrected_class": rev["corrected_class"],
                    "operator_note": rev["operator_note"],
                    "is_hard_negative": bool(rev["is_hard_negative"]),
                    "reviewed_at": rev["reviewed_at"],
                    "image_file": arc_img,
                }
            )

        manifest_payload = {
            "mission_id": mission.mission_id,
            "location_name": mission.location_name,
            "export_format": "CVAT / Label Studio Active Learning Bundle v1",
            "total_reviews": len(metadata_records),
            "hard_negatives_count": sum(1 for r in metadata_records if r["is_hard_negative"]),
            "items": metadata_records,
        }
        zf.writestr(
            "active_learning_manifest.json",
            json.dumps(manifest_payload, indent=2, ensure_ascii=False),
        )

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="active_learning_{mission_id}.zip"'
        },
    )
