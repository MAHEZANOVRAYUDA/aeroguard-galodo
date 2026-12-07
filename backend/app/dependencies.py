"""Centralized FastAPI dependency injection providers adhering to Hexagonal Ports."""

from __future__ import annotations

from fastapi import Request

from edge.config import EdgeSettings
from edge.ports.storage_port import MissionRepository, SyncQueuePort


def get_repo(request: Request) -> MissionRepository:
    """Return the configured MissionRepository port from app state."""
    return request.app.state.repo


def get_sync_queue(request: Request) -> SyncQueuePort:
    """Return the configured SyncQueuePort from app state."""
    return request.app.state.repo


def get_settings(request: Request) -> EdgeSettings:
    """Return validated EdgeSettings from app state."""
    return request.app.state.settings
