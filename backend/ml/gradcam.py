"""Dual Grad-CAM explainability for ResNet18 and EfficientNet-B0."""

from __future__ import annotations

import io
from typing import Optional

import cv2
import numpy as np
import torch
from PIL import Image
from pytorch_grad_cam import GradCAM
from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget

from backend.ml.model_loader import ModelBundle, get_model_bundle
from backend.ml.preprocessing import PaddingMetadata, preprocess_for_models
from backend.ml.schemas import CLASS_DISPLAY_NAMES, GradCAMArtifacts


def _encode_rgb_png(rgb_array: np.ndarray) -> bytes:
    img = Image.fromarray(rgb_array.astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _colorize_heatmap(cam_2d: np.ndarray) -> np.ndarray:
    """Convert normalized [0, 1] 2D CAM to RGB heatmap using JET colormap."""
    cam_uint8 = np.uint8(np.clip(cam_2d, 0.0, 1.0) * 255.0)
    bgr = cv2.applyColorMap(cam_uint8, cv2.COLORMAP_JET)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def _blend_overlay(original_rgb: np.ndarray, heatmap_rgb: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    blended = (1.0 - alpha) * original_rgb.astype(np.float32) + alpha * heatmap_rgb.astype(np.float32)
    return np.clip(blended, 0, 255).astype(np.uint8)


def _reverse_efficientnet_padding(cam_320: np.ndarray, pad: PaddingMetadata) -> np.ndarray:
    """Crop black padding from 320x320 CAM and resize back to original MRI dimensions."""
    y0 = max(0, pad.pad_top)
    x0 = max(0, pad.pad_left)
    y1 = min(cam_320.shape[0], y0 + pad.resized_height)
    x1 = min(cam_320.shape[1], x0 + pad.resized_width)

    cropped = cam_320[y0:y1, x0:x1]
    if cropped.size == 0:
        cropped = cam_320

    restored = cv2.resize(
        cropped.astype(np.float32),
        (pad.orig_width, pad.orig_height),
        interpolation=cv2.INTER_LINEAR,
    )
    max_val = float(restored.max())
    min_val = float(restored.min())
    if max_val > min_val:
        restored = (restored - min_val) / (max_val - min_val)
    else:
        restored = np.zeros_like(restored, dtype=np.float32)
    return restored


def _compute_cam(
    model: torch.nn.Module,
    target_layer: torch.nn.Module,
    input_tensor: torch.Tensor,
    target_index: int,
    device: torch.device,
) -> np.ndarray:
    targets = [ClassifierOutputTarget(target_index)]
    with torch.enable_grad():
        with GradCAM(model=model, target_layers=[target_layer]) as cam:
            grayscale_cam = cam(input_tensor=input_tensor.to(device), targets=targets)
    cam_2d = grayscale_cam[0]
    cam_2d = np.nan_to_num(cam_2d, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(cam_2d, 0.0, 1.0)


def generate_dual_gradcam(
    image_bytes: bytes,
    target_index: int,
    bundle: Optional[ModelBundle] = None,
    overlay_alpha: float = 0.45,
) -> GradCAMArtifacts:
    """Generate actual Grad-CAM heatmaps & overlays for both models for a target class."""
    active_bundle = bundle or get_model_bundle()
    config = active_bundle.config

    if target_index < 0 or target_index >= len(config.classes):
        raise ValueError(f"Invalid target_index {target_index} for {len(config.classes)} classes.")

    target_class = config.classes[target_index]
    inputs = preprocess_for_models(image_bytes, config)

    orig_rgb = np.asarray(inputs.original_rgb, dtype=np.uint8)
    orig_w, orig_h = inputs.original_rgb.size

    # 1. ResNet18 Grad-CAM (224x224 direct resize -> resize back to original)
    resnet_cam_224 = _compute_cam(
        model=active_bundle.resnet18,
        target_layer=active_bundle.resnet18.layer4[-1],
        input_tensor=inputs.resnet18_tensor,
        target_index=target_index,
        device=active_bundle.device,
    )
    resnet_cam_orig = cv2.resize(
        resnet_cam_224.astype(np.float32),
        (orig_w, orig_h),
        interpolation=cv2.INTER_LINEAR,
    )

    # 2. EfficientNet-B0 Grad-CAM (320x320 aspect-ratio padded -> reverse padding -> original)
    eff_cam_320 = _compute_cam(
        model=active_bundle.efficientnet_b0,
        target_layer=active_bundle.efficientnet_b0.features[-1],
        input_tensor=inputs.efficientnet_tensor,
        target_index=target_index,
        device=active_bundle.device,
    )
    eff_cam_orig = _reverse_efficientnet_padding(eff_cam_320, inputs.efficientnet_padding)

    # 3. Weighted combined attention map using ensemble weights
    w_res = config.models["resnet18"].weight
    w_eff = config.models["efficientnet_b0"].weight
    combined_cam = (w_res * resnet_cam_orig) + (w_eff * eff_cam_orig)
    c_max, c_min = float(combined_cam.max()), float(combined_cam.min())
    if c_max > c_min:
        combined_cam = (combined_cam - c_min) / (c_max - c_min)

    resnet_heat = _colorize_heatmap(resnet_cam_orig)
    eff_heat = _colorize_heatmap(eff_cam_orig)
    combined_heat = _colorize_heatmap(combined_cam)

    return GradCAMArtifacts(
        target_class=target_class,
        target_display_name=CLASS_DISPLAY_NAMES.get(target_class, target_class),
        target_index=target_index,
        original_png=_encode_rgb_png(orig_rgb),
        resnet18_heatmap_png=_encode_rgb_png(resnet_heat),
        resnet18_overlay_png=_encode_rgb_png(_blend_overlay(orig_rgb, resnet_heat, overlay_alpha)),
        efficientnet_b0_heatmap_png=_encode_rgb_png(eff_heat),
        efficientnet_b0_overlay_png=_encode_rgb_png(_blend_overlay(orig_rgb, eff_heat, overlay_alpha)),
        combined_overlay_png=_encode_rgb_png(_blend_overlay(orig_rgb, combined_heat, overlay_alpha)),
    )
