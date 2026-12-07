"""Tolerant parser for DJI .SRT telemetry subtitle files (Mini 3 / Mini 4 Pro / Mavic)."""

from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path

_EARTH_RADIUS_M = 6_371_000.0

_TIMESTAMP_RE = re.compile(
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{3})\s*-->"
)
_FRAME_CNT_RE = re.compile(r"FrameCnt\s*:\s*(\d+)", re.IGNORECASE)
_LAT_RE = re.compile(r"\[\s*latitude\s*:\s*([+-]?\d+(?:\.\d+)?)\s*\]", re.IGNORECASE)
_LON_RE = re.compile(
    r"\[\s*long(?:i|ti)?tude\s*:\s*([+-]?\d+(?:\.\d+)?)\s*\]", re.IGNORECASE
)
_REL_ALT_RE = re.compile(
    r"(?:rel_alt|altitude)\s*:\s*([+-]?\d+(?:\.\d+)?)", re.IGNORECASE
)
_ABS_ALT_RE = re.compile(r"abs_alt\s*:\s*([+-]?\d+(?:\.\d+)?)", re.IGNORECASE)
_ISO_RE = re.compile(r"\[\s*iso\s*:\s*(\d+)\s*\]", re.IGNORECASE)
_SHUTTER_RE = re.compile(r"\[\s*shutter\s*:\s*([^\]]+)\]", re.IGNORECASE)
_CLOCK_RE = re.compile(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)")


@dataclass(frozen=True)
class SrtTelemetryPoint:
    frame_cnt: int
    timestamp_sec: float
    lat: float
    lon: float
    rel_alt: float | None
    abs_alt: float | None
    heading_deg: float = 0.0
    iso: int | None = None
    shutter: str | None = None
    recorded_at: str | None = None


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return _EARTH_RADIUS_M * c


def compute_heading_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute forward compass azimuth in degrees [0, 360) clockwise from true North."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)

    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(
        dlambda
    )
    if abs(x) < 1e-12 and abs(y) < 1e-12:
        return 0.0
    bearing = math.degrees(math.atan2(y, x))
    return (bearing + 360.0) % 360.0


def _parse_timestamp_sec(block: str) -> float | None:
    match = _TIMESTAMP_RE.search(block)
    if not match:
        return None
    hours = int(match.group("h"))
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    millis = int(match.group("ms"))
    return hours * 3600.0 + minutes * 60.0 + seconds + millis / 1000.0


def _parse_single_block(block: str, fallback_idx: int) -> SrtTelemetryPoint | None:
    timestamp_sec = _parse_timestamp_sec(block)
    if timestamp_sec is None:
        return None

    lat_match = _LAT_RE.search(block)
    lon_match = _LON_RE.search(block)
    if not lat_match or not lon_match:
        return None

    try:
        lat = float(lat_match.group(1))
        lon = float(lon_match.group(1))
    except ValueError:
        return None

    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None

    frame_match = _FRAME_CNT_RE.search(block)
    frame_cnt = int(frame_match.group(1)) if frame_match else fallback_idx

    rel_match = _REL_ALT_RE.search(block)
    rel_alt = float(rel_match.group(1)) if rel_match else None

    abs_match = _ABS_ALT_RE.search(block)
    abs_alt = float(abs_match.group(1)) if abs_match else None

    iso_match = _ISO_RE.search(block)
    iso = int(iso_match.group(1)) if iso_match else None

    shutter_match = _SHUTTER_RE.search(block)
    shutter = shutter_match.group(1).strip() if shutter_match else None

    clock_match = _CLOCK_RE.search(block)
    recorded_at = clock_match.group(1).replace(" ", "T") + "Z" if clock_match else None

    return SrtTelemetryPoint(
        frame_cnt=frame_cnt,
        timestamp_sec=timestamp_sec,
        lat=lat,
        lon=lon,
        rel_alt=rel_alt,
        abs_alt=abs_alt,
        heading_deg=0.0,
        iso=iso,
        shutter=shutter,
        recorded_at=recorded_at,
    )


def _attach_headings(points: list[SrtTelemetryPoint]) -> list[SrtTelemetryPoint]:
    if not points:
        return []
    if len(points) == 1:
        return list(points)

    resolved: list[SrtTelemetryPoint] = []
    last_valid_heading = 0.0

    for idx, current in enumerate(points):
        heading = last_valid_heading
        if idx + 1 < len(points):
            nxt = points[idx + 1]
            dist = haversine_distance_m(current.lat, current.lon, nxt.lat, nxt.lon)
            if dist >= 0.05:  # Avoid GPS jitter noise when hovering
                heading = compute_heading_deg(current.lat, current.lon, nxt.lat, nxt.lon)
                last_valid_heading = heading
        resolved.append(replace(current, heading_deg=heading))

    return resolved


def parse_srt_text(srt_text: str) -> list[SrtTelemetryPoint]:
    """Parse DJI .SRT content into ordered telemetry points, skipping malformed blocks."""
    normalized = srt_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    raw_blocks = re.split(r"\n\s*\n+", normalized)
    parsed: list[SrtTelemetryPoint] = []

    for idx, block in enumerate(raw_blocks, start=1):
        point = _parse_single_block(block, fallback_idx=idx)
        if point is not None:
            parsed.append(point)

    parsed.sort(key=lambda pt: (pt.timestamp_sec, pt.frame_cnt))
    return _attach_headings(parsed)


def parse_srt_file(path: Path | str) -> list[SrtTelemetryPoint]:
    """Read and parse a DJI .SRT file from disk."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_srt_text(text)


def _lerp_optional(a: float | None, b: float | None, alpha: float) -> float | None:
    if a is not None and b is not None:
        return a + (b - a) * alpha
    return a if a is not None else b


def interpolate_telemetry_at(
    points: list[SrtTelemetryPoint], timestamp_sec: float
) -> SrtTelemetryPoint | None:
    """Return linearly interpolated telemetry at the target video timestamp via O(log N) binary search."""
    if not points:
        return None
    if timestamp_sec <= points[0].timestamp_sec:
        return points[0]
    if timestamp_sec >= points[-1].timestamp_sec:
        return points[-1]

    timestamps = [pt.timestamp_sec for pt in points]
    idx = max(0, bisect.bisect_right(timestamps, timestamp_sec) - 1)
    if idx >= len(points) - 1:
        return points[-1]

    p0 = points[idx]
    p1 = points[idx + 1]
    span = p1.timestamp_sec - p0.timestamp_sec
    if span <= 1e-9:
        return p0
    alpha = (timestamp_sec - p0.timestamp_sec) / span
    return SrtTelemetryPoint(
        frame_cnt=round(p0.frame_cnt + (p1.frame_cnt - p0.frame_cnt) * alpha),
        timestamp_sec=timestamp_sec,
        lat=p0.lat + (p1.lat - p0.lat) * alpha,
        lon=p0.lon + (p1.lon - p0.lon) * alpha,
        rel_alt=_lerp_optional(p0.rel_alt, p1.rel_alt, alpha),
        abs_alt=_lerp_optional(p0.abs_alt, p1.abs_alt, alpha),
        heading_deg=p0.heading_deg,
        iso=p0.iso,
        shutter=p0.shutter,
        recorded_at=p0.recorded_at,
    )
