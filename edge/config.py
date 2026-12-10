"""Fail-fast environment configuration validated via pydantic-settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class EdgeSettings(BaseSettings):
    """Runtime settings for both Laptop Lab (ONNX) and Raspberry Pi 5 (Hailo)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Runtime mode
    app_env: Literal["laptop_dev", "rpi_field"] = "laptop_dev"
    inference_backend: Literal["onnx", "hailo", "mock"] = "onnx"

    # Model & camera calibration paths
    model_path: Path = Path("models/galodo_seg.onnx")
    model_manifest_path: Path = Path("models/model_manifest.json")
    camera_intrinsics_path: Path = Path("models/camera_intrinsics.json")

    # Classical CV preprocessing & keyframe thresholds
    enable_clahe: bool = True
    blur_variance_threshold: float = Field(default=80.0, ge=0.0)
    min_gps_step_meters: float = Field(default=8.0, gt=0.0)

    # Offline spatial datasets (West Sumatra)
    demnas_raster_path: Path = Path("gis_data/demnas/sumbar_corridor_demnas.tif")
    osm_roads_path: Path = Path("gis_data/osm/sumbar_roads.geojson")
    offline_tiles_path: Path = Path("gis_data/tiles/sumbar_offline.pmtiles")

    # Local storage & ingest watcher
    watch_dir: Path = Path("data/incoming")
    storage_dir: Path = Path("data/storage")
    sqlite_db_path: Path = Path("data/aeroguard.db")

    # Network & Store-and-Forward sync
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    remote_sync_url: str | None = None
    max_sync_payload_bytes: int = Field(default=51_200, ge=1024, le=51_200)

    # Optional field operator PIN (empty = open local demo mode; set on RPi 5 AP for OWASP protection)
    operator_pin: str = ""

    @field_validator("remote_sync_url", mode="before")
    @classmethod
    def _normalize_remote_sync_url(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                return None
            if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
                raise ValueError(
                    "REMOTE_SYNC_URL must start with 'http://' or 'https://' when set."
                )
            return cleaned
        raise ValueError("REMOTE_SYNC_URL must be a string or empty.")

    @model_validator(mode="after")
    def _validate_and_anchor_paths(self) -> EdgeSettings:
        # Resolve relative paths against repository root so invocation from any CWD is safe
        path_fields = (
            "model_path",
            "model_manifest_path",
            "camera_intrinsics_path",
            "demnas_raster_path",
            "osm_roads_path",
            "offline_tiles_path",
            "watch_dir",
            "storage_dir",
            "sqlite_db_path",
        )
        for field_name in path_fields:
            val: Path = getattr(self, field_name)
            if not val.is_absolute():
                object.__setattr__(self, field_name, (PROJECT_ROOT / val).resolve())

        suffix = self.model_path.suffix.lower()
        if self.inference_backend == "hailo" and suffix != ".hef":
            raise ValueError(
                f"INFERENCE_BACKEND='hailo' requires MODEL_PATH ending in '.hef', got '{self.model_path}'."
            )
        if self.inference_backend == "onnx" and suffix != ".onnx":
            raise ValueError(
                f"INFERENCE_BACKEND='onnx' requires MODEL_PATH ending in '.onnx', got '{self.model_path}'."
            )
        return self

    def validate_runtime_paths(
        self,
        *,
        require_model: bool = False,
        require_demnas: bool = False,
        require_osm: bool = False,
    ) -> None:
        """Fail-fast check for critical runtime files at daemon startup."""
        missing: list[str] = []
        if require_model and self.inference_backend != "mock" and not self.model_path.exists():
            missing.append(f"MODEL_PATH ({self.model_path})")
        if require_demnas and not self.demnas_raster_path.exists():
            missing.append(f"DEMNAS_RASTER_PATH ({self.demnas_raster_path})")
        if require_osm and not self.osm_roads_path.exists():
            missing.append(f"OSM_ROADS_PATH ({self.osm_roads_path})")

        if missing:
            raise FileNotFoundError(
                "Missing required runtime artifacts: " + ", ".join(missing)
            )


def load_settings(**overrides: Any) -> EdgeSettings:
    """Instantiate validated EdgeSettings, optionally overriding values for CLI/tests."""
    return EdgeSettings(**overrides)
