"""End-to-end MRI inference pipeline for ResNet18, EfficientNet-B0, and Weighted Ensemble."""

from __future__ import annotations

import time
from typing import List, Optional

import numpy as np
import torch
import torch.nn.functional as F

from backend.ml.ensemble import compute_weighted_ensemble
from backend.ml.model_loader import ModelBundle, get_model_bundle
from backend.ml.preprocessing import preprocess_for_models
from backend.ml.schemas import (
    CLASS_DISPLAY_NAMES,
    EnsemblePredictionResult,
    MarsShotConfig,
    SingleModelPrediction,
)
from backend.ml.uncertainty import compute_uncertainty_indicators


def _build_limitations(config: MarsShotConfig) -> List[str]:
    limitations = [
        "Research prototype only — NOT clinically validated and NOT approved for autonomous diagnosis.",
        "Reported 99.34% ensemble accuracy is from an internal test split (758 images); external MRI generalization is unverified and previous external image predictions have failed.",
        "Confidence scores are uncalibrated softmax probabilities and must not be interpreted as calibrated diagnostic probabilities.",
        "High model confidence and model agreement do not guarantee correctness.",
        "All cases, including 'No Tumour' predictions, require qualified specialist doctor review.",
    ]
    if not config.dataset.external_mri_training_data:
        limitations.append("Trained exclusively on the official MarsShotX dataset without external clinical MRI cohorts.")
    return limitations


def _run_single_model(
    model: torch.nn.Module,
    tensor: torch.Tensor,
    device: torch.device,
    classes: List[str],
    model_name: str,
    architecture: str,
) -> tuple[SingleModelPrediction, np.ndarray]:
    t0 = time.perf_counter()
    with torch.no_grad():
        logits = model(tensor.to(device))
        probs_tensor = F.softmax(logits, dim=1).squeeze(0).cpu()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    probs = probs_tensor.numpy().astype(np.float64)
    pred_idx = int(np.argmax(probs))
    pred_cls = classes[pred_idx]
    scores = {cls: float(probs[i]) for i, cls in enumerate(classes)}

    prediction = SingleModelPrediction(
        model_name=model_name,
        architecture=architecture,
        predicted_class=pred_cls,
        predicted_display_name=CLASS_DISPLAY_NAMES.get(pred_cls, pred_cls),
        predicted_index=pred_idx,
        class_scores=scores,
        top_score=float(probs[pred_idx]),
        processing_time_ms=round(elapsed_ms, 2),
    )
    return prediction, probs


def run_mri_inference(
    image_bytes: bytes,
    bundle: Optional[ModelBundle] = None,
) -> EnsemblePredictionResult:
    """Validate, preprocess, and run both trained models + weighted ensemble on MRI bytes."""
    total_t0 = time.perf_counter()
    active_bundle = bundle or get_model_bundle()
    config = active_bundle.config

    inputs = preprocess_for_models(image_bytes, config)

    resnet_pred, resnet_probs = _run_single_model(
        model=active_bundle.resnet18,
        tensor=inputs.resnet18_tensor,
        device=active_bundle.device,
        classes=config.classes,
        model_name="resnet18",
        architecture=config.models["resnet18"].architecture,
    )

    eff_pred, eff_probs = _run_single_model(
        model=active_bundle.efficientnet_b0,
        tensor=inputs.efficientnet_tensor,
        device=active_bundle.device,
        classes=config.classes,
        model_name="efficientnet_b0",
        architecture=config.models["efficientnet_b0"].architecture,
    )

    w_resnet = config.models["resnet18"].weight
    w_eff = config.models["efficientnet_b0"].weight

    ens_class, ens_idx, ens_scores, ens_top = compute_weighted_ensemble(
        classes=config.classes,
        resnet_probs=resnet_probs,
        eff_probs=eff_probs,
        weight_resnet=w_resnet,
        weight_eff=w_eff,
    )

    uncertainty = compute_uncertainty_indicators(
        resnet_class=resnet_pred.predicted_class,
        eff_class=eff_pred.predicted_class,
        ensemble_scores=ens_scores,
    )

    total_ms = (time.perf_counter() - total_t0) * 1000.0

    return EnsemblePredictionResult(
        classes=config.classes,
        resnet18=resnet_pred,
        efficientnet_b0=eff_pred,
        ensemble_class=ens_class,
        ensemble_display_name=CLASS_DISPLAY_NAMES.get(ens_class, ens_class),
        ensemble_index=ens_idx,
        ensemble_scores=ens_scores,
        ensemble_top_score=ens_top,
        ensemble_weights={"resnet18": w_resnet, "efficientnet_b0": w_eff},
        calibration_status="uncalibrated",
        uncertainty=uncertainty,
        processing_time_ms=round(total_ms, 2),
        model_version=config.version,
        limitations=_build_limitations(config),
    )
