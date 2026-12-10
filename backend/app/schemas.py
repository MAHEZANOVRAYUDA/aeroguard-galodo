"""Strict Pydantic v2 API contracts and RFC 7807 Problem Details models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProblemDetail(BaseModel):
    """RFC 7807 Problem Details response envelope."""

    model_config = ConfigDict(extra="forbid")

    type: str
    title: str
    status: int
    detail: str
    instance: str


class ApiProblemError(Exception):
    """Application exception rendered as RFC 7807 application/problem+json."""

    def __init__(
        self,
        *,
        status: int,
        title: str,
        detail: str,
        problem_type: str = "about:blank",
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.title = title
        self.detail = detail
        self.problem_type = problem_type


class TelemetrySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recorded_at: str | None = None
    cpu_temp_c: float | None = None
    npu_temp_c: float | None = None
    ram_used_mb: float
    ssd_free_gb: float
    battery_pct: float | None = None
    network_state: Literal["offline", "lan", "online"] = "offline"


class SyncQueueSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pending: int
    failed: int
    sent: int


class SystemHealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ONLINE", "DEGRADED", "OFFLINE"]
    app_env: Literal["laptop_dev", "rpi_field"]
    inference_backend: Literal["onnx", "hailo", "mock"]
    model_path: str
    model_version: str = "unknown"
    model_size_bytes: int = 0
    is_mvp_stub: bool = False
    temperature: float = 1.0
    camera_calibrated: bool = False
    telemetry: TelemetrySummary
    sync_queue: SyncQueueSummary
    telemetry_age_sec: int | None = None
    telemetry_stale: bool = False


class SyncQueueItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    topic: str
    payload_size_bytes: int
    status: Literal["pending", "sent", "failed"]
    retry_count: int
    created_at: str
    sent_at: str | None = None


class SyncQueueListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    items: list[SyncQueueItemResponse]


class MissionSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    name: str
    location_name: str
    flight_mode: Literal["nadir", "oblique"]
    recorded_at: str
    ingested_at: str
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
    total_flood_m2: float
    total_landslide_m2: float
    blocked_roads_count: int
    baseline_mission_id: str | None = None
    is_simulation: bool = False


class MissionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    limit: int
    offset: int
    items: list[MissionSummaryResponse]


class KeyframeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frame_id: str
    mission_id: str
    timestamp_sec: float
    lat: float
    lon: float
    alt_msl: float | None = None
    alt_agl: float
    heading_deg: float
    blur_score: float
    inference_ms: float
    raw_img_url: str
    overlay_img_url: str


class KeyframeListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    total: int
    items: list[KeyframeResponse]


class GeoJsonPolygonGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Polygon", "MultiPolygon"]
    coordinates: list[list[list[float]]] | list[list[list[list[float]]]]


class GeoJsonFeatureProperties(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hazard_class: str
    confidence_cal: float
    area_m2: float
    intersects_road: bool
    road_name: str | None = None
    frame_id: str
    review_status: Literal["pending", "confirmed", "rejected"]
    source_count: int = 1
    member_poly_ids: list[str] = Field(default_factory=list)


class GeoJsonFeature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Feature"]
    id: str
    geometry: GeoJsonPolygonGeometry
    properties: GeoJsonFeatureProperties


class GeoJsonMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    location: str
    generated_at: str
    inference_backend: str
    model_version: str
    disclaimer: str


class GeoJsonFeatureCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["FeatureCollection"]
    metadata: GeoJsonMetadata
    features: list[GeoJsonFeature]


class SimulateIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_name: str = Field(
        default="Koridor Lembah Anai, Sumatera Barat",
        min_length=3,
        max_length=160,
    )
    duration_sec: int = Field(default=5, ge=2, le=30)
    fps: int = Field(default=5, ge=1, le=15)
    scenario: Literal["galodo_event", "baseline"] = "galodo_event"


class BasemapInfoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pmtiles_available: bool
    pmtiles_url: str | None = None
    roads_available: bool
    roads_url: str | None = None
    corridor_bbox: list[float]


class SimulateIngestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
    message: str


class ChangeDeltaResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_type: Literal["NEW_LANDSLIDE", "FLOOD_EXPANSION", "CHANNEL_BLOCKAGE"]
    pixel_count: int
    area_m2: float = 0.0
    area_ratio: float
    bbox_xywh: list[int]


class ChangePairResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_frame_id: str
    current_frame_id: str
    distance_m: float
    alignment_status: Literal["ALIGNED", "UNALIGNED"]
    detector_used: Literal["AKAZE", "ORB", "NONE"]
    inliers: int
    before_img_url: str
    after_img_url: str
    before_raw_img_url: str | None = None
    after_raw_img_url: str | None = None
    warped_before_overlay_url: str | None = None
    warped_before_raw_url: str | None = None
    deltas: list[ChangeDeltaResponse]


class MissionChangesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    baseline_mission_id: str
    total_pairs: int
    aligned_pairs: int
    pairs: list[ChangePairResponse]


class PolygonReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["confirmed", "rejected"]
    corrected_class: Literal[
        "background",
        "normal_water",
        "flood_galodo",
        "landslide_scar",
        "debris_blocked_road",
        "affected_structure",
    ] | None = None
    operator_note: str | None = Field(default=None, max_length=500)
    is_hard_negative: bool | None = None
    related_poly_ids: list[str] = Field(default_factory=list)


class PolygonReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    poly_id: str
    verdict: Literal["confirmed", "rejected"]
    hazard_class: str
    is_hard_negative: bool
    reviewed_at: str


class PolygonGeometryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coordinates: list[list[list[float]]] = Field(min_length=1, max_length=16)
    related_poly_ids: list[str] = Field(default_factory=list, max_length=256)


class PolygonGeometryUpdateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poly_id: str
    area_m2: float
    centroid_lat: float
    centroid_lon: float
    intersects_road: bool
    road_name: str | None = None


class AuthStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auth_required: bool
    authenticated: bool


class OperatorLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str = Field(min_length=1, max_length=64)


class SimulatePairResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_mission_id: str
    mission_id: str
    status: str
    message: str


class DeleteSimulationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deleted_count: int


class DeleteMissionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    mission_id: str
