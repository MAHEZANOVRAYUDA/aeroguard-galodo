"""Confidence calibration (Temperature Scaling & ECE), segmentation metrics, and manifest generator.

Pure NumPy implementation so it runs identically in both local Laptop unit tests
and Google Colab Pro notebooks without heavy runtime dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from edge.domain.entities import HAZARD_CLASS_NAMES, HazardClass


@dataclass(frozen=True)
class TemperatureScalingResult:
    """Result of Temperature Scaling optimization on validation logits."""

    temperature: float
    nll_before: float
    nll_after: float
    ece_before: float
    ece_after: float


def softmax_temperature(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Apply numerically stable softmax with scalar temperature T > 0 along the last axis."""
    if temperature <= 0.0:
        raise ValueError(f"Temperature must be > 0, got {temperature}")
    scaled = np.asarray(logits, dtype=np.float64) / float(temperature)
    shifted = scaled - np.max(scaled, axis=-1, keepdims=True)
    exp_vals = np.exp(shifted)
    return exp_vals / np.sum(exp_vals, axis=-1, keepdims=True)


def compute_nll(logits: np.ndarray, targets: np.ndarray, temperature: float = 1.0) -> float:
    """Compute mean Negative Log-Likelihood (cross-entropy) for `(N, C)` logits and `(N,)` integer targets."""
    if temperature <= 0.0:
        raise ValueError(f"Temperature must be > 0, got {temperature}")
    logits_arr = np.asarray(logits, dtype=np.float64)
    targets_arr = np.asarray(targets, dtype=np.int64).ravel()
    if logits_arr.ndim != 2:
        logits_arr = logits_arr.reshape(-1, logits_arr.shape[-1])
    if logits_arr.shape[0] != targets_arr.shape[0]:
        raise ValueError(
            f"Logits batch size ({logits_arr.shape[0]}) != targets size ({targets_arr.shape[0]})"
        )

    scaled = logits_arr / float(temperature)
    max_logit = np.max(scaled, axis=-1, keepdims=True)
    log_sum_exp = max_logit.squeeze(-1) + np.log(np.sum(np.exp(scaled - max_logit), axis=-1))
    target_logits = scaled[np.arange(targets_arr.shape[0]), targets_arr]
    return float(np.mean(log_sum_exp - target_logits))


def compute_ece(probs: np.ndarray, targets: np.ndarray, *, n_bins: int = 15) -> float:
    """Compute Expected Calibration Error (ECE) using equal-width confidence bins."""
    if n_bins < 1:
        raise ValueError(f"n_bins must be >= 1, got {n_bins}")

    probs_arr = np.asarray(probs, dtype=np.float64)
    if probs_arr.ndim != 2:
        probs_arr = probs_arr.reshape(-1, probs_arr.shape[-1])
    targets_arr = np.asarray(targets, dtype=np.int64).ravel()

    confidences = np.max(probs_arr, axis=-1)
    predictions = np.argmax(probs_arr, axis=-1)
    accuracies = (predictions == targets_arr).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n_total = float(targets_arr.shape[0])
    if n_total == 0.0:
        return 0.0

    for i in range(n_bins):
        low, high = bin_edges[i], bin_edges[i + 1]
        if i == 0:
            in_bin = (confidences >= low) & (confidences <= high)
        else:
            in_bin = (confidences > low) & (confidences <= high)
        count = int(np.sum(in_bin))
        if count > 0:
            avg_acc = float(np.mean(accuracies[in_bin]))
            avg_conf = float(np.mean(confidences[in_bin]))
            ece += (count / n_total) * abs(avg_acc - avg_conf)

    return float(ece)


