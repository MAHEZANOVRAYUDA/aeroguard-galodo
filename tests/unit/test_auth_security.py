"""Unit tests for Task P3: Operator auth token expiry, revocation, and login rate limiting."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.dependencies import (
    OPERATOR_COOKIE_NAME,
    compute_operator_cookie_value,
    is_token_valid,
    revoke_operator_token,
)
from backend.app.main import create_app
from edge.config import EdgeSettings


def test_operator_cookie_token_has_expiry_and_revocation() -> None:
    pin = "123456"
    valid_token = compute_operator_cookie_value(pin, ttl_seconds=3600)
    assert is_token_valid(valid_token, pin) is True

    expired_token = compute_operator_cookie_value(pin, ttl_seconds=-10)
    assert is_token_valid(expired_token, pin) is False

    revoke_operator_token(valid_token)
    assert is_token_valid(valid_token, pin) is False


def test_sensitive_read_endpoints_require_operator_when_pin_configured(tmp_path: Path) -> None:
    settings = EdgeSettings(
        _env_file=None,
        sqlite_db_path=tmp_path / "auth.db",
        watch_dir=tmp_path / "incoming",
        storage_dir=tmp_path / "storage",
        operator_pin="998877",
    )
    app = create_app(settings=settings, frontend_dist_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    # Read/export endpoints must reject unauthenticated requests with 401
    for path in (
        "/api/v1/sync/queue",
        "/api/v1/missions/m1/geojson",
        "/api/v1/missions/m1/report.pdf",
        "/api/v1/missions/m1/metrics.csv",
        "/api/v1/missions/m1/active-learning.zip",
    ):
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 for {path}, got {resp.status_code}"


def test_login_rate_limiting_blocks_brute_force(tmp_path: Path) -> None:
    settings = EdgeSettings(
        _env_file=None,
        sqlite_db_path=tmp_path / "rate.db",
        watch_dir=tmp_path / "incoming",
        storage_dir=tmp_path / "storage",
        operator_pin="998877",
    )
    app = create_app(settings=settings, frontend_dist_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    for _ in range(5):
        resp = client.post("/api/v1/auth/login", json={"pin": "000000"})
        assert resp.status_code == 401

    blocked = client.post("/api/v1/auth/login", json={"pin": "998877"})
    assert blocked.status_code == 429
    assert blocked.headers["content-type"].startswith("application/problem+json")


def test_rpi_field_requires_operator_pin_and_disables_docs(tmp_path: Path) -> None:
    import pytest

    bad_settings = EdgeSettings(
        _env_file=None,
        app_env="rpi_field",
        sqlite_db_path=tmp_path / "rpi.db",
        watch_dir=tmp_path / "incoming",
        storage_dir=tmp_path / "storage",
        operator_pin="",
    )
    with pytest.raises(ValueError, match="OPERATOR_PIN"):
        create_app(settings=bad_settings, frontend_dist_dir=tmp_path / "missing_dist")

    ok_settings = EdgeSettings(
        _env_file=None,
        app_env="rpi_field",
        sqlite_db_path=tmp_path / "rpi_ok.db",
        watch_dir=tmp_path / "incoming",
        storage_dir=tmp_path / "storage",
        operator_pin="4321",
    )
    app = create_app(settings=ok_settings, frontend_dist_dir=tmp_path / "missing_dist")
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert OPERATOR_COOKIE_NAME
