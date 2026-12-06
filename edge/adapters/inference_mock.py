"""Deterministic MockInferenceEngine for fast unit tests and CI without model binaries."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from edge.domain.entities import HazardClass
from edge.ports.inference_port import BaseInferenceEngine, SegmentationOutput


class MockInferenceEngine(BaseInferenceEngine):
    """Lightweight deterministic color-heuristic segmentation engine for testing."""

    def __init__(self, *, model_version: str = "mock-galodo-v1") -> None:
        self._model_version = model_version
        self._loaded = False

    def load(self) -> None:
        self._loaded = True

    def predict(self, rgb_frame: np.ndarray) -> SegmentationOutput:
        if not self._loaded:
            self.load()

        t0 = time.perf_counter()
        height, width = rgb_frame.shape[:2]
        class_mask = np.zeros((height, width), dtype=np.uint8)
        confidence_map = np.full((height, width), 0.90, dtype=np.float32)

        r = rgb_frame[:, :, 0].astype(np.int16)
        g = rgb_frame[:, :, 1].astype(np.int16)
        b = rgb_frame[:, :, 2].astype(np.int16)

        # Muddy orange-brown flood_galodo signature
        flood_mask = (r > 120) & (g > 70) & (g < 130) & (b < 80) & ((r - g) > 25)
        class_mask[flood_mask] = int(HazardClass.FLOOD_GALODO)
        confidence_map[flood_mask] = 0.87

        # Reddish clay landslide_scar signature
        landslide_mask = (r > 135) & (g < 90) & (b < 75) & ((r - g) > 60)
        class_mask[landslide_mask] = int(HazardClass.LANDSLIDE_SCAR)
        confidence_map[landslide_mask] = 0.84

        # Bright gray/white affected structure roofs
        struct_mask = (r > 165) & (g > 165) & (b > 165)
        class_mask[struct_mask] = int(HazardClass.AFFECTED_STRUCTURE)
        confidence_map[struct_mask] = 0.81

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return SegmentationOutput(
            class_mask=class_mask,
            confidence_map=confidence_map,
            inference_ms=elapsed_ms,
            backend_name="mock",
        )

    def health(self) -> dict[str, Any]:
        return {
            "status": "ONLINE" if self._loaded else "INITIALIZING",
            "backend": "mock",
            "model_version": self._model_version,
            "detail": "Deterministic mock inference engine active.",
        }
