"""Unit tests for Task 12: ECE calibration, Temperature Scaling, segmentation metrics, and manifest builder."""

from __future__ import annotations

import numpy as np
import pytest

from ml_colab.scripts.calibration_ece import (
    build_model_manifest,
    compute_ece,
    compute_nll,
    compute_segmentation_metrics,
    fit_temperature_scaling,
    softmax_temperature,
)


def test_softmax_temperature_probabilities_sum_to_one() -> None:
    logits = np.array([[10.0, 2.0, -1.0], [0.5, 0.5, 0.5]], dtype=np.float32)
    probs = softmax_temperature(logits, temperature=1.5)
    assert probs.shape == logits.shape
    np.testing.assert_allclose(probs.sum(axis=-1), np.ones(2), atol=1e-6)
    assert np.all(probs >= 0.0) and np.all(probs <= 1.0)


def test_compute_ece_detects_overconfident_predictions() -> None:
    # Overconfident: 99% confidence on class 0, but only 50% actually class 0
    probs = np.tile(np.array([0.99, 0.01, 0.0, 0.0, 0.0, 0.0], dtype=np.float64), (100, 1))
    targets = np.array([0] * 50 + [1] * 50, dtype=np.int64)
    ece = compute_ece(probs, targets, n_bins=15)
    assert ece == pytest.approx(0.49, abs=0.02)

    # Perfectly calibrated: 100% confident and 100% correct
    targets_perfect = np.zeros(100, dtype=np.int64)
    ece_perfect = compute_ece(probs, targets_perfect, n_bins=15)
    assert ece_perfect < 0.02


def test_fit_temperature_scaling_reduces_nll_and_ece_on_overconfident_logits() -> None:
    rng = np.random.default_rng(42)
    n_samples = 1000
    num_classes = 6
    targets = rng.integers(0, num_classes, size=n_samples)

    # Generate overconfident logits (scaled up by 4x with 30% label noise)
    logits = rng.normal(0.0, 1.0, size=(n_samples, num_classes)).astype(np.float64)
    for i in range(n_samples):
        if i % 10 < 7:
            logits[i, targets[i]] += 4.5
        else:
            wrong_cls = (targets[i] + 1) % num_classes
            logits[i, wrong_cls] += 4.5

    nll_before = compute_nll(logits, targets, temperature=1.0)
    ece_before = compute_ece(softmax_temperature(logits, 1.0), targets, n_bins=15)

    result = fit_temperature_scaling(logits, targets, n_bins=15)

    assert result.temperature > 1.2
    assert result.nll_after < nll_before
    assert result.ece_after < ece_before


def test_compute_segmentation_metrics_returns_accurate_miou_and_f1() -> None:
    targets = np.array([[0, 0, 2, 2], [3, 3, 4, 5]], dtype=np.int64)
    preds = np.array([[0, 0, 2, 2], [3, 3, 4, 5]], dtype=np.int64)
    metrics = compute_segmentation_metrics(preds, targets, num_classes=6)
    assert metrics["miou"] == pytest.approx(1.0)
    assert metrics["macro_f1"] == pytest.approx(1.0)
    assert metrics["confusion_matrix"].shape == (6, 6)

    # Introduce 1 error on class 5 -> class 4
    preds_err = preds.copy()
    preds_err[1, 3] = 4
    metrics_err = compute_segmentation_metrics(preds_err, targets, num_classes=6)
    assert 0.5 < metrics_err["miou"] < 1.0
    assert metrics_err["per_class_iou"][5] == pytest.approx(0.0)


def test_build_model_manifest_conforms_to_edge_schema() -> None:
    manifest = build_model_manifest(
        model_version="galodo-seg-v1.0",
        architecture="segformer-b0-bn",
        input_width=512,
        input_height=512,
        temperature=1.42,
        confidence_threshold=0.35,
    )
    assert manifest["num_classes"] == 6
    assert manifest["input_layout"] == "NCHW"
    assert manifest["temperature"] == pytest.approx(1.42)
    assert manifest["classes"] == [
        "background",
        "normal_water",
        "flood_galodo",
        "landslide_scar",
        "debris_blocked_road",
        "affected_structure",
    ]
