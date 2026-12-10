"""Integration tests for Task 16: HITL Polygon Review, Active Learning ZIP export, and Offline Sitrep PDF."""

from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import create_app
from edge.config import EdgeSettings
from edge.main_edge import EdgePipeline
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission
from scripts.fetch_sumbar_gis import generate_demo_lembah_anai_gis


def _setup_client_with_mission(tmp_path: Path) -> tuple[TestClient, str]:
    watch_dir = tmp_path / "incoming"
    storage_dir = tmp_path / "storage"
    db_path = tmp_path / "aeroguard_t16.db"
    demnas_path = tmp_path / "gis" / "demnas.tif"
    osm_path = tmp_path / "gis" / "roads.geojson"

    generate_demo_lembah_anai_gis(demnas_out=demnas_path, osm_out=osm_path)
    generate_synthetic_lembah_anai_mission(
        output_dir=watch_dir,
        stem="lembah_anai_t16",
        duration_sec=2,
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
    processed = pipeline.scan_and_process_once()
    assert len(processed) == 1

    app = create_app(settings=settings)
    return TestClient(app), processed[0]


def test_hitl_review_active_learning_zip_and_offline_pdf_sitrep(tmp_path: Path) -> None:
    client, mission_id = _setup_client_with_mission(tmp_path)

    geo_res = client.get(f"/api/v1/missions/{mission_id}/geojson")
    assert geo_res.status_code == 200
    features = geo_res.json()["features"]
    assert len(features) >= 1
    poly_id = features[0]["id"]

    # 1. Submit HITL rejection with corrected_class (automatically marks is_hard_negative=True)
    rev_res = client.post(
        f"/api/v1/polygons/{poly_id}/review",
        json={
            "verdict": "rejected",
            "corrected_class": "landslide_scar",
            "operator_note": "Tebing longsor baru terverifikasi visual.",
        },
    )
    assert rev_res.status_code == 200
    rev_body = rev_res.json()
    assert rev_body["verdict"] == "rejected"
    assert rev_body["hazard_class"] == "landslide_scar"
    assert rev_body["is_hard_negative"] is True

    # Verify GeoJSON reflects updated review_status and corrected hazard_class
    geo_after = client.get(f"/api/v1/missions/{mission_id}/geojson").json()
    updated_feat = next(f for f in geo_after["features"] if f["id"] == poly_id)
    assert updated_feat["properties"]["review_status"] == "rejected"
    assert updated_feat["properties"]["hazard_class"] == "landslide_scar"

    # 2. Export Active Learning ZIP archive
    zip_res = client.get(f"/api/v1/missions/{mission_id}/active-learning.zip")
    assert zip_res.status_code == 200
    assert zip_res.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
        names = zf.namelist()
        assert "active_learning_manifest.json" in names
        assert any(n.startswith("images/") for n in names)
        manifest = json.loads(zf.read("active_learning_manifest.json").decode("utf-8"))
        assert manifest["total_reviews"] == 1
        assert manifest["hard_negatives_count"] == 1

    # 3. Generate Offline Sitrep PDF (< 2 seconds, valid %PDF header)
    t0 = time.perf_counter()
    pdf_res = client.get(f"/api/v1/missions/{mission_id}/report.pdf")
    elapsed = time.perf_counter() - t0
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 1000
    assert elapsed < 2.0

    # Verify related_poly_ids bulk review works cleanly
    if len(features) >= 2:
        p_main = features[0]["id"]
        p_rel = features[1]["id"]
        bulk_res = client.post(
            f"/api/v1/polygons/{p_main}/review",
            json={"verdict": "confirmed", "related_poly_ids": [p_rel]},
        )
        assert bulk_res.status_code == 200
        geo_bulk = client.get(f"/api/v1/missions/{mission_id}/geojson?consolidated=false").json()
        statuses = {f["id"]: f["properties"]["review_status"] for f in geo_bulk["features"]}
        assert statuses[p_main] == "confirmed"
        assert statuses[p_rel] == "confirmed"

    # 4. 404 RFC 7807 on unknown polygon
    missing_res = client.post(
        "/api/v1/polygons/POLY-NONEXISTENT/review",
        json={"verdict": "confirmed"},
    )
    assert missing_res.status_code == 404
    assert missing_res.headers["content-type"].startswith("application/problem+json")

    # 5. PATCH polygon geometry recalculates UTM 47S area & updates GeoJSON (including related_poly_ids)
    raw_feat = geo_res.json()["features"][0]
    members = raw_feat["properties"].get("member_poly_ids") or [raw_feat["id"]]
    raw_poly_id = members[0]
    related_ids = members[1:]
    new_ring = [
        [100.3414, -0.4786],
        [100.3423, -0.4786],
        [100.3423, -0.4777],
        [100.3414, -0.4777],
        [100.3414, -0.4786],
    ]
    patch_res = client.patch(
        f"/api/v1/polygons/{raw_poly_id}/geometry",
        json={"coordinates": [new_ring], "related_poly_ids": related_ids},
    )
    assert patch_res.status_code == 200
    patch_body = patch_res.json()
    assert patch_body["poly_id"] == raw_poly_id
    assert 9000.0 < patch_body["area_m2"] < 11000.0

    # Invalid geometry (< 3 points) returns 422 RFC 7807
    bad_patch = client.patch(
        f"/api/v1/polygons/{raw_poly_id}/geometry",
        json={"coordinates": [[[100.34, -0.47], [100.35, -0.47]]]},
    )
    assert bad_patch.status_code == 422
