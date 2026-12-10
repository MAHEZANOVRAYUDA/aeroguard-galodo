"""System health & offline SQLite Store-and-Forward queue endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
import hmac
import json
from pathlib import Path
from typing import Literal

import psutil
from fastapi import APIRouter, Depends, Query, Request, Response

from backend.app.dependencies import (
    OPERATOR_COOKIE_NAME,
    check_login_rate_limit,
    compute_operator_cookie_value,
    get_repo,
    get_settings,
    get_sync_queue,
    is_operator_authenticated,
    record_failed_login,
    require_operator,
    reset_login_rate_limit,
    revoke_operator_token,
)
from backend.app.schemas import (
    ApiProblemError,
    AuthStatusResponse,
    OperatorLoginRequest,
    SyncQueueItemResponse,
    SyncQueueListResponse,
    SyncQueueSummary,
    SystemHealthResponse,
    TelemetrySummary,
)
from edge.config import EdgeSettings
from edge.ports.storage_port import MissionRepository, SyncQueuePort

router = APIRouter(prefix="/api/v1", tags=["system"])


def _read_lightweight_telemetry(storage_dir: Path) -> TelemetrySummary:
    """Collect RAM, SSD, and Linux thermal telemetry without importing OpenCV/ONNX."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process()
    ram_used_mb = round(proc.memory_info().rss / (1024.0 * 1024.0), 2)
    disk = psutil.disk_usage(str(storage_dir.resolve()))
    ssd_free_gb = round(disk.free / (1024.0 ** 3), 2)

    cpu_temp_c: float | None = None
    thermal_file = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_file.exists():
        try:
            cpu_temp_c = round(float(thermal_file.read_text(encoding="utf-8").strip()) / 1000.0, 1)
        except Exception:
            cpu_temp_c = None

    return TelemetrySummary(
        recorded_at=datetime.now(timezone.utc).isoformat(),
        cpu_temp_c=cpu_temp_c,
        npu_temp_c=None,
        ram_used_mb=ram_used_mb,
        ssd_free_gb=ssd_free_gb,
        battery_pct=None,
        network_state="offline",
    )


@router.get("/system/health", response_model=SystemHealthResponse)
def get_system_health(
    repo: MissionRepository = Depends(get_repo),
    sync_queue: SyncQueuePort = Depends(get_sync_queue),
    settings: EdgeSettings = Depends(get_settings),
) -> SystemHealthResponse:
    live_telemetry = _read_lightweight_telemetry(settings.storage_dir)
    latest = repo.get_latest_telemetry()
    telemetry_age_sec: int | None = None
    telemetry_stale = False

    if latest is not None and latest.recorded_at:
        try:
            recorded_dt = datetime.fromisoformat(latest.recorded_at.replace("Z", "+00:00"))
            age = int(max(0.0, (datetime.now(timezone.utc) - recorded_dt).total_seconds()))
            telemetry_age_sec = age
            telemetry_stale = age > 180
        except Exception:
            telemetry_stale = True

    if latest is None or telemetry_stale:
        telemetry = TelemetrySummary(
            recorded_at=live_telemetry.recorded_at,
            cpu_temp_c=live_telemetry.cpu_temp_c,
            npu_temp_c=None,
            ram_used_mb=live_telemetry.ram_used_mb,
            ssd_free_gb=live_telemetry.ssd_free_gb,
            battery_pct=latest.battery_pct if latest is not None else None,
            network_state=latest.network_state if latest is not None else "offline",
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

    counts = sync_queue.count_queue_by_status()

    status: Literal["ONLINE", "DEGRADED", "OFFLINE"] = "ONLINE"
    if settings.inference_backend != "mock" and not settings.model_path.exists():
        status = "DEGRADED"

    model_size_bytes = settings.model_path.stat().st_size if settings.model_path.exists() else 0
    is_mvp_stub = settings.inference_backend != "mock" and (0 < model_size_bytes < 10_240)
    model_version = "unknown"
    temperature = 1.0
    if settings.model_manifest_path.exists():
        try:
            mf = json.loads(settings.model_manifest_path.read_text(encoding="utf-8"))
            model_version = str(mf.get("model_version", "unknown"))
            temperature = float(mf.get("temperature", 1.0))
        except Exception:
            pass

    camera_calibrated = False
    if settings.camera_intrinsics_path.exists():
        try:
            ci = json.loads(settings.camera_intrinsics_path.read_text(encoding="utf-8"))
            camera_calibrated = bool(ci.get("is_calibrated", False))
        except Exception:
            pass

    return SystemHealthResponse(
        status=status,
        app_env=settings.app_env,
        inference_backend=settings.inference_backend,
        model_path=str(settings.model_path),
        model_version=model_version,
        model_size_bytes=model_size_bytes,
        is_mvp_stub=is_mvp_stub,
        temperature=temperature,
        camera_calibrated=camera_calibrated,
        telemetry=telemetry,
        sync_queue=SyncQueueSummary(
            pending=counts["pending"],
            failed=counts["failed"],
            sent=counts["sent"],
        ),
        telemetry_age_sec=telemetry_age_sec,
        telemetry_stale=telemetry_stale,
    )


@router.get("/sync/queue", response_model=SyncQueueListResponse, dependencies=[Depends(require_operator)])
def get_sync_queue_items(
    sync_queue: SyncQueuePort = Depends(get_sync_queue),
    status: Literal["pending", "sent", "failed"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> SyncQueueListResponse:
    rows = sync_queue.list_queue(status=status, limit=limit)
    total = sync_queue.count_queue(status=status)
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
    return SyncQueueListResponse(total=total, items=items)


@router.get("/auth/status", response_model=AuthStatusResponse)
def get_auth_status(
    request: Request,
    settings: EdgeSettings = Depends(get_settings),
) -> AuthStatusResponse:
    required = bool(settings.operator_pin.strip())
    return AuthStatusResponse(
        auth_required=required,
        authenticated=is_operator_authenticated(request, settings),
    )


@router.post("/auth/login", response_model=AuthStatusResponse)
def login_operator(
    request: Request,
    response: Response,
    payload: OperatorLoginRequest,
    settings: EdgeSettings = Depends(get_settings),
) -> AuthStatusResponse:
    pin = settings.operator_pin.strip()
    if not pin:
        return AuthStatusResponse(auth_required=False, authenticated=True)
    client_host = request.client.host if request.client else "unknown"
    client_key = f"{id(request.app)}:{client_host}"
    check_login_rate_limit(client_key)
    if not hmac.compare_digest(payload.pin.strip(), pin):
        record_failed_login(client_key)
        raise ApiProblemError(
            status=401,
            title="PIN Operator Salah",
            detail="PIN yang dimasukkan tidak cocok dengan konfigurasi posko.",
            problem_type="https://aeroguard.local/problems/invalid-operator-pin",
        )
    reset_login_rate_limit(client_key)
    token = compute_operator_cookie_value(pin)
    response.set_cookie(
        key=OPERATOR_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        max_age=12 * 3600,
        path="/",
    )
    return AuthStatusResponse(auth_required=True, authenticated=True)


@router.post("/auth/logout", response_model=AuthStatusResponse)
def logout_operator(
    request: Request,
    response: Response,
    settings: EdgeSettings = Depends(get_settings),
) -> AuthStatusResponse:
    token = request.cookies.get(OPERATOR_COOKIE_NAME, "")
    revoke_operator_token(token)
    response.delete_cookie(key=OPERATOR_COOKIE_NAME, path="/", samesite="strict")
    required = bool(settings.operator_pin.strip())
    return AuthStatusResponse(auth_required=required, authenticated=not required)
