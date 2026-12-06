"""Integration tests for Task 6: Standalone Edge Inference Daemon & Idempotent Auto-Ingest Pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from edge.adapters.sqlite_repo import SqliteRepository
from edge.config import EdgeSettings
from edge.main_edge import EdgePipeline
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission
from scripts.fetch_sumbar_gis import generate_demo_lembah_anai_gis


def test_full_edge_pipeline_processes_video_srt_and_enforces_sha256_idempotency(
    tmp_path: Path,
) -> None:
    watch_dir = tmp_path / "incoming"
    storage_dir = tmp_path / "storage"
    db_path = tmp_path / "aeroguard.db"
    demnas_path = tmp_path / "gis" / "demnas.tif"
    osm_path = tmp_path / "gis" / "roads.geojson"

    generate_demo_lembah_anai_gis(demnas_out=demnas_path, osm_out=osm_path)
    generate_synthetic_lembah_anai_mission(
        output_dir=watch_dir,
        stem="lembah_anai_e2e",
        duration_sec=4,
        fps=5,
        width=640,
        height=360,
    )

    settings = EdgeSettings(
        _env_file=None,
        app_env="laptop_dev",
        inference_backend="onnx",
        model_path=Path("models/galodo_seg.onnx"),
        model_manifest_path=Path("models/model_manifest.json"),
        camera_intrinsics_path=Path("models/camera_intrinsics.json"),
        demnas_raster_path=demnas_path,
        osm_roads_path=osm_path,
        watch_dir=watch_dir,
        storage_dir=storage_dir,
        sqlite_db_path=db_path,
    )

    pipeline = EdgePipeline(settings)
    first_run = pipeline.scan_and_process_once()

    assert len(first_run) == 1
    mission_id = first_run[0]

    repo = SqliteRepository(db_path)
    mission = repo.get_mission(mission_id)
    assert mission is not None
    assert mission.status == "COMPLETED"

    keyframes = repo.list_keyframes_by_mission(mission_id)
    assert len(keyframes) >= 3
    for kf in keyframes:
        assert Path(kf.raw_img_path).exists()
        assert Path(kf.overlay_img_path).exists()

    polygons = repo.list_polygons_by_mission(mission_id)
    assert len(polygons) >= 1
    for poly in polygons:
        geom = json.loads(poly.geojson_text)
        assert geom["type"] == "Polygon"
        assert poly.area_m2 > 0.0

    # GeoJSON export artifact written to storage_dir
    geojson_artifact = storage_dir / "missions" / mission_id / "hazards.geojson"
    assert geojson_artifact.exists()
    fc = json.loads(geojson_artifact.read_text(encoding="utf-8"))
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == len(polygons)

    # Store-and-forward queue has < 50 KB summary payload
    pending_sync = repo.fetch_pending(limit=10)
    assert len(pending_sync) == 1
    assert pending_sync[0].payload_size_bytes < 51_200
    assert pending_sync[0].topic == "mission.completed"

    # System telemetry recorded with RAM & SSD metrics
    telemetry = repo.get_latest_telemetry()
    assert telemetry is not None
    assert telemetry.ram_used_mb > 0.0
    assert telemetry.ssd_free_gb >= 0.0

    # Idempotency check: scanning the exact same file pair a second time must skip it!
    second_run = pipeline.scan_and_process_once()
    assert second_run == []
    assert len(repo.list_missions()) == 1
    assert len(repo.fetch_pending(limit=10)) == 1


def test_edge_daemon_does_not_import_web_server_dependencies() -> None:
    import subprocess

    # Verify architectural separation in a fresh Python process (isolated from API tests)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import edge.main_edge, sys; assert 'fastapi' not in sys.modules and 'uvicorn' not in sys.modules",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
