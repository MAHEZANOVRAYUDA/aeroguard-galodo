"""Integration contract tests for Task 7: Local Offline Web-GIS API (FastAPI + Pydantic v2 + RFC 7807)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import create_app
from edge.config import EdgeSettings
from edge.main_edge import EdgePipeline
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission
from scripts.fetch_sumbar_gis import generate_demo_lembah_anai_gis


def _build_test_client(tmp_path: Path, *, seed_mission: bool = True) -> tuple[TestClient, str | None]:
    watch_dir = tmp_path / "incoming"
    storage_dir = tmp_path / "storage"
    db_path = tmp_path / "aeroguard.db"
    demnas_path = tmp_path / "gis" / "demnas.tif"
    osm_path = tmp_path / "gis" / "roads.geojson"

    generate_demo_lembah_anai_gis(demnas_out=demnas_path, osm_out=osm_path)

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

    mission_id: str | None = None
    if seed_mission:
        generate_synthetic_lembah_anai_mission(
            output_dir=watch_dir,
            stem="api_test_lembah_anai",
            duration_sec=3,
            fps=5,
            width=640,
            height=360,
        )
        pipeline = EdgePipeline(settings)
        processed = pipeline.scan_and_process_once()
        mission_id = processed[0]

    app = create_app(settings=settings)
    return TestClient(app), mission_id


def test_system_health_and_sync_queue_contracts(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=True)

    health_resp = client.get("/api/v1/system/health")
    assert health_resp.status_code == 200
    assert health_resp.headers.get("x-content-type-options") == "nosniff"
    health = health_resp.json()
    assert health["status"] in {"ONLINE", "DEGRADED", "OFFLINE"}
    assert health["inference_backend"] == "onnx"
    assert health["sync_queue"]["pending"] == 1
    assert health["telemetry"]["ram_used_mb"] > 0.0

    queue_resp = client.get("/api/v1/sync/queue")
    assert queue_resp.status_code == 200
    queue_data = queue_resp.json()
    assert queue_data["total"] == 1
    assert queue_data["items"][0]["payload_size_bytes"] < 51_200
    assert queue_data["items"][0]["status"] == "pending"


def test_missions_list_geojson_keyframes_and_media_endpoints(tmp_path: Path) -> None:
    client, mission_id = _build_test_client(tmp_path, seed_mission=True)
    assert mission_id is not None

    list_resp = client.get("/api/v1/missions")
    assert list_resp.status_code == 200
    list_body = list_resp.json()
    assert list_body["total"] == 1
    assert list_body["items"][0]["mission_id"] == mission_id
    assert list_body["items"][0]["status"] == "COMPLETED"

    geo_resp = client.get(f"/api/v1/missions/{mission_id}/geojson")
    assert geo_resp.status_code == 200
    fc = geo_resp.json()
    assert fc["type"] == "FeatureCollection"
    assert fc["metadata"]["mission_id"] == mission_id
    assert "Verifikasi Operator" in fc["metadata"]["disclaimer"]
    assert len(fc["features"]) >= 1
    assert fc["features"][0]["geometry"]["type"] == "Polygon"

    kf_resp = client.get(f"/api/v1/missions/{mission_id}/keyframes")
    assert kf_resp.status_code == 200
    kf_body = kf_resp.json()
    assert len(kf_body["items"]) >= 2
    first_kf = kf_body["items"][0]
    assert first_kf["overlay_img_url"].startswith("/api/v1/media/")

    # Fetch the actual overlay JPEG via media endpoint
    img_resp = client.get(first_kf["overlay_img_url"])
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/jpeg"
    assert len(img_resp.content) > 500


def test_rfc7807_problem_details_on_404_and_422_errors(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    not_found = client.get("/api/v1/missions/MSN-DOES-NOT-EXIST/geojson")
    assert not_found.status_code == 404
    assert "application/problem+json" in not_found.headers["content-type"]
    problem = not_found.json()
    assert problem["status"] == 404
    assert "type" in problem and "title" in problem and "detail" in problem and "instance" in problem

    invalid_query = client.get("/api/v1/missions?limit=-5")
    assert invalid_query.status_code == 422
    assert "application/problem+json" in invalid_query.headers["content-type"]
    val_problem = invalid_query.json()
    assert val_problem["status"] == 422
    assert val_problem["title"] == "Validation Error"


def test_simulate_ingest_endpoint_runs_demo_mission_end_to_end(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    resp = client.post(
        "/api/v1/missions/simulate-ingest",
        json={
            "location_name": "Koridor Lembah Anai (Simulasi Browser)",
            "duration_sec": 3,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "COMPLETED"
    assert body["mission_id"].startswith("MSN-")

    geo_resp = client.get(f"/api/v1/missions/{body['mission_id']}/geojson")
    assert geo_resp.status_code == 200
    assert len(geo_resp.json()["features"]) >= 1
