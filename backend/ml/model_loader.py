"""Safe model loader for MarsShotX trained PyTorch checkpoints."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import torch
import torch.nn as nn
from torchvision import models

from backend.ml.schemas import MarsShotConfig


DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


class ModelLoadError(RuntimeError):
    """Raised when model configuration or checkpoints are missing or incompatible."""


@dataclass
class ModelBundle:
    config: MarsShotConfig
    device: torch.device
    resnet18: nn.Module
    efficientnet_b0: nn.Module
    model_dir: Path


_cached_bundle: Optional[ModelBundle] = None


def resolve_model_dir(model_dir: Optional[str | Path] = None) -> Path:
    if model_dir is not None:
        return Path(model_dir)
    env_dir = os.getenv("MODEL_DIRECTORY")
    if env_dir:
        return Path(env_dir)
    return DEFAULT_MODEL_DIR


def load_config(model_dir: Path) -> MarsShotConfig:
    config_path = model_dir / "config.json"
    if not config_path.is_file():
        raise ModelLoadError(f"Missing model configuration file: {config_path}")
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        return MarsShotConfig.model_validate(raw)
    except Exception as exc:
        raise ModelLoadError(f"Invalid config.json at {config_path}: {exc}") from exc


def select_device(preferred: Optional[str] = None) -> torch.device:
    if preferred:
        if preferred == "cuda" and not torch.cuda.is_available():
            raise ModelLoadError("CUDA requested but no CUDA device is available.")
        return torch.device(preferred)
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _build_resnet18(num_classes: int) -> nn.Module:
    model = models.resnet18(weights=None)
    in_features = model.fc.in_features
    model.fc = nn.Linear(in_features, num_classes)
    return model


def _build_efficientnet_b0(num_classes: int) -> nn.Module:
    model = models.efficientnet_b0(weights=None)
    in_features = model.classifier[1].in_features
    model.classifier[1] = nn.Linear(in_features, num_classes)
    return model


def _load_state_dict(model: nn.Module, ckpt_path: Path, device: torch.device, name: str) -> nn.Module:
    if not ckpt_path.is_file():
        raise ModelLoadError(f"Missing {name} checkpoint file: {ckpt_path}")
    try:
        state_dict = torch.load(ckpt_path, map_location=device, weights_only=True)
    except Exception as exc:
        raise ModelLoadError(f"Failed to load {name} checkpoint from {ckpt_path}: {exc}") from exc

    if not isinstance(state_dict, dict):
        raise ModelLoadError(f"Unexpected checkpoint format for {name}: expected state_dict dict.")

    try:
        model.load_state_dict(state_dict, strict=True)
    except Exception as exc:
        raise ModelLoadError(f"Architecture mismatch loading {name} checkpoint: {exc}") from exc

    model.to(device)
    model.eval()
    return model


def load_model_bundle(
    model_dir: Optional[str | Path] = None,
    device_preference: Optional[str] = None,
) -> ModelBundle:
    resolved_dir = resolve_model_dir(model_dir)
    config = load_config(resolved_dir)
    device = select_device(device_preference)

    if "resnet18" not in config.models or "efficientnet_b0" not in config.models:
        raise ModelLoadError("config.json must define both 'resnet18' and 'efficientnet_b0'.")

    resnet_spec = config.models["resnet18"]
    eff_spec = config.models["efficientnet_b0"]

    resnet_model = _load_state_dict(
        _build_resnet18(config.num_classes),
        resolved_dir / resnet_spec.file,
        device,
        "resnet18",
    )
    eff_model = _load_state_dict(
        _build_efficientnet_b0(config.num_classes),
        resolved_dir / eff_spec.file,
        device,
        "efficientnet_b0",
    )

    return ModelBundle(
        config=config,
        device=device,
        resnet18=resnet_model,
        efficientnet_b0=eff_model,
        model_dir=resolved_dir,
    )


def get_model_bundle(
    model_dir: Optional[str | Path] = None,
    device_preference: Optional[str] = None,
) -> ModelBundle:
    """Return cached ModelBundle, loading checkpoints once per process."""
    global _cached_bundle
    if _cached_bundle is None:
        _cached_bundle = load_model_bundle(model_dir=model_dir, device_preference=device_preference)
    return _cached_bundle


def reset_model_bundle() -> None:
    """Clear cached ModelBundle (useful for tests)."""
    global _cached_bundle
    _cached_bundle = None
