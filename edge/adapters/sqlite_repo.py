"""SQLite WAL repository & offline Store-and-Forward queue adapter."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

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
from edge.domain.georef import compute_deduplicated_area_m2
from edge.ports.storage_port import (
    MissionRepository,
    PayloadTooLargeError,
    SyncQueuePort,
)

DEFAULT_MAX_PAYLOAD_BYTES = 51_200  # 50 KB strict edge field budget
SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS missions (
    mission_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location_name TEXT NOT NULL,
    flight_mode TEXT NOT NULL CHECK (flight_mode IN ('nadir', 'oblique')),
    recorded_at TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    total_flood_m2 REAL NOT NULL DEFAULT 0.0,
    total_landslide_m2 REAL NOT NULL DEFAULT 0.0,
    blocked_roads_count INTEGER NOT NULL DEFAULT 0,
    baseline_mission_id TEXT NULL,
    FOREIGN KEY (baseline_mission_id) REFERENCES missions (mission_id)
);

CREATE TABLE IF NOT EXISTS media_files (
    file_id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    video_path TEXT NOT NULL,
    srt_path TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    duration_sec REAL NOT NULL,
    resolution TEXT NOT NULL,
    processed_frames INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (mission_id) REFERENCES missions (mission_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS keyframes (
    frame_id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    timestamp_sec REAL NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    alt_msl REAL NULL,
    alt_agl REAL NOT NULL,
    heading_deg REAL NOT NULL,
    blur_score REAL NOT NULL,
    raw_img_path TEXT NOT NULL,
    overlay_img_path TEXT NOT NULL,
    mask_img_path TEXT NULL,
    inference_ms REAL NOT NULL,
    FOREIGN KEY (mission_id) REFERENCES missions (mission_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS spatial_polygons (
    poly_id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    frame_id TEXT NOT NULL,
    hazard_class TEXT NOT NULL,
    confidence_cal REAL NOT NULL,
    area_m2 REAL NOT NULL,
    centroid_lat REAL NOT NULL,
    centroid_lon REAL NOT NULL,
    geojson_text TEXT NOT NULL,
    intersects_road INTEGER NOT NULL DEFAULT 0,
    road_name TEXT NULL,
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending', 'confirmed', 'rejected')),
    FOREIGN KEY (mission_id) REFERENCES missions (mission_id) ON DELETE CASCADE,
    FOREIGN KEY (frame_id) REFERENCES keyframes (frame_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS operator_reviews (
    review_id TEXT PRIMARY KEY,
    poly_id TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('confirmed', 'rejected')),
    corrected_class TEXT NULL,
    operator_note TEXT NULL,
    is_hard_negative INTEGER NOT NULL DEFAULT 0,
    reviewed_at TEXT NOT NULL,
    FOREIGN KEY (poly_id) REFERENCES spatial_polygons (poly_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sync_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_size_bytes INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    sent_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS system_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    cpu_temp_c REAL NULL,
    npu_temp_c REAL NULL,
    ram_used_mb REAL NOT NULL,
    ssd_free_gb REAL NOT NULL,
    battery_pct REAL NULL,
    network_state TEXT NOT NULL CHECK (network_state IN ('offline', 'lan', 'online'))
);

CREATE INDEX IF NOT EXISTS idx_missions_ingested_at ON missions (ingested_at DESC);
CREATE INDEX IF NOT EXISTS idx_keyframes_mission_ts ON keyframes (mission_id, timestamp_sec);
CREATE INDEX IF NOT EXISTS idx_polygons_mission ON spatial_polygons (mission_id);
CREATE INDEX IF NOT EXISTS idx_polygons_mission_area ON spatial_polygons (mission_id, area_m2 DESC);
CREATE INDEX IF NOT EXISTS idx_reviews_poly_id ON operator_reviews (poly_id);
CREATE INDEX IF NOT EXISTS idx_sync_queue_status_id ON sync_queue (status, id);
CREATE INDEX IF NOT EXISTS idx_telemetry_recorded_at ON system_telemetry (recorded_at);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SqliteRepository(MissionRepository, SyncQueuePort):
    """Single-file SQLite WAL persistence shared safely by Edge Daemon and FastAPI."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
    ) -> None:
        self._db_path = Path(db_path)
        self._max_payload_bytes = max_payload_bytes

    @property
    def db_path(self) -> Path:
        return self._db_path

    @contextmanager
    def _connect(self, *, readonly: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=5000;")
            yield conn
            if not readonly:
                conn.commit()
        except Exception:
            if not readonly:
                conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(SCHEMA_SQL)
            current_version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
            if current_version < 1:
                # Safe idempotent migration v0 -> v1 for pre-existing databases lacking mask_img_path
                cols = {
                    row["name"]
                    for row in conn.execute("PRAGMA table_info(keyframes)").fetchall()
                }
                if "mask_img_path" not in cols:
                    conn.execute("ALTER TABLE keyframes ADD COLUMN mask_img_path TEXT NULL;")
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")

    # --- Mission operations ---

    def create_mission(self, mission: Mission) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO missions (
                    mission_id, name, location_name, flight_mode,
                    recorded_at, ingested_at, status,
                    total_flood_m2, total_landslide_m2, blocked_roads_count,
                    baseline_mission_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mission.mission_id,
                    mission.name,
                    mission.location_name,
                    mission.flight_mode,
                    mission.recorded_at,
                    mission.ingested_at,
                    mission.status,
                    mission.total_flood_m2,
                    mission.total_landslide_m2,
                    mission.blocked_roads_count,
                    mission.baseline_mission_id,
                ),
            )

    def update_mission_summary(
        self,
        mission_id: str,
        status: MissionStatus,
        total_flood_m2: float,
        total_landslide_m2: float,
        blocked_roads_count: int,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE missions
                SET status = ?,
                    total_flood_m2 = ?,
                    total_landslide_m2 = ?,
                    blocked_roads_count = ?
                WHERE mission_id = ?
                """,
                (
                    status,
                    total_flood_m2,
                    total_landslide_m2,
                    blocked_roads_count,
                    mission_id,
                ),
            )

    def get_mission(self, mission_id: str) -> Mission | None:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT * FROM missions WHERE mission_id = ?",
                (mission_id,),
            ).fetchone()
        return self._row_to_mission(row) if row is not None else None

    def list_missions(
        self,
        status: MissionStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Mission]:
        with self._connect(readonly=True) as conn:
            if status is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM missions
                    WHERE status = ?
                    ORDER BY ingested_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM missions
                    ORDER BY ingested_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        return [self._row_to_mission(row) for row in rows]

    def list_missions_with_media(
        self,
        status: MissionStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[Mission, str | None]]:
        with self._connect(readonly=True) as conn:
            if status is not None:
                rows = conn.execute(
                    """
                    SELECT m.*,
                           (SELECT mf.video_path FROM media_files mf WHERE mf.mission_id = m.mission_id LIMIT 1) AS media_video_path
                    FROM missions m
                    WHERE m.status = ?
                    ORDER BY m.ingested_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.*,
                           (SELECT mf.video_path FROM media_files mf WHERE mf.mission_id = m.mission_id LIMIT 1) AS media_video_path
                    FROM missions m
                    ORDER BY m.ingested_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        return [(self._row_to_mission(row), row["media_video_path"]) for row in rows]

    def count_missions(self, status: MissionStatus | None = None) -> int:
        with self._connect(readonly=True) as conn:
            if status is not None:
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM missions WHERE status = ?",
                    (status,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM missions").fetchone()
        return int(row["cnt"]) if row is not None else 0

    # --- Media idempotency operations ---

    def record_media_file(self, media: MediaFile) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO media_files (
                    file_id, mission_id, video_path, srt_path,
                    sha256, duration_sec, resolution, processed_frames
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    media.file_id,
                    media.mission_id,
                    media.video_path,
                    media.srt_path,
                    media.sha256,
                    media.duration_sec,
                    media.resolution,
                    media.processed_frames,
                ),
            )

    def exists_media_by_sha256(self, sha256: str) -> bool:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT 1 FROM media_files WHERE sha256 = ? LIMIT 1",
                (sha256,),
            ).fetchone()
        return row is not None

    def get_media_file_by_mission(self, mission_id: str) -> MediaFile | None:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT * FROM media_files WHERE mission_id = ? LIMIT 1",
                (mission_id,),
            ).fetchone()
        if row is None:
            return None
        return MediaFile(
            file_id=row["file_id"],
            mission_id=row["mission_id"],
            video_path=row["video_path"],
            srt_path=row["srt_path"],
            sha256=row["sha256"],
            duration_sec=float(row["duration_sec"]),
            resolution=row["resolution"],
            processed_frames=int(row["processed_frames"]),
        )

    def delete_mission(self, mission_id: str) -> bool:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT 1 FROM missions WHERE mission_id = ?",
                (mission_id,),
            ).fetchone()
            if existing is None:
                return False
            conn.execute(
                "UPDATE missions SET baseline_mission_id = NULL WHERE baseline_mission_id = ?",
                (mission_id,),
            )
            conn.execute(
                """
                DELETE FROM sync_queue
                WHERE status IN ('pending', 'failed')
                  AND payload_json LIKE ?
                """,
                (f'%"mission_id":"{mission_id}"%',),
            )
            conn.execute("DELETE FROM missions WHERE mission_id = ?", (mission_id,))
        return True

    # --- Keyframe & spatial polygon operations ---

    def save_keyframe(self, keyframe: Keyframe) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO keyframes (
                    frame_id, mission_id, timestamp_sec, lat, lon,
                    alt_msl, alt_agl, heading_deg, blur_score,
                    raw_img_path, overlay_img_path, mask_img_path, inference_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    keyframe.frame_id,
                    keyframe.mission_id,
                    keyframe.timestamp_sec,
                    keyframe.lat,
                    keyframe.lon,
                    keyframe.alt_msl,
                    keyframe.alt_agl,
                    keyframe.heading_deg,
                    keyframe.blur_score,
                    keyframe.raw_img_path,
                    keyframe.overlay_img_path,
                    keyframe.mask_img_path,
                    keyframe.inference_ms,
                ),
            )

    def list_keyframes_by_mission(self, mission_id: str) -> list[Keyframe]:
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                """
                SELECT * FROM keyframes
                WHERE mission_id = ?
                ORDER BY timestamp_sec ASC
                """,
                (mission_id,),
            ).fetchall()
        return [self._row_to_keyframe(row) for row in rows]

    def save_polygon(self, polygon: HazardPolygon) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO spatial_polygons (
                    poly_id, mission_id, frame_id, hazard_class,
                    confidence_cal, area_m2, centroid_lat, centroid_lon,
                    geojson_text, intersects_road, road_name, review_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    polygon.poly_id,
                    polygon.mission_id,
                    polygon.frame_id,
                    polygon.hazard_class,
                    polygon.confidence_cal,
                    polygon.area_m2,
                    polygon.centroid_lat,
                    polygon.centroid_lon,
                    polygon.geojson_text,
                    int(polygon.intersects_road),
                    polygon.road_name,
                    polygon.review_status,
                ),
            )

    def list_polygons_by_mission(self, mission_id: str) -> list[HazardPolygon]:
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                """
                SELECT * FROM spatial_polygons
                WHERE mission_id = ?
                ORDER BY area_m2 DESC
                """,
                (mission_id,),
            ).fetchall()
        return [self._row_to_polygon(row) for row in rows]

    def get_polygon(self, poly_id: str) -> HazardPolygon | None:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT * FROM spatial_polygons WHERE poly_id = ?",
                (poly_id,),
            ).fetchone()
        return self._row_to_polygon(row) if row is not None else None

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
        with self._connect() as conn:
            target_row = conn.execute(
                "SELECT mission_id FROM spatial_polygons WHERE poly_id = ?",
                (poly_id,),
            ).fetchone()
            if target_row is None:
                return
            mission_id = str(target_row["mission_id"])

            ids_to_update = [poly_id]
            seen = {poly_id}
            for rel_id in related_poly_ids:
                if rel_id and rel_id not in seen:
                    seen.add(rel_id)
                    ids_to_update.append(rel_id)

            for pid in ids_to_update:
                conn.execute(
                    """
                    UPDATE spatial_polygons
                    SET geojson_text = ?, area_m2 = ?, centroid_lat = ?, centroid_lon = ?,
                        intersects_road = ?, road_name = ?
                    WHERE poly_id = ? AND mission_id = ?
                    """,
                    (
                        geojson_text,
                        float(area_m2),
                        float(centroid_lat),
                        float(centroid_lon),
                        int(intersects_road),
                        road_name,
                        pid,
                        mission_id,
                    ),
                )
            self._recalculate_mission_kpis_in_tx(conn, mission_id)

    def list_reviews_by_mission(self, mission_id: str) -> list[dict[str, Any]]:
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                """
                SELECT
                    r.review_id, r.poly_id, r.verdict, r.corrected_class,
                    r.operator_note, r.is_hard_negative, r.reviewed_at,
                    p.frame_id, p.hazard_class, p.area_m2, p.centroid_lat, p.centroid_lon,
                    k.raw_img_path, k.overlay_img_path, k.mask_img_path
                FROM operator_reviews r
                JOIN spatial_polygons p ON p.poly_id = r.poly_id
                LEFT JOIN keyframes k ON k.frame_id = p.frame_id
                WHERE p.mission_id = ?
                ORDER BY r.reviewed_at DESC
                """,
                (mission_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_operator_review(self, review: OperatorReview) -> None:
        self.save_operator_reviews_batch([review])

    def save_operator_reviews_batch(self, reviews: Sequence[OperatorReview]) -> None:
        if not reviews:
            return
        with self._connect() as conn:
            affected_missions: set[str] = set()
            for review in reviews:
                conn.execute(
                    """
                    INSERT INTO operator_reviews (
                        review_id, poly_id, verdict, corrected_class,
                        operator_note, is_hard_negative, reviewed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        review.review_id,
                        review.poly_id,
                        review.verdict,
                        review.corrected_class,
                        review.operator_note,
                        int(review.is_hard_negative),
                        review.reviewed_at,
                    ),
                )
                if review.corrected_class is not None:
                    conn.execute(
                        """
                        UPDATE spatial_polygons
                        SET review_status = ?, hazard_class = ?
                        WHERE poly_id = ?
                        """,
                        (review.verdict, review.corrected_class, review.poly_id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE spatial_polygons
                        SET review_status = ?
                        WHERE poly_id = ?
                        """,
                        (review.verdict, review.poly_id),
                    )

                m_row = conn.execute(
                    "SELECT mission_id FROM spatial_polygons WHERE poly_id = ?",
                    (review.poly_id,),
                ).fetchone()
                if m_row is not None:
                    affected_missions.add(str(m_row["mission_id"]))

            # Recalculate mission aggregate KPIs ONCE per affected mission
            for mission_id in affected_missions:
                self._recalculate_mission_kpis_in_tx(conn, mission_id)

    def _recalculate_mission_kpis_in_tx(
        self, conn: sqlite3.Connection, mission_id: str
    ) -> None:
        rows = conn.execute(
            """
            SELECT poly_id, hazard_class, geojson_text, intersects_road, road_name
            FROM spatial_polygons
            WHERE mission_id = ? AND review_status != 'rejected'
            """,
            (mission_id,),
        ).fetchall()

        flood_rings: list[list[list[float]]] = []
        landslide_rings: list[list[list[float]]] = []
        blocked_roads: set[str] = set()

        for row in rows:
            geom = json.loads(row["geojson_text"])
            ring = geom["coordinates"][0] if geom.get("coordinates") else []
            cls = row["hazard_class"]
            if cls == "flood_galodo" and ring:
                flood_rings.append(ring)
            elif cls == "landslide_scar" and ring:
                landslide_rings.append(ring)
            if bool(row["intersects_road"]):
                blocked_roads.add(row["road_name"] or row["poly_id"])

        total_flood = compute_deduplicated_area_m2(flood_rings)
        total_landslide = compute_deduplicated_area_m2(landslide_rings)
        conn.execute(
            """
            UPDATE missions
            SET total_flood_m2 = ?,
                total_landslide_m2 = ?,
                blocked_roads_count = ?
            WHERE mission_id = ?
            """,
            (total_flood, total_landslide, len(blocked_roads), mission_id),
        )

    # --- Telemetry operations ---

    def record_telemetry(self, telemetry: SystemTelemetry) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO system_telemetry (
                    recorded_at, cpu_temp_c, npu_temp_c,
                    ram_used_mb, ssd_free_gb, battery_pct, network_state
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telemetry.recorded_at,
                    telemetry.cpu_temp_c,
                    telemetry.npu_temp_c,
                    telemetry.ram_used_mb,
                    telemetry.ssd_free_gb,
                    telemetry.battery_pct,
                    telemetry.network_state,
                ),
            )
            return int(cursor.lastrowid)

    def get_latest_telemetry(self) -> SystemTelemetry | None:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT * FROM system_telemetry ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return SystemTelemetry(
            id=int(row["id"]),
            recorded_at=row["recorded_at"],
            cpu_temp_c=float(row["cpu_temp_c"]) if row["cpu_temp_c"] is not None else None,
            npu_temp_c=float(row["npu_temp_c"]) if row["npu_temp_c"] is not None else None,
            ram_used_mb=float(row["ram_used_mb"]),
            ssd_free_gb=float(row["ssd_free_gb"]),
            battery_pct=float(row["battery_pct"]) if row["battery_pct"] is not None else None,
            network_state=row["network_state"],
        )

    # --- Offline Store-and-Forward Queue operations ---

    def enqueue(self, topic: str, payload: dict[str, Any]) -> SyncQueueItem:
        payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        payload_size_bytes = len(payload_json.encode("utf-8"))
        if payload_size_bytes > self._max_payload_bytes:
            raise PayloadTooLargeError(
                f"Sync payload ({payload_size_bytes} bytes) exceeds limit of "
                f"{self._max_payload_bytes} bytes."
            )

        created_at = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sync_queue (
                    topic, payload_json, payload_size_bytes,
                    status, retry_count, created_at, sent_at
                ) VALUES (?, ?, ?, 'pending', 0, ?, NULL)
                """,
                (topic, payload_json, payload_size_bytes, created_at),
            )
            item_id = int(cursor.lastrowid)

        return SyncQueueItem(
            id=item_id,
            topic=topic,
            payload_json=payload_json,
            payload_size_bytes=payload_size_bytes,
            status="pending",
            retry_count=0,
            created_at=created_at,
            sent_at=None,
        )

    def fetch_pending(
        self,
        limit: int = 50,
        include_failed: bool = False,
    ) -> list[SyncQueueItem]:
        with self._connect(readonly=True) as conn:
            if include_failed:
                rows = conn.execute(
                    """
                    SELECT * FROM sync_queue
                    WHERE status IN ('pending', 'failed')
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM sync_queue
                    WHERE status = 'pending'
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [self._row_to_sync_item(row) for row in rows]

    def mark_sent(self, item_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE sync_queue
                SET status = 'sent', sent_at = ?
                WHERE id = ?
                """,
                (_utc_now_iso(), item_id),
            )

    def mark_failed(self, item_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE sync_queue
                SET status = 'failed', retry_count = retry_count + 1
                WHERE id = ?
                """,
                (item_id,),
            )

    def flush_pending(
        self,
        sender: Callable[[SyncQueueItem], bool],
        limit: int = 50,
        include_failed: bool = False,
    ) -> dict[str, int]:
        items = self.fetch_pending(limit=limit, include_failed=include_failed)
        sent_count = 0
        failed_count = 0

        for item in items:
            assert item.id is not None
            try:
                ok = bool(sender(item))
            except Exception:
                ok = False

            if ok:
                self.mark_sent(item.id)
                sent_count += 1
            else:
                self.mark_failed(item.id)
                failed_count += 1

        return {"sent": sent_count, "failed": failed_count}

    def list_queue(
        self,
        status: SyncStatus | None = None,
        limit: int = 100,
    ) -> list[SyncQueueItem]:
        with self._connect(readonly=True) as conn:
            if status is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM sync_queue
                    WHERE status = ?
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM sync_queue
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [self._row_to_sync_item(row) for row in rows]

    def count_queue_by_status(self) -> dict[str, int]:
        counts = {"pending": 0, "failed": 0, "sent": 0}
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM sync_queue GROUP BY status"
            ).fetchall()
        for row in rows:
            key = str(row["status"])
            if key in counts:
                counts[key] = int(row["cnt"])
        return counts

    def count_queue(self, status: SyncStatus | None = None) -> int:
        with self._connect(readonly=True) as conn:
            if status is not None:
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM sync_queue WHERE status = ?",
                    (status,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM sync_queue").fetchone()
        return int(row["cnt"]) if row is not None else 0

    # --- Row mappers ---

    @staticmethod
    def _row_to_keyframe(row: sqlite3.Row) -> Keyframe:
        keys = row.keys()
        return Keyframe(
            frame_id=row["frame_id"],
            mission_id=row["mission_id"],
            timestamp_sec=float(row["timestamp_sec"]),
            lat=float(row["lat"]),
            lon=float(row["lon"]),
            alt_msl=float(row["alt_msl"]) if row["alt_msl"] is not None else None,
            alt_agl=float(row["alt_agl"]),
            heading_deg=float(row["heading_deg"]),
            blur_score=float(row["blur_score"]),
            raw_img_path=row["raw_img_path"],
            overlay_img_path=row["overlay_img_path"],
            mask_img_path=row["mask_img_path"] if "mask_img_path" in keys else None,
            inference_ms=float(row["inference_ms"]),
        )

    @staticmethod
    def _row_to_polygon(row: sqlite3.Row) -> HazardPolygon:
        return HazardPolygon(
            poly_id=row["poly_id"],
            mission_id=row["mission_id"],
            frame_id=row["frame_id"],
            hazard_class=row["hazard_class"],
            confidence_cal=float(row["confidence_cal"]),
            area_m2=float(row["area_m2"]),
            centroid_lat=float(row["centroid_lat"]),
            centroid_lon=float(row["centroid_lon"]),
            geojson_text=row["geojson_text"],
            intersects_road=bool(row["intersects_road"]),
            road_name=row["road_name"],
            review_status=row["review_status"],
        )

    @staticmethod
    def _row_to_mission(row: sqlite3.Row) -> Mission:
        return Mission(
            mission_id=row["mission_id"],
            name=row["name"],
            location_name=row["location_name"],
            flight_mode=row["flight_mode"],
            recorded_at=row["recorded_at"],
            ingested_at=row["ingested_at"],
            status=row["status"],
            total_flood_m2=float(row["total_flood_m2"]),
            total_landslide_m2=float(row["total_landslide_m2"]),
            blocked_roads_count=int(row["blocked_roads_count"]),
            baseline_mission_id=row["baseline_mission_id"],
        )

    @staticmethod
    def _row_to_sync_item(row: sqlite3.Row) -> SyncQueueItem:
        return SyncQueueItem(
            id=int(row["id"]),
            topic=row["topic"],
            payload_json=row["payload_json"],
            payload_size_bytes=int(row["payload_size_bytes"]),
            status=row["status"],
            retry_count=int(row["retry_count"]),
            created_at=row["created_at"],
            sent_at=row["sent_at"],
        )
