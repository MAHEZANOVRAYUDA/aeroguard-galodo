"""System health & offline SQLite Store-and-Forward queue endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request

from backend.app.schemas import (
    SyncQueueItemResponse,
    SyncQueueListResponse,
    SyncQueueSummary,
    SystemHealthResponse,
    TelemetrySummary,
)
from edge.adapters.sqlite_repo import SqliteRepository
from edge.config import EdgeSettings
from edge.main_edge import collect_system_telemetry

router = APIRouter(prefix="/api/v1", tags=["system"])


def _get_repo(request: Request) -> SqliteRepository:
    return request.app.state.repo


def _get_settings(request: Request) -> EdgeSettings:
    return request.app.state.settings


@router.get("/system/health", response_model=SystemHealthResponse)
def get_system_health(request: Request) -> SystemHealthResponse:
    repo = _get_repo(request)
    settings = _get_settings(request)

    latest = repo.get_latest_telemetry()
    if latest is None:
        live = collect_system_telemetry(settings.storage_dir, network_state="offline")
        telemetry = TelemetrySummary(
            recorded_at=live.recorded_at,
            cpu_temp_c=live.cpu_temp_c,
            npu_temp_c=live.npu_temp_c,
            ram_used_mb=live.ram_used_mb,
            ssd_free_gb=live.ssd_free_gb,
            battery_pct=live.battery_pct,
            network_state=live.network_state,
        )
    else:
        telemetry = TelemetrySummary(
            recorded_at=latest.recorded_at,
            cpu_temp_c=latest.cpu_temp_c,
            npu_temp_c=latest.npu_temp_c,
            ram_used_mb=latest.ram_used_mb,
            ssd_free_gb=latest.ssd_free_gb,
            battery_pct=latest.battery_pct,
            network_state=latest.network_state,
        )

    pending_cnt = len(repo.list_queue(status="pending", limit=1000))
    failed_cnt = len(repo.list_queue(status="failed", limit=1000))
    sent_cnt = len(repo.list_queue(status="sent", limit=1000))

    status: Literal["ONLINE", "DEGRADED", "OFFLINE"] = "ONLINE"
    if settings.inference_backend != "mock" and not settings.model_path.exists():
        status = "DEGRADED"

    return SystemHealthResponse(
        status=status,
        app_env=settings.app_env,
        inference_backend=settings.inference_backend,
        model_path=str(settings.model_path),
        telemetry=telemetry,
        sync_queue=SyncQueueSummary(
            pending=pending_cnt,
            failed=failed_cnt,
            sent=sent_cnt,
        ),
    )


@router.get("/sync/queue", response_model=SyncQueueListResponse)
def get_sync_queue(
    request: Request,
    status: Literal["pending", "sent", "failed"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> SyncQueueListResponse:
    repo = _get_repo(request)
    rows = repo.list_queue(status=status, limit=limit)
    items = [
        SyncQueueItemResponse(
            id=int(row.id or 0),
            topic=row.topic,
            payload_size_bytes=row.payload_size_bytes,
            status=row.status,
            retry_count=row.retry_count,
            created_at=row.created_at,
            sent_at=row.sent_at,
        )
        for row in rows
    ]
    return SyncQueueListResponse(total=len(items), items=items)