def fit_temperature_scaling(
    logits: np.ndarray,
    targets: np.ndarray,
    *,
    n_bins: int = 15,
    t_min: float = 0.25,
    t_max: float = 10.0,
) -> TemperatureScalingResult:
    """Optimize scalar temperature T > 0 to minimize NLL via coarse-to-fine golden-section search.

    NLL(T) is strictly unimodal in log-temperature for standard multiclass softmax models,
    so a log-grid bracket followed by golden-section refinement converges accurately and deterministically.
    """
    logits_arr = np.asarray(logits, dtype=np.float64)
    if logits_arr.ndim != 2:
        logits_arr = logits_arr.reshape(-1, logits_arr.shape[-1])
    targets_arr = np.asarray(targets, dtype=np.int64).ravel()

    nll_before = compute_nll(logits_arr, targets_arr, temperature=1.0)
    ece_before = compute_ece(softmax_temperature(logits_arr, 1.0), targets_arr, n_bins=n_bins)

    # Coarse log-spaced grid to bracket the global minimum
    grid = np.geomspace(t_min, t_max, num=40)
    losses = [compute_nll(logits_arr, targets_arr, temperature=float(t)) for t in grid]
    best_idx = int(np.argmin(losses))
    lo = float(grid[max(0, best_idx - 1)])
    hi = float(grid[min(len(grid) - 1, best_idx + 1)])

    # Golden-section refinement on [lo, hi]
    inv_phi = (np.sqrt(5.0) - 1.0) / 2.0
    c = hi - inv_phi * (hi - lo)
    d = lo + inv_phi * (hi - lo)
    fc = compute_nll(logits_arr, targets_arr, temperature=c)
    fd = compute_nll(logits_arr, targets_arr, temperature=d)

    for _ in range(40):
        if fc < fd:
            hi, d, fd = d, c, fc
            c = hi - inv_phi * (hi - lo)
            fc = compute_nll(logits_arr, targets_arr, temperature=c)
        else:
            lo, c, fc = c, d, fd
            d = lo + inv_phi * (hi - lo)
            fd = compute_nll(logits_arr, targets_arr, temperature=d)

    best_t = float((lo + hi) / 2.0)
    nll_after = compute_nll(logits_arr, targets_arr, temperature=best_t)
    ece_after = compute_ece(softmax_temperature(logits_arr, best_t), targets_arr, n_bins=n_bins)

    return TemperatureScalingResult(
        temperature=round(best_t, 5),
        nll_before=nll_before,
        nll_after=nll_after,
        ece_before=ece_before,
        ece_after=ece_after,
    )


def compute_segmentation_metrics(
    preds: np.ndarray,
    targets: np.ndarray,
    *,
    num_classes: int = 6,
) -> dict[str, Any]:
    """Compute confusion matrix, per-class IoU/F1, mIoU, and macro F1."""
    preds_flat = np.asarray(preds, dtype=np.int64).ravel()
    targets_flat = np.asarray(targets, dtype=np.int64).ravel()
    valid = (targets_flat >= 0) & (targets_flat < num_classes)

    cm = np.bincount(
        num_classes * targets_flat[valid] + preds_flat[valid],
        minlength=num_classes * num_classes,
    ).reshape(num_classes, num_classes)

    tp = np.diag(cm).astype(np.float64)
    fp = cm.sum(axis=0).astype(np.float64) - tp
    fn = cm.sum(axis=1).astype(np.float64) - tp

    iou_denom = tp + fp + fn
    f1_denom = 2.0 * tp + fp + fn

    per_class_iou = np.where(iou_denom > 0, tp / np.maximum(iou_denom, 1.0), np.nan)
    per_class_f1 = np.where(f1_denom > 0, (2.0 * tp) / np.maximum(f1_denom, 1.0), np.nan)

    return {
        "confusion_matrix": cm,
        "per_class_iou": {i: float(per_class_iou[i]) if not np.isnan(per_class_iou[i]) else 0.0 for i in range(num_classes)},
        "per_class_f1": {i: float(per_class_f1[i]) if not np.isnan(per_class_f1[i]) else 0.0 for i in range(num_classes)},
        "miou": float(np.nanmean(per_class_iou)),
        "macro_f1": float(np.nanmean(per_class_f1)),
    }


def build_model_manifest(
    *,
    model_version: str,
    architecture: str,
    input_width: int,
    input_height: int,
    temperature: float,
    confidence_threshold: float = 0.35,
    mean: Sequence[float] = (0.485, 0.456, 0.406),
    std: Sequence[float] = (0.229, 0.224, 0.225),
    input_layout: str = "NCHW",
    enable_clahe: bool = True,
) -> dict[str, Any]:
    """Generate the canonical `models/model_manifest.json` contract consumed by Edge HAL."""
    classes = [HAZARD_CLASS_NAMES[HazardClass(i)] for i in range(6)]
    return {
        "model_version": str(model_version),
        "architecture": str(architecture),
        "input_width": int(input_width),
        "input_height": int(input_height),
        "input_layout": str(input_layout),
        "num_classes": 6,
        "enable_clahe": bool(enable_clahe),
        "temperature": round(float(temperature), 5),
        "confidence_threshold": float(confidence_threshold),
        "mean": [float(x) for x in mean],
        "std": [float(x) for x in std],
        "classes": classes,
    }
