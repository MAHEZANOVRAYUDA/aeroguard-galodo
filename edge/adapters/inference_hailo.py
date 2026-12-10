"""Raspberry Pi 5 + Hailo-8/8L NPU inference adapter with Windows import guard & CPU graceful degradation."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from edge.adapters.inference_mock import MockInferenceEngine
from edge.adapters.inference_onnx import OnnxInferenceEngine, softmax_temperature_calibrated
from edge.ports.inference_port import (
    BaseInferenceEngine,
    ModelManifest,
    SegmentationOutput,
)

# Static import guard: allows importing this module cleanly on Windows/Linux laptops without HailoRT
try:
    import hailo_platform as _hailo_platform  # type: ignore[import-not-found]
except ImportError:
    _hailo_platform = None


class HailoInferenceEngine(BaseInferenceEngine):
    """Runs compiled INT8 .hef models on Hailo-8/8L NPU; falls back cleanly to CPU/Mock if NPU fails."""

    def __init__(
        self,
        hef_path: Path | str,
        manifest: ModelManifest,
        *,
        fallback_onnx_path: Path | str | None = None,
    ) -> None:
        self._hef_path = Path(hef_path)
        self._manifest = manifest
        self._fallback_onnx_path = (
            Path(fallback_onnx_path)
            if fallback_onnx_path is not None
            else self._hef_path.with_suffix(".onnx")
        )
        self._fallback_engine: BaseInferenceEngine | None = None
        self._degraded_reason: str | None = None
        self._backend_name: str = "hailo-8l"
        self._vdevice: Any = None
        self._network_group: Any = None
        self._network_group_ctx: Any = None
        self._infer_pipeline: Any = None
        self._input_vstream_info: Any = None
        self._output_vstream_info: Any = None

    def _activate_fallback(self, reason: str) -> None:
        self._degraded_reason = reason
        if self._fallback_onnx_path.exists():
            engine: BaseInferenceEngine = OnnxInferenceEngine(
                model_path=self._fallback_onnx_path,
                manifest=self._manifest,
                prefer_cuda=False,
            )
            engine.load()
            self._fallback_engine = engine
        else:
            mock = MockInferenceEngine(model_version=f"{self._manifest.model_version}-fallback")
            mock.load()
            self._fallback_engine = mock

    def load(self) -> None:
        if _hailo_platform is None:
            self._activate_fallback(
                "hailo_platform (PyHailoRT) not installed; using CPU/Mock fallback."
            )
            return

        if not self._hef_path.exists():
            self._activate_fallback(
                f"Compiled HEF model missing at '{self._hef_path}'; using CPU/Mock fallback."
            )
            return

        try:
            hef = _hailo_platform.HEF(str(self._hef_path))
            self._vdevice = _hailo_platform.VDevice()
            configure_params = _hailo_platform.ConfigureParams.create_from_hef(
                hef, interface=_hailo_platform.HailoStreamInterface.PCIe
            )
            self._network_group = self._vdevice.configure(hef, configure_params)[0]
            self._input_vstream_info = hef.get_input_vstream_infos()[0]
            self._output_vstream_info = hef.get_output_vstream_infos()[0]

            # Detect actual Hailo chip architecture (hailo-8 vs hailo-8l) if exposed by SDK
            arch_name = str(getattr(hef, "get_architecture", lambda: "")() or "").lower()
            if "hailo8l" in arch_name:
                self._backend_name = "hailo-8l"
            elif "hailo8" in arch_name:
                self._backend_name = "hailo-8"

            # Keep network group & InferVStreams persistently activated to avoid per-frame PCIe overhead
            in_params = _hailo_platform.InputVStreamParams.make_from_network_group(
                self._network_group, quantized=True, format_type=_hailo_platform.FormatType.UINT8
            )
            out_params = _hailo_platform.OutputVStreamParams.make_from_network_group(
                self._network_group, quantized=False, format_type=_hailo_platform.FormatType.FLOAT32
            )
            self._network_group_ctx = self._network_group.activate()
            self._network_group_ctx.__enter__()
            self._infer_pipeline = _hailo_platform.InferVStreams(
                self._network_group, in_params, out_params
            )
            self._infer_pipeline.__enter__()

            self._degraded_reason = None
            self._fallback_engine = None
        except Exception as exc:
            self.close()
            self._activate_fallback(f"Hailo NPU init failed ({exc}); using CPU/Mock fallback.")

    def close(self) -> None:
        """Release persistent Hailo InferVStreams and network group activation cleanly."""
        if self._infer_pipeline is not None:
            try:
                self._infer_pipeline.__exit__(None, None, None)
            except Exception:
                pass
            self._infer_pipeline = None
        if self._network_group_ctx is not None:
            try:
                self._network_group_ctx.__exit__(None, None, None)
            except Exception:
                pass
            self._network_group_ctx = None

    def __del__(self) -> None:
        self.close()

    def predict(self, rgb_frame: np.ndarray) -> SegmentationOutput:
        if self._fallback_engine is None and self._network_group is None:
            self.load()

        if self._fallback_engine is not None:
            return self._fallback_engine.predict(rgb_frame)

        assert _hailo_platform is not None
        orig_h, orig_w = rgb_frame.shape[:2]
        resized = cv2.resize(
            rgb_frame,
            (self._manifest.input_width, self._manifest.input_height),
            interpolation=cv2.INTER_LINEAR,
        )
        input_data = {self._input_vstream_info.name: np.expand_dims(resized, axis=0)}

        t0 = time.perf_counter()
        raw_outputs = self._infer_pipeline.infer(input_data)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        logits = np.asarray(raw_outputs[self._output_vstream_info.name], dtype=np.float32)
        num_cls = self._manifest.num_classes
        if logits.ndim == 3:
            if logits.shape[-1] == num_cls:
                logits = np.transpose(logits, (2, 0, 1))[np.newaxis, ...]
            elif logits.shape[0] == num_cls:
                logits = logits[np.newaxis, ...]
            else:
                raise ValueError(f"Unexpected 3D Hailo logits shape {logits.shape} for {num_cls} classes")
        elif logits.ndim == 4:
            if logits.shape[-1] == num_cls and logits.shape[1] != num_cls:
                logits = np.transpose(logits, (0, 3, 1, 2))
            elif logits.shape[1] != num_cls:
                raise ValueError(f"Unexpected 4D Hailo logits shape {logits.shape} for {num_cls} classes")
        else:
            raise ValueError(f"Expected 3D or 4D Hailo logits, got shape {logits.shape}")

        probs = softmax_temperature_calibrated(logits, temperature=self._manifest.temperature)
        class_small = np.argmax(probs[0], axis=0).astype(np.uint8)
        conf_small = np.max(probs[0], axis=0).astype(np.float32)

        if self._manifest.confidence_threshold > 0.0:
            class_small = np.where(
                conf_small >= self._manifest.confidence_threshold,
                class_small,
                0,
            ).astype(np.uint8)

        class_mask = cv2.resize(class_small, (orig_w, orig_h), interpolation=cv2.INTER_NEAREST)
        confidence_map = cv2.resize(conf_small, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)

        return SegmentationOutput(
            class_mask=class_mask.astype(np.uint8),
            confidence_map=confidence_map.astype(np.float32),
            inference_ms=elapsed_ms,
            backend_name=self._backend_name,
        )

    def health(self) -> dict[str, Any]:
        if self._fallback_engine is not None:
            fb_health = self._fallback_engine.health()
            return {
                "status": "DEGRADED",
                "backend": fb_health.get("backend", "fallback"),
                "model_version": self._manifest.model_version,
                "detail": self._degraded_reason or "Running in fallback mode.",
            }
        return {
            "status": "ONLINE" if self._network_group is not None else "INITIALIZING",
            "backend": self._backend_name,
            "model_version": self._manifest.model_version,
            "model_path": str(self._hef_path),
            "detail": "Hailo NPU active via PyHailoRT.",
        }
