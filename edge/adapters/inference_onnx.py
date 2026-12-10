"""ONNX Runtime inference adapter (CUDA RTX 2050 with automatic CPU fallback) + Temperature Scaling."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from edge.ports.inference_port import (
    BaseInferenceEngine,
    ModelManifest,
    SegmentationOutput,
)


def softmax_temperature_calibrated(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Compute numerically stable softmax(logits / T) along channel axis=1 (NCHW)."""
    if temperature <= 0.0:
        raise ValueError(f"Temperature must be > 0, got {temperature}")
    scaled = logits.astype(np.float32) / float(temperature)
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


class OnnxInferenceEngine(BaseInferenceEngine):
    """Runs semantic segmentation via ONNX Runtime on Laptop (CUDA/CPU) or fallback CPU on RPi."""

    def __init__(
        self,
        model_path: Path | str,
        manifest: ModelManifest,
        *,
        prefer_cuda: bool = True,
    ) -> None:
        self._model_path = Path(model_path)
        self._manifest = manifest
        self._prefer_cuda = prefer_cuda
        self._session: Any = None
        self._input_name: str = ""
        self._backend_name: str = "onnx-cpu"
        self._mean = np.asarray(manifest.mean, dtype=np.float32).reshape(1, 1, 3)
        self._std = np.asarray(manifest.std, dtype=np.float32).reshape(1, 1, 3)

    def load(self) -> None:
        import onnxruntime as ort

        if not self._model_path.exists():
            raise FileNotFoundError(f"ONNX model not found at '{self._model_path}'")

        available = ort.get_available_providers()
        providers: list[str] = []
        if self._prefer_cuda and "CUDAExecutionProvider" in available:
            providers.append("CUDAExecutionProvider")
        providers.append("CPUExecutionProvider")

        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            str(self._model_path),
            sess_options=sess_options,
            providers=providers,
        )
        active_providers = self._session.get_providers()
        self._backend_name = (
            "onnx-cuda" if "CUDAExecutionProvider" in active_providers else "onnx-cpu"
        )
        self._input_name = self._session.get_inputs()[0].name

        # 1x warmup pass
        dummy = np.zeros(
            (1, 3, self._manifest.input_height, self._manifest.input_width),
            dtype=np.float32,
        )
        self._session.run(None, {self._input_name: dummy})

    def _prepare_input(self, rgb_frame: np.ndarray) -> np.ndarray:
        resized = cv2.resize(
            rgb_frame,
            (self._manifest.input_width, self._manifest.input_height),
            interpolation=cv2.INTER_LINEAR,
        )
        norm = (resized.astype(np.float32) / 255.0 - self._mean) / self._std
        # HWC -> NCHW
        return np.transpose(norm, (2, 0, 1))[np.newaxis, ...].astype(np.float32)

    def predict(self, rgb_frame: np.ndarray) -> SegmentationOutput:
        if rgb_frame.ndim != 3 or rgb_frame.shape[2] != 3:
            raise ValueError(f"Expected RGB frame with shape (H, W, 3), got {rgb_frame.shape}")
        if self._session is None:
            self.load()

        orig_h, orig_w = rgb_frame.shape[:2]
        inp = self._prepare_input(rgb_frame)

        t0 = time.perf_counter()
        try:
            outputs = self._session.run(None, {self._input_name: inp})
        except Exception as exc:
            raise RuntimeError(f"ONNX inference failed ({self._backend_name}): {exc}") from exc
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        logits = np.asarray(outputs[0], dtype=np.float32)
        if logits.ndim == 3:
            logits = logits[np.newaxis, ...]

        probs = softmax_temperature_calibrated(logits, temperature=self._manifest.temperature)
        class_small = np.argmax(probs[0], axis=0).astype(np.uint8)
        conf_small = np.max(probs[0], axis=0).astype(np.float32)

        # Enforce calibrated confidence threshold so low-certainty pixels stay background (0)
        if self._manifest.confidence_threshold > 0.0:
            class_small = np.where(
                conf_small >= self._manifest.confidence_threshold,
                class_small,
                0,
            ).astype(np.uint8)

        if class_small.shape != (orig_h, orig_w):
            class_mask = cv2.resize(
                class_small, (orig_w, orig_h), interpolation=cv2.INTER_NEAREST
            )
            confidence_map = cv2.resize(
                conf_small, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR
            )
        else:
            class_mask = class_small
            confidence_map = conf_small

        return SegmentationOutput(
            class_mask=class_mask.astype(np.uint8),
            confidence_map=confidence_map.astype(np.float32),
            inference_ms=elapsed_ms,
            backend_name=self._backend_name,
        )

    def health(self) -> dict[str, Any]:
        return {
            "status": "ONLINE" if self._session is not None else "INITIALIZING",
            "backend": self._backend_name,
            "model_version": self._manifest.model_version,
            "model_path": str(self._model_path),
            "temperature": self._manifest.temperature,
            "detail": f"ONNX Runtime active ({self._backend_name}).",
        }
