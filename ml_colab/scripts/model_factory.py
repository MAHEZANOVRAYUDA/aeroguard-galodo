"""Shared Hailo-8/8L & ONNX compatible semantic segmentation model factory for Colab NB-02..04.

All returned models share the exact dense logits contract:
    input:  (B, 3, H, W) float32 normalized RGB
    output: (B, 6, H, W) float32 raw class logits
"""

from __future__ import annotations

from typing import Any

SUPPORTED_ARCHITECTURES = (
    "deeplabv3plus-mobilenetv2",
    "unet-mobilenetv2",
    "segformer-b0-bn",
)


def build_segmentation_model(
    arch_name: str,
    num_classes: int = 6,
    *,
    pretrained: bool = True,
) -> Any:
    """Instantiate a semantic segmentation model guaranteed compatible with Edge ONNX & Hailo DFC."""
    import segmentation_models_pytorch as smp

    encoder_weights = "imagenet" if pretrained else None

    if arch_name == "deeplabv3plus-mobilenetv2":
        # Primary recommended architecture: 100% pure Conv+BatchNorm+ReLU6 -> rock-solid Hailo INT8 PTQ/QAT
        return smp.DeepLabV3Plus(
            encoder_name="mobilenet_v2",
            encoder_weights=encoder_weights,
            in_channels=3,
            classes=num_classes,
        )

    if arch_name == "unet-mobilenetv2":
        # Lightweight pure-CNN alternative with sharp spatial skip connections
        return smp.Unet(
            encoder_name="mobilenet_v2",
            encoder_weights=encoder_weights,
            in_channels=3,
            classes=num_classes,
        )

    if arch_name == "segformer-b0-bn":
        # Optional transformer baseline for academic ablation comparison
        return smp.Segformer(
            encoder_name="mit_b0",
            encoder_weights=encoder_weights,
            in_channels=3,
            classes=num_classes,
        )

    raise ValueError(
        f"Unsupported architecture '{arch_name}'. Choose one of: {', '.join(SUPPORTED_ARCHITECTURES)}"
    )
