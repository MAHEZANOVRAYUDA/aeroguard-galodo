"""Pure domain entities and Galodo 6-class hazard taxonomy.

Zero external hardware, web framework, or database dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Literal


class HazardClass(IntEnum):
    """Canonical 6-class segmentation taxonomy for West Sumatra Galodo."""

    BACKGROUND = 0
    NORMAL_WATER = 1
    FLOOD_GALODO = 2
    LANDSLIDE_SCAR = 3
    DEBRIS_BLOCKED_ROAD = 4
    AFFECTED_STRUCTURE = 5


HAZARD_CLASS_NAMES: dict[HazardClass, str] = {
    HazardClass.BACKGROUND: "background",
    HazardClass.NORMAL_WATER: "normal_water",
    HazardClass.FLOOD_GALODO: "flood_galodo",
    HazardClass.LANDSLIDE_SCAR: "landslide_scar",
    HazardClass.DEBRIS_BLOCKED_ROAD: "debris_blocked_road",
    HazardClass.AFFECTED_STRUCTURE: "affected_structure",
}

HAZARD_CLASS_COLORS: dict[HazardClass, str] = {
    HazardClass.BACKGROUND: "#64748B",
    HazardClass.NORMAL_WATER: "#0284C7",
    HazardClass.FLOOD_GALODO: "#EA580C",
    HazardClass.LANDSLIDE_SCAR: "#DC2626",
    HazardClass.DEBRIS_BLOCKED_ROAD: "#9333EA",
    HazardClass.AFFECTED_STRUCTURE: "#EAB308",
}

FlightMode = Literal["nadir", "oblique"]
MissionStatus = Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
ReviewStatus = Literal["pending", "confirmed", "rejected"]
SyncStatus = Literal["pending", "sent", "failed"]
NetworkState = Literal["offline", "lan", "online"]


@dataclass(frozen=True)
class Mission:
    mission_id: str
    name: str
    location_name: str
    flight_mode: FlightMode
    recorded_at: str
    ingested_at: str
    status: MissionStatus = "PENDING"
    total_flood_m2: float = 0.0
    total_landslide_m2: float = 0.0
    blocked_roads_count: int = 0
    baseline_mission_id: str | None = None


@dataclass(frozen=True)
class MediaFile:
    file_id: str
    mission_id: str
    video_path: str
    srt_path: str
    sha256: str
    duration_sec: float
    resolution: str
    processed_frames: int = 0


@dataclass(frozen=True)
class Keyframe:
    frame_id: str
    mission_id: str
    timestamp_sec: float
    lat: float
    lon: float
    alt_msl: float | None
    alt_agl: float
    heading_deg: float
    blur_score: float
    raw_img_path: str
    overlay_img_path: str
    inference_ms: float
    mask_img_path: str | None = None


@dataclass(frozen=True)
class HazardPolygon:
    poly_id: str
    mission_id: str
    frame_id: str
    hazard_class: str
    confidence_cal: float
    area_m2: float
    centroid_lat: float
    centroid_lon: float
    geojson_text: str
    intersects_road: bool = False
    road_name: str | None = None
    review_status: ReviewStatus = "pending"


@dataclass(frozen=True)
class OperatorReview:
    review_id: str
    poly_id: str
    verdict: Literal["confirmed", "rejected"]
    corrected_class: str | None
    operator_note: str | None
    is_hard_negative: bool
    reviewed_at: str


@dataclass(frozen=True)
class SyncQueueItem:
    id: int | None
    topic: str
    payload_json: str
    payload_size_bytes: int
    status: SyncStatus
    retry_count: int
    created_at: str
    sent_at: str | None = None


@dataclass(frozen=True)
class SystemTelemetry:
    recorded_at: str
    cpu_temp_c: float | None
    npu_temp_c: float | None
    ram_used_mb: float
    ssd_free_gb: float
    battery_pct: float | None
    network_state: NetworkState
    id: int | None = None
