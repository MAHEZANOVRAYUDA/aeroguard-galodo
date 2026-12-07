"""Auto-Ingest watcher for paired drone video (.MP4/.MOV) + telemetry (.SRT) files."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi"}


@dataclass(frozen=True)
class MediaPair:
    video_path: Path
    srt_path: Path
    sha256: str


def compute_file_sha256(path: Path | str, *, chunk_size: int = 1_048_576) -> str:
    """Stream-hash a file in 1 MB chunks to keep Edge RAM footprint minimal."""
    hasher = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _find_matching_srt(video_path: Path) -> Path | None:
    stem = video_path.stem.lower()
    for candidate in video_path.parent.iterdir():
        if candidate.is_file() and candidate.suffix.lower() == ".srt" and candidate.stem.lower() == stem:
            return candidate
    return None


def discover_media_pairs(watch_dir: Path | str) -> list[MediaPair]:
    """Scan watch_dir and return all valid (video, .srt) pairs sorted by name."""
    directory = Path(watch_dir)
    if not directory.exists():
        return []

    pairs: list[MediaPair] = []
    for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_file() or entry.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        srt_path = _find_matching_srt(entry)
        if srt_path is None:
            continue
        pairs.append(
            MediaPair(
                video_path=entry,
                srt_path=srt_path,
                sha256=compute_file_sha256(entry),
            )
        )
    return pairs


def _wait_for_file_stable(
    path: Path,
    *,
    poll_interval_sec: float = 0.25,
    stable_checks: int = 2,
    timeout_sec: float = 30.0,
) -> bool:
    """Wait until a copied media file stops growing so large USB microSD copies are never hashed half-written."""
    deadline = time.monotonic() + timeout_sec
    prev_size = -1
    unchanged = 0
    while time.monotonic() < deadline:
        if not path.exists():
            return False
        cur_size = path.stat().st_size
        if cur_size > 0 and cur_size == prev_size:
            unchanged += 1
            if unchanged >= stable_checks:
                return True
        else:
            unchanged = 0
            prev_size = cur_size
        time.sleep(poll_interval_sec)
    return path.exists() and path.stat().st_size > 0


class _PairEventHandler(FileSystemEventHandler):
    def __init__(self, watch_dir: Path, on_pair: Callable[[MediaPair], None]) -> None:
        self._watch_dir = watch_dir
        self._on_pair = on_pair

    def _handle_path(self, raw_path: str) -> None:
        path = Path(raw_path)
        if not path.exists() or not path.is_file():
            return
        # Ignore temporary partial copies created during atomic USB microSD ingest
        if path.suffix.lower() in {".part", ".tmp"}:
            return
        ext = path.suffix.lower()
        if ext in VIDEO_EXTENSIONS:
            video_path = path
            srt_path = _find_matching_srt(video_path)
        elif ext == ".srt":
            srt_path = path
            video_path = next(
                (
                    p
                    for p in path.parent.iterdir()
                    if p.is_file()
                    and p.suffix.lower() in VIDEO_EXTENSIONS
                    and p.stem.lower() == path.stem.lower()
                ),
                None,
            )
        else:
            return

        if video_path is None or srt_path is None:
            return

        if not _wait_for_file_stable(video_path) or not _wait_for_file_stable(srt_path):
            return

        pair = MediaPair(
            video_path=video_path,
            srt_path=srt_path,
            sha256=compute_file_sha256(video_path),
        )
        self._on_pair(pair)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._handle_path(str(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory and hasattr(event, "dest_path"):
            self._handle_path(str(event.dest_path))


class IngestWatcher:
    """Watches WATCH_DIR (local laptop folder or RPi 5 USB microSD mount) for new flights."""

    def __init__(self, watch_dir: Path | str, on_pair: Callable[[MediaPair], None]) -> None:
        self._watch_dir = Path(watch_dir)
        self._on_pair = on_pair
        self._observer: Observer | None = None

    def start(self) -> None:
        self._watch_dir.mkdir(parents=True, exist_ok=True)
        handler = _PairEventHandler(self._watch_dir, self._on_pair)
        observer = Observer()
        observer.schedule(handler, str(self._watch_dir), recursive=False)
        observer.start()
        self._observer = observer

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5.0)
            self._observer = None
