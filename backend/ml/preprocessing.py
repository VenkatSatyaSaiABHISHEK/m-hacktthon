"""Image validation and model-specific preprocessing for MarsShotX."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Tuple

import numpy as np
import torch
from PIL import Image, ImageOps, UnidentifiedImageError
from torchvision import transforms

from backend.ml.schemas import MarsShotConfig


ALLOWED_FORMATS = {"JPEG", "PNG"}
MIN_IMAGE_DIM = 32
MAX_IMAGE_BYTES = 15 * 1024 * 1024  # 15 MB


class ImageValidationError(ValueError):
    """Raised when an uploaded MRI image fails validation."""


@dataclass
class PaddingMetadata:
    orig_width: int
    orig_height: int
    target_size: int
    resized_width: int
    resized_height: int
    pad_left: int
    pad_top: int


@dataclass
class PreprocessedInputs:
    original_rgb: Image.Image
    resnet18_tensor: torch.Tensor
    efficientnet_tensor: torch.Tensor
    efficientnet_padding: PaddingMetadata


def validate_and_load_image(image_bytes: bytes) -> Image.Image:
    """Validate raw uploaded bytes and return an RGB PIL Image."""
    if not image_bytes:
        raise ImageValidationError("Uploaded file is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ImageValidationError("Uploaded image exceeds the 15 MB size limit.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in ALLOWED_FORMATS:
                raise ImageValidationError(
                    f"Unsupported image format '{img_format or 'UNKNOWN'}'. Only JPEG and PNG are supported."
                )
            img.verify()
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError(f"Invalid or corrupted image file: {exc}") from exc

    # Re-open after verify() to decode pixels safely
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        rgb = img.convert("RGB")

    width, height = rgb.size
    if width < MIN_IMAGE_DIM or height < MIN_IMAGE_DIM:
        raise ImageValidationError(
            f"Image dimensions ({width}x{height}) are too small. Minimum is {MIN_IMAGE_DIM}x{MIN_IMAGE_DIM}."
        )

    arr = np.asarray(rgb, dtype=np.uint8)
    if float(arr.std()) < 1e-3:
        raise ImageValidationError("Image appears blank or uniform and cannot be analyzed as an MRI.")

    return rgb


def preprocess_resnet18(rgb: Image.Image, config: MarsShotConfig) -> torch.Tensor:
    """Direct resize to 224x224, RGB, ImageNet normalization."""
    spec = config.models["resnet18"]
    size = spec.image_size
    transform = transforms.Compose(
        [
            transforms.Resize((size, size), interpolation=transforms.InterpolationMode.BILINEAR),
            transforms.ToTensor(),
            transforms.Normalize(mean=config.normalization.mean, std=config.normalization.std),
        ]
    )
    return transform(rgb).unsqueeze(0)


def preprocess_efficientnet_b0(
    rgb: Image.Image, config: MarsShotConfig
) -> Tuple[torch.Tensor, PaddingMetadata]:
    """Aspect-ratio preserving resize + black padding to 320x320, ImageNet normalization."""
    spec = config.models["efficientnet_b0"]
    target_size = spec.image_size
    orig_w, orig_h = rgb.size

    scale = target_size / float(max(orig_w, orig_h))
    new_w = max(1, int(round(orig_w * scale)))
    new_h = max(1, int(round(orig_h * scale)))

    resized = rgb.resize((new_w, new_h), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (target_size, target_size), (0, 0, 0))
    pad_left = (target_size - new_w) // 2
    pad_top = (target_size - new_h) // 2
    canvas.paste(resized, (pad_left, pad_top))

    tensor = transforms.Compose(
        [
            transforms.ToTensor(),
            transforms.Normalize(mean=config.normalization.mean, std=config.normalization.std),
        ]
    )(canvas).unsqueeze(0)

    metadata = PaddingMetadata(
        orig_width=orig_w,
        orig_height=orig_h,
        target_size=target_size,
        resized_width=new_w,
        resized_height=new_h,
        pad_left=pad_left,
        pad_top=pad_top,
    )
    return tensor, metadata


def preprocess_for_models(image_bytes: bytes, config: MarsShotConfig) -> PreprocessedInputs:
    """Validate and preprocess an MRI image for both ResNet18 and EfficientNet-B0."""
    rgb = validate_and_load_image(image_bytes)
    resnet_tensor = preprocess_resnet18(rgb, config)
    eff_tensor, eff_padding = preprocess_efficientnet_b0(rgb, config)
    return PreprocessedInputs(
        original_rgb=rgb,
        resnet18_tensor=resnet_tensor,
        efficientnet_tensor=eff_tensor,
        efficientnet_padding=eff_padding,
    )
