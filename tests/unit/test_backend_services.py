"""Unit tests for Task P5: Backend schemas, CSV injection sanitization, and PDF report generation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.routers.reports import _csv_safe
from backend.app.schemas import SimulatePairResponse
from backend.app.services.pdf_report import generate_mission_sitrep_pdf
from edge.domain.entities import Mission


def test_csv_safe_neutralizes_formula_injection() -> None:
    assert _csv_safe("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert _csv_safe("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert _csv_safe("-1+1") == "'-1+1"
    assert _csv_safe("@SUM(1,1)") == "'@SUM(1,1)"
    assert _csv_safe("Jalan Raya Padang-Bukittinggi") == "Jalan Raya Padang-Bukittinggi"
    assert _csv_safe("") == ""


def test_schemas_enforce_extra_forbid() -> None:
    with pytest.raises(ValidationError):
        SimulatePairResponse(
            baseline_mission_id="B1",
            mission_id="M1",
            status="COMPLETED",
            message="ok",
            unexpected="boom",  # type: ignore[call-arg]
        )


def test_generate_mission_sitrep_pdf_produces_valid_pdf_bytes() -> None:
    mission = Mission(
        mission_id="MSN-TEST-01",
        name="Uji Lembah Anai",
        location_name="Lembah Anai, Sumatera Barat",
        flight_mode="nadir",
        recorded_at="2026-12-10T03:00:00Z",
        ingested_at="2026-12-10T03:01:00Z",
        status="COMPLETED",
        total_flood_m2=150.5,
        total_landslide_m2=40.0,
        blocked_roads_count=1,
    )
    pdf_bytes = generate_mission_sitrep_pdf(
        mission=mission,
        polygons=[],
        keyframes=[],
        model_version="galodo-seg-mvp-v0.1",
        temperature=1.25,
        is_mvp_stub=True,
        camera_calibrated=False,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000
