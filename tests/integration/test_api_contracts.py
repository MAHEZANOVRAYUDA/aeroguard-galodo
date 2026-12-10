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
    assert fc["features"][0]["geometry"]["type"] in {"Polygon", "MultiPolygon"}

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


def test_gis_endpoints_and_real_multitemporal_change_detection_deltas(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    # 1. Verify offline GIS roads & basemap-info endpoints + CSP header
    info_resp = client.get("/api/v1/gis/basemap-info")
    assert info_resp.status_code == 200
    assert "content-security-policy" in info_resp.headers
    assert info_resp.json()["roads_available"] is True

    roads_resp = client.get("/api/v1/gis/roads")
    assert roads_resp.status_code == 200
    assert roads_resp.json()["type"] == "FeatureCollection"
    assert len(roads_resp.json()["features"]) >= 2

    # 2. Simulate baseline (t0) then galodo_event (t1) and verify REAL deltas are detected (not np.zeros!)
    base_resp = client.post(
        "/api/v1/missions/simulate-ingest",
        json={"location_name": "Koridor Lembah Anai Baseline", "duration_sec": 3, "scenario": "baseline"},
    )
    assert base_resp.status_code == 201
    base_id = base_resp.json()["mission_id"]

    event_resp = client.post(
        "/api/v1/missions/simulate-ingest",
        json={"location_name": "Koridor Lembah Anai Pasca Galodo", "duration_sec": 3, "scenario": "galodo_event"},
    )
    assert event_resp.status_code == 201
    event_id = event_resp.json()["mission_id"]

    changes_resp = client.get(
        f"/api/v1/missions/{event_id}/changes?baseline_mission_id={base_id}"
    )
    assert changes_resp.status_code == 200
    changes = changes_resp.json()
    assert changes["total_pairs"] >= 1
    assert changes["aligned_pairs"] >= 1
    total_deltas = sum(len(p["deltas"]) for p in changes["pairs"])
    assert total_deltas >= 1, "Expected real semantic deltas between baseline and galodo_event masks!"
    first_pair = changes["pairs"][0]
    assert first_pair["deltas"][0]["area_m2"] > 0.0
    assert first_pair["warped_before_overlay_url"] is not None

    warped_resp = client.get(first_pair["warped_before_overlay_url"])
    assert warped_resp.status_code == 200
    assert warped_resp.headers["content-type"] == "image/jpeg"
    assert len(warped_resp.content) > 500


def test_security_headers_upload_video_and_delete_mission(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    # Referrer-Policy must not block tile servers with strict 'no-referrer'
    health_resp = client.get("/api/v1/system/health")
    assert health_resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # Generate valid sample mp4 + srt outside watch_dir, then upload via /missions/upload
    src_dir = tmp_path / "external_sd"
    video_path, srt_path = generate_synthetic_lembah_anai_mission(
        output_dir=src_dir,
        stem="dji_real_flight_001",
        duration_sec=2,
        fps=5,
        width=640,
        height=360,
    )

    with video_path.open("rb") as vf, srt_path.open("rb") as sf:
        up_resp = client.post(
            "/api/v1/missions/upload",
            data={"location_name": "Silaiang Bawah, Sumatera Barat"},
            files={
                "video": ("dji_real_flight_001.mp4", vf, "video/mp4"),
                "srt": ("dji_real_flight_001.srt", sf, "text/plain"),
            },
        )
    assert up_resp.status_code == 201
    up_body = up_resp.json()
    mission_id = up_body["mission_id"]
    assert up_body["status"] == "COMPLETED"

    # Verify video streaming endpoint works
    vid_resp = client.get(f"/api/v1/missions/{mission_id}/video")
    assert vid_resp.status_code == 200
    assert vid_resp.headers["content-type"] == "video/mp4"

    # Verify delete mission cleans up SQLite and returns 404 thereafter
    del_resp = client.delete(f"/api/v1/missions/{mission_id}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/missions/{mission_id}/geojson").status_code == 404

    # Verify uploaded source files in watch_dir were cleaned up so daemon won't re-ingest
    watch_dir = client.app.state.settings.watch_dir
    remaining_uploads = list(watch_dir.glob("upload_*"))
    assert remaining_uploads == []


def test_gis_hillshade_etag_304_and_srt_upload_size_limit(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    r1 = client.get("/api/v1/gis/demnas-hillshade.png")
    assert r1.status_code == 200
    etag = r1.headers.get("etag")
    assert etag

    r2 = client.get("/api/v1/gis/demnas-hillshade.png", headers={"If-None-Match": etag})
    assert r2.status_code == 304

    # Oversized .srt (> 10 MB) must be rejected with 413 RFC 7807
    oversized_srt = b"0\n00:00:00,000 --> 00:00:01,000\n" + (b"A" * (10 * 1024 * 1024 + 128))
    bad_up = client.post(
        "/api/v1/missions/upload",
        data={"location_name": "Lembah Anai"},
        files={
            "video": ("flight.mp4", b"fake-mp4-bytes", "video/mp4"),
            "srt": ("huge.srt", oversized_srt, "text/plain"),
        },
    )
    assert bad_up.status_code == 413
    assert bad_up.headers["content-type"].startswith("application/problem+json")


def test_operator_pin_httponly_cookie_guards_mutating_endpoints(tmp_path: Path) -> None:
    settings = EdgeSettings(
        app_env="laptop_dev",
        inference_backend="mock",
        watch_dir=tmp_path / "incoming",
        storage_dir=tmp_path / "storage",
        sqlite_db_path=tmp_path / "auth.db",
        operator_pin="2026-SUMBAR",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    status_before = client.get("/api/v1/auth/status")
    assert status_before.status_code == 200
    assert status_before.json() == {"auth_required": True, "authenticated": False}

    # Unauthenticated mutation must return 401 RFC 7807
    unauth = client.delete("/api/v1/missions/MSN-ANY")
    assert unauth.status_code == 401
    assert unauth.headers["content-type"].startswith("application/problem+json")

    # Wrong PIN rejected with 401
    bad_login = client.post("/api/v1/auth/login", json={"pin": "wrong"})
    assert bad_login.status_code == 401

    # Valid PIN issues HttpOnly SameSite=Strict cookie
    ok_login = client.post("/api/v1/auth/login", json={"pin": "2026-SUMBAR"})
    assert ok_login.status_code == 200
    assert ok_login.json() == {"auth_required": True, "authenticated": True}
    set_cookie = ok_login.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    # Authenticated request passes auth guard (404 because MSN-ANY does not exist, not 401)
    authed = client.delete("/api/v1/missions/MSN-ANY")
    assert authed.status_code == 404

    # Logout clears session
    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    assert out.json() == {"auth_required": True, "authenticated": False}
    assert client.delete("/api/v1/missions/MSN-ANY").status_code == 401


def test_corrupt_srt_upload_returns_422_and_health_reports_scientific_provenance(
    tmp_path: Path,
) -> None:
    client, mission_id = _build_test_client(tmp_path, seed_mission=True)
    assert mission_id is not None

    # 1. Scientific provenance fields must be exposed on /system/health
    health = client.get("/api/v1/system/health").json()
    assert "model_version" in health
    assert "model_size_bytes" in health
    assert "is_mvp_stub" in health
    assert "temperature" in health
    assert "camera_calibrated" in health
    assert isinstance(health["camera_calibrated"], bool)

    # 2. CSV scientific export must return valid CSV rows for consolidated zones
    csv_resp = client.get(f"/api/v1/missions/{mission_id}/metrics.csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    csv_lines = [line for line in csv_resp.text.splitlines() if line.strip()]
    assert csv_lines[0].lstrip("\ufeff").startswith("zone_id,hazard_class,area_m2,confidence_cal")
    assert len(csv_lines) >= 2

    # 3. Corrupt / empty .SRT without valid DJI GPS coordinates must return 422 RFC 7807
    src_dir = tmp_path / "bad_srt_src"
    video_path, _ = generate_synthetic_lembah_anai_mission(
        output_dir=src_dir,
        stem="flight_bad_srt",
        duration_sec=2,
        fps=5,
        width=320,
        height=180,
    )
    with video_path.open("rb") as vf:
        bad_srt_resp = client.post(
            "/api/v1/missions/upload",
            data={"location_name": "Padang — Lubuk Minturun"},
            files={
                "video": ("flight_bad_srt.mp4", vf, "video/mp4"),
                "srt": ("flight_bad_srt.srt", b"not a valid dji srt file\nno gps here\n", "text/plain"),
            },
        )
    assert bad_srt_resp.status_code == 422
    assert bad_srt_resp.headers["content-type"].startswith("application/problem+json")

    # 4. Bulk cleanup of simulation missions removes simulation rows cleanly
    cleanup = client.delete("/api/v1/missions/simulations")
    assert cleanup.status_code == 200
    assert cleanup.json()["deleted_count"] >= 1
    assert client.get("/api/v1/missions").json()["total"] == 0


def test_gis_hillshade_tile_disk_cache_and_etag_304(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, seed_mission=False)

    # First request renders and caches tile to disk + memory
    tile_url = "/api/v1/gis/hillshade/12/3190/2053.png?theme=light"
    r1 = client.get(tile_url)
    assert r1.status_code == 200
    assert r1.headers["content-type"] == "image/png"
    assert "etag" in r1.headers
    etag = r1.headers["etag"]

    # Disk cache file must exist under storage_dir/tile_cache
    cached_files = list((tmp_path / "storage" / "tile_cache").rglob("12_3190_2053.png"))
    assert len(cached_files) == 1

    # Conditional request with matching ETag returns 304 Not Modified
    r2 = client.get(tile_url, headers={"If-None-Match": etag})
    assert r2.status_code == 304

    # Roads endpoint supports ETag + 304
    roads1 = client.get("/api/v1/gis/roads")
    assert roads1.status_code == 200
    assert "etag" in roads1.headers
    roads2 = client.get("/api/v1/gis/roads", headers={"If-None-Match": roads1.headers["etag"]})
    assert roads2.status_code == 304
