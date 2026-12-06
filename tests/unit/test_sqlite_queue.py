"""Unit tests for Task 1: Fail-fast Pydantic config, domain entities, and SQLite WAL Store-and-Forward."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from edge.adapters.sqlite_repo import PayloadTooLargeError, SqliteRepository
from edge.config import EdgeSettings, load_settings
from edge.domain.entities import (
    HAZARD_CLASS_COLORS,
    HAZARD_CLASS_NAMES,
    HazardClass,
    HazardPolygon,
    Keyframe,
    MediaFile,
    Mission,
    OperatorReview,
    SystemTelemetry,
)

EXPECTED_TABLES = {
    "missions",
    "media_files",
    "keyframes",
    "spatial_polygons",
    "operator_reviews",
    "sync_queue",
    "system_telemetry",
}


class TestEdgeSettingsFailFast:
    def test_loads_valid_defaults_for_laptop_dev(self) -> None:
        settings = EdgeSettings(_env_file=None)
        assert settings.app_env == "laptop_dev"
        assert settings.inference_backend == "onnx"
        assert settings.enable_clahe is True
        assert settings.blur_variance_threshold == 80.0
        assert settings.min_gps_step_meters == 8.0
        assert settings.api_port == 8000
        assert settings.remote_sync_url is None

    def test_rejects_unknown_inference_backend(self) -> None:
        with pytest.raises(ValidationError):
            EdgeSettings(_env_file=None, inference_backend="tensorflow")  # type: ignore[arg-type]

    def test_rejects_mismatched_model_extension_for_hailo_backend(self) -> None:
        with pytest.raises(ValidationError, match=r"\.hef"):
            EdgeSettings(
                _env_file=None,
                inference_backend="hailo",
                model_path=Path("models/galodo_seg.onnx"),
            )

    def test_rejects_mismatched_model_extension_for_onnx_backend(self) -> None:
        with pytest.raises(ValidationError, match=r"\.onnx"):
            EdgeSettings(
                _env_file=None,
                inference_backend="onnx",
                model_path=Path("models/galodo_seg.hef"),
            )

    def test_allows_any_model_path_for_mock_backend(self) -> None:
        settings = EdgeSettings(
            _env_file=None,
            inference_backend="mock",
            model_path=Path("models/dummy.mock"),
        )
        assert settings.inference_backend == "mock"

    def test_rejects_invalid_port_and_thresholds(self) -> None:
        with pytest.raises(ValidationError):
            EdgeSettings(_env_file=None, api_port=70000)

        with pytest.raises(ValidationError):
            EdgeSettings(_env_file=None, blur_variance_threshold=-5.0)

        with pytest.raises(ValidationError):
            EdgeSettings(_env_file=None, min_gps_step_meters=0.0)

    def test_normalizes_empty_remote_sync_url_and_rejects_invalid_scheme(self) -> None:
        empty_url = EdgeSettings(_env_file=None, remote_sync_url="   ")
        assert empty_url.remote_sync_url is None

        valid_url = EdgeSettings(_env_file=None, remote_sync_url="https://bpbd.sumbar.go.id/api/sync")
        assert valid_url.remote_sync_url == "https://bpbd.sumbar.go.id/api/sync"

        with pytest.raises(ValidationError, match="http://"):
            EdgeSettings(_env_file=None, remote_sync_url="ftp://invalid.local/sync")

    def test_validate_runtime_paths_fails_fast_when_strict_and_model_missing(
        self, tmp_path: Path
    ) -> None:
        settings = load_settings(
            _env_file=None,
            inference_backend="onnx",
            model_path=tmp_path / "missing_model.onnx",
            model_manifest_path=tmp_path / "missing_manifest.json",
            camera_intrinsics_path=tmp_path / "missing_intrinsics.json",
        )
        with pytest.raises(FileNotFoundError, match="missing_model.onnx"):
            settings.validate_runtime_paths(require_model=True)


class TestDomainTaxonomy:
    def test_six_galodo_hazard_classes_match_design_spec(self) -> None:
        assert len(HazardClass) == 6
        assert HAZARD_CLASS_NAMES[HazardClass.BACKGROUND] == "background"
        assert HAZARD_CLASS_NAMES[HazardClass.NORMAL_WATER] == "normal_water"
        assert HAZARD_CLASS_NAMES[HazardClass.FLOOD_GALODO] == "flood_galodo"
        assert HAZARD_CLASS_NAMES[HazardClass.LANDSLIDE_SCAR] == "landslide_scar"
        assert HAZARD_CLASS_NAMES[HazardClass.DEBRIS_BLOCKED_ROAD] == "debris_blocked_road"
        assert HAZARD_CLASS_NAMES[HazardClass.AFFECTED_STRUCTURE] == "affected_structure"
        assert HAZARD_CLASS_COLORS[HazardClass.FLOOD_GALODO] == "#EA580C"
        assert HAZARD_CLASS_COLORS[HazardClass.LANDSLIDE_SCAR] == "#DC2626"


class TestSqliteWalAndStoreAndForward:
    def test_initializes_seven_tables_in_wal_mode(self, tmp_path: Path) -> None:
        db_path = tmp_path / "nested" / "aeroguard.db"
        repo = SqliteRepository(db_path)
        repo.initialize()

        assert db_path.exists()
        with sqlite3.connect(db_path) as conn:
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
                ).fetchall()
            }

        assert journal_mode.lower() == "wal"
        assert EXPECTED_TABLES.issubset(tables)

    def test_persists_mission_media_keyframe_polygon_review_and_telemetry(
        self, tmp_path: Path
    ) -> None:
        repo = SqliteRepository(tmp_path / "aeroguard.db")
        repo.initialize()
        now = datetime.now(timezone.utc).isoformat()

        mission = Mission(
            mission_id="MSN-20260812-001",
            name="Survei Koridor Lembah Anai",
            location_name="Lembah Anai, Sumatera Barat",
            flight_mode="nadir",
            recorded_at=now,
            ingested_at=now,
            status="PROCESSING",
        )
        repo.create_mission(mission)
        loaded_mission = repo.get_mission("MSN-20260812-001")
        assert loaded_mission is not None
        assert loaded_mission.location_name == "Lembah Anai, Sumatera Barat"

        media = MediaFile(
            file_id="FILE-001",
            mission_id=mission.mission_id,
            video_path="data/incoming/lembah_anai.mp4",
            srt_path="data/incoming/lembah_anai.srt",
            sha256="a" * 64,
            duration_sec=10.0,
            resolution="1920x1080",
            processed_frames=5,
        )
        repo.record_media_file(media)
        assert repo.exists_media_by_sha256("a" * 64) is True
        assert repo.exists_media_by_sha256("b" * 64) is False

        with pytest.raises(sqlite3.IntegrityError):
            repo.record_media_file(
                MediaFile(
                    file_id="FILE-002",
                    mission_id=mission.mission_id,
                    video_path="data/incoming/duplicate.mp4",
                    srt_path="data/incoming/duplicate.srt",
                    sha256="a" * 64,
                    duration_sec=10.0,
                    resolution="1920x1080",
                    processed_frames=5,
                )
            )

        keyframe = Keyframe(
            frame_id="FRM-0001",
            mission_id=mission.mission_id,
            timestamp_sec=1.5,
            lat=-0.478215,
            lon=100.341892,
            alt_msl=412.5,
            alt_agl=70.2,
            heading_deg=45.0,
            blur_score=142.3,
            raw_img_path="data/storage/raw/frm_0001.jpg",
            overlay_img_path="data/storage/overlay/frm_0001.jpg",
            inference_ms=28.4,
        )
        repo.save_keyframe(keyframe)

        polygon = HazardPolygon(
            poly_id="POLY-0001",
            mission_id=mission.mission_id,
            frame_id=keyframe.frame_id,
            hazard_class="flood_galodo",
            confidence_cal=0.88,
            area_m2=342.5,
            centroid_lat=-0.478215,
            centroid_lon=100.341892,
            geojson_text='{"type":"Polygon","coordinates":[[[100.34,-0.47],[100.35,-0.47],[100.35,-0.48],[100.34,-0.47]]]}',
            intersects_road=True,
            road_name="Jalan Raya Padang - Bukittinggi",
            review_status="pending",
        )
        repo.save_polygon(polygon)

        polygons = repo.list_polygons_by_mission(mission.mission_id)
        assert len(polygons) == 1
        assert polygons[0].intersects_road is True
        assert polygons[0].road_name == "Jalan Raya Padang - Bukittinggi"

        review = OperatorReview(
            review_id="REV-0001",
            poly_id=polygon.poly_id,
            verdict="confirmed",
            corrected_class=None,
            operator_note="Terverifikasi visual di posko",
            is_hard_negative=False,
            reviewed_at=now,
        )
        repo.save_operator_review(review)
        updated_polygons = repo.list_polygons_by_mission(mission.mission_id)
        assert updated_polygons[0].review_status == "confirmed"

        telemetry = SystemTelemetry(
            recorded_at=now,
            cpu_temp_c=52.5,
            npu_temp_c=48.0,
            ram_used_mb=145.2,
            ssd_free_gb=180.5,
            battery_pct=91.0,
            network_state="offline",
        )
        repo.record_telemetry(telemetry)
        latest = repo.get_latest_telemetry()
        assert latest is not None
        assert latest.ram_used_mb == pytest.approx(145.2)
        assert latest.network_state == "offline"

    def test_sync_queue_enqueue_read_and_flush_lifecycle(self, tmp_path: Path) -> None:
        repo = SqliteRepository(tmp_path / "aeroguard.db")
        repo.initialize()

        item1 = repo.enqueue(
            topic="mission.summary",
            payload={
                "mission_id": "MSN-001",
                "total_flood_m2": 342.5,
                "blocked_roads_count": 1,
            },
        )
        item2 = repo.enqueue(
            topic="mission.summary",
            payload={
                "mission_id": "MSN-002",
                "total_flood_m2": 120.0,
                "blocked_roads_count": 0,
            },
        )

        assert item1.id is not None
        assert item2.id is not None
        assert item1.status == "pending"
        assert item1.payload_size_bytes < 51_200

        pending = repo.fetch_pending(limit=10)
        assert [item.id for item in pending] == [item1.id, item2.id]

        # Simulate flaky field network: first payload succeeds, second fails
        def flaky_sender(item) -> bool:
            return item.id == item1.id

        result = repo.flush_pending(sender=flaky_sender, limit=10)
        assert result == {"sent": 1, "failed": 1}

        sent_items = repo.list_queue(status="sent")
        failed_items = repo.list_queue(status="failed")
        assert len(sent_items) == 1
        assert sent_items[0].id == item1.id
        assert sent_items[0].sent_at is not None

        assert len(failed_items) == 1
        assert failed_items[0].id == item2.id
        assert failed_items[0].retry_count == 1

        # Retryable flush when network recovers
        retry_result = repo.flush_pending(sender=lambda _item: True, include_failed=True)
        assert retry_result == {"sent": 1, "failed": 0}
        assert repo.fetch_pending(limit=10) == []
        assert len(repo.list_queue(status="sent")) == 2

    def test_sync_queue_rejects_payload_exceeding_50kb_limit(self, tmp_path: Path) -> None:
        repo = SqliteRepository(tmp_path / "aeroguard.db", max_payload_bytes=51_200)
        repo.initialize()

        oversized_payload = {"blob": "X" * 60_000}
        with pytest.raises(PayloadTooLargeError, match="51200"):
            repo.enqueue(topic="mission.summary", payload=oversized_payload)

        assert repo.fetch_pending() == []

    def test_wal_allows_concurrent_reader_during_write_transaction(self, tmp_path: Path) -> None:
        db_path = tmp_path / "aeroguard.db"
        repo = SqliteRepository(db_path)
        repo.initialize()
        repo.enqueue(topic="health.ping", payload={"status": "ok"})

        writer = sqlite3.connect(db_path)
        try:
            writer.execute("BEGIN IMMEDIATE;")
            writer.execute(
                """
                INSERT INTO sync_queue (topic, payload_json, payload_size_bytes, status, retry_count, created_at)
                VALUES (?, ?, ?, 'pending', 0, ?)
                """,
                ("health.ping", '{"status":"writing"}', 20, datetime.now(timezone.utc).isoformat()),
            )

            # Reader (e.g., FastAPI) can still read committed state concurrently under WAL mode
            visible_items = repo.fetch_pending(limit=10)
            assert len(visible_items) == 1

            writer.commit()
        finally:
            writer.close()

        assert len(repo.fetch_pending(limit=10)) == 2
