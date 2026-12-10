"""Mission artifact cleanup and manifest loading helpers for FastAPI services."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from edge.config import EdgeSettings
from edge.domain.entities import MediaFile

logger = logging.getLogger("aeroguard.api.mission_service")


def cleanup_mission_files(
    mission_id: str,
    media: MediaFile | None,
    settings: EdgeSettings,
) -> None:
    """Remove mission storage directory and ingested upload/simulation source files safely."""
    storage_root = settings.storage_dir.resolve()
    mission_dir = (settings.storage_dir / "missions" / mission_id).resolve()
    if mission_dir.is_relative_to(storage_root) and mission_dir.exists():
        shutil.rmtree(mission_dir, ignore_errors=True)

    if media is None:
        return

    watch_root = settings.watch_dir.resolve()
    for raw_src in (media.video_path, media.srt_path):
        if not raw_src:
            continue
        src_path = Path(raw_src).resolve()
        if (
            src_path.is_relative_to(watch_root)
            and src_path.name.lower().startswith(("upload_", "sim_"))
            and src_path.exists()
        ):
            try:
                src_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Failed to unlink watch file %s: %s", src_path, exc)
