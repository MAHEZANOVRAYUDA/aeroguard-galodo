"""Hexagonal storage and offline store-and-forward queue ports."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Any

from edge.domain.entities import (
    HazardPolygon,
    Keyframe,
    MediaFile,
    Mission,
    MissionStatus,
    OperatorReview,
    SyncQueueItem,
    SyncStatus,
    SystemTelemetry,
)


class PayloadTooLargeError(ValueError):
    """Raised when an offline sync payload exceeds the configured byte limit."""


class MissionRepository(ABC):
    @abstractmethod
    def initialize(self) -> None:
        """Create schema and ensure storage engine invariants."""

    @abstractmethod
    def create_mission(self, mission: Mission) -> None:
        """Persist a new survey mission record."""

    @abstractmethod
    def update_mission_summary(
        self,
        mission_id: str,
        status: MissionStatus,
        total_flood_m2: float,
        total_landslide_m2: float,
        blocked_roads_count: int,
    ) -> None:
        """Update aggregate metrics and lifecycle status for a mission."""

    @abstractmethod
    def get_mission(self, mission_id: str) -> Mission | None:
        """Fetch a mission by its primary identifier."""

    @abstractmethod
    def list_missions(
        self,
        status: MissionStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Mission]:
        """List missions ordered by most recent ingestion first."""

    @abstractmethod
    def list_missions_with_media(
        self,
        status: MissionStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[Mission, str | None]]:
        """List missions joined with primary video_path in a single query (eliminates N+1)."""

    @abstractmethod
    def count_missions(self, status: MissionStatus | None = None) -> int:
        """Return total number of missions matching optional status filter."""

    @abstractmethod
    def record_media_file(self, media: MediaFile) -> None:
        """Persist source video/.SRT metadata with SHA-256 uniqueness."""

    @abstractmethod
    def exists_media_by_sha256(self, sha256: str) -> bool:
        """Return True if a media file with the given SHA-256 was already processed."""

    @abstractmethod
    def get_media_file_by_mission(self, mission_id: str) -> MediaFile | None:
        """Fetch primary media file metadata associated with a mission."""

    @abstractmethod
    def delete_mission(self, mission_id: str) -> bool:
        """Delete a mission and all dependent keyframes, polygons, reviews, and media records."""

    @abstractmethod
    def save_keyframe(self, keyframe: Keyframe) -> None:
        """Persist an extracted sharp keyframe and its telemetry."""

    @abstractmethod
    def list_keyframes_by_mission(self, mission_id: str) -> list[Keyframe]:
        """Return all keyframes belonging to a mission ordered by timestamp."""

    @abstractmethod
    def save_polygon(self, polygon: HazardPolygon) -> None:
        """Persist a projected georeferenced hazard polygon."""

    @abstractmethod
    def list_polygons_by_mission(self, mission_id: str) -> list[HazardPolygon]:
        """Return all projected hazard polygons for a mission."""

    @abstractmethod
    def get_polygon(self, poly_id: str) -> HazardPolygon | None:
        """Fetch a single hazard polygon by its identifier."""

    @abstractmethod
    def update_polygon_geometry(
        self,
        poly_id: str,
        *,
        geojson_text: str,
        area_m2: float,
        centroid_lat: float,
        centroid_lon: float,
        intersects_road: bool,
        road_name: str | None,
        related_poly_ids: Sequence[str] = (),
    ) -> None:
        """Update polygon geometry/area/centroid (and siblings if consolidated) and recalculate mission KPIs."""

    @abstractmethod
    def list_reviews_by_mission(self, mission_id: str) -> list[dict[str, Any]]:
        """Return all operator review records joined with polygon & keyframe metadata."""

    @abstractmethod
    def save_operator_review(self, review: OperatorReview) -> None:
        """Persist a human-in-the-loop review, update polygon status, and recalculate mission KPIs."""

    @abstractmethod
    def save_operator_reviews_batch(self, reviews: Sequence[OperatorReview]) -> None:
        """Persist multiple operator reviews in a single atomic transaction and recalculate KPIs once."""

    @abstractmethod
    def record_telemetry(self, telemetry: SystemTelemetry) -> int:
        """Record a system health snapshot and return its row id."""

    @abstractmethod
    def get_latest_telemetry(self) -> SystemTelemetry | None:
        """Return the most recent system health telemetry snapshot."""


class SyncQueuePort(ABC):
    @abstractmethod
    def enqueue(self, topic: str, payload: dict[str, Any]) -> SyncQueueItem:
        """Serialize and persist a payload (< 50 KB) into the offline queue."""

    @abstractmethod
    def fetch_pending(self, limit: int = 50, include_failed: bool = False) -> list[SyncQueueItem]:
        """Fetch queued payloads in FIFO order."""

    @abstractmethod
    def mark_sent(self, item_id: int) -> None:
        """Mark a queued item as successfully delivered."""

    @abstractmethod
    def mark_failed(self, item_id: int) -> None:
        """Increment retry counter and mark a queued item as failed."""

    @abstractmethod
    def flush_pending(
        self,
        sender: Callable[[SyncQueueItem], bool],
        limit: int = 50,
        include_failed: bool = False,
    ) -> dict[str, int]:
        """Attempt delivery of pending items using sender callable."""

    @abstractmethod
    def list_queue(
        self,
        status: SyncStatus | None = None,
        limit: int = 100,
    ) -> list[SyncQueueItem]:
        """List queue items optionally filtered by delivery status."""

    @abstractmethod
    def count_queue_by_status(self) -> dict[str, int]:
        """Return aggregate counts grouped by status ('pending', 'failed', 'sent')."""

    @abstractmethod
    def count_queue(self, status: SyncStatus | None = None) -> int:
        """Return total number of sync queue items matching optional status filter."""
