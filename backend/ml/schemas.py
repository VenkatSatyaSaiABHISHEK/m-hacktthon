"""Pydantic schemas for MarsShotX ML inference, uncertainty, and Grad-CAM."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


CLASS_DISPLAY_NAMES: Dict[str, str] = {
    "glioma": "Glioma",
    "meningioma": "Meningioma",
    "notumor": "No Tumour",
    "pituitary": "Pituitary Tumour",
}


class ModelSpecConfig(BaseModel):
    architecture: str
    file: str
    image_size: int
    resize: str
    weight: float


class NormalizationConfig(BaseModel):
    mean: List[float]
    std: List[float]


class DatasetConfig(BaseModel):
    source: str
    training_images: int
    validation_images: int
    testing_images: int
    external_mri_training_data: bool
    imagenet_pretrained: bool


class LimitationsConfig(BaseModel):
    clinically_validated: bool = False
    confidence_calibrated: bool = False
    external_generalization_verified: bool = False
    specialist_review_required: bool = True


class MarsShotConfig(BaseModel):
    project: str
    version: str
    classes: List[str]
    num_classes: int
    models: Dict[str, ModelSpecConfig]
    normalization: NormalizationConfig
    dataset: DatasetConfig
    limitations: LimitationsConfig


class SingleModelPrediction(BaseModel):
    model_name: str
    architecture: str
    predicted_class: str
    predicted_display_name: str
    predicted_index: int
    class_scores: Dict[str, float]
    top_score: float
    processing_time_ms: float


class UncertaintyIndicators(BaseModel):
    models_agree: bool
    prediction_entropy: float
    normalized_entropy: float
    top_two_margin: float
    low_confidence_flag: bool
    manual_review_required: bool = True
    experimental_rules_note: str = (
        "Uncertainty thresholds and flags are experimental and unvalidated. "
        "High model confidence or agreement does not guarantee correctness. "
        "All cases, including No Tumour predictions, require specialist doctor review."
    )
    flags: List[str] = Field(default_factory=list)


class EnsemblePredictionResult(BaseModel):
    classes: List[str]
    resnet18: SingleModelPrediction
    efficientnet_b0: SingleModelPrediction
    ensemble_class: str
    ensemble_display_name: str
    ensemble_index: int
    ensemble_scores: Dict[str, float]
    ensemble_top_score: float
    ensemble_weights: Dict[str, float]
    calibration_status: str = "uncalibrated"
    uncertainty: UncertaintyIndicators
    processing_time_ms: float
    model_version: str
    limitations: List[str]


class GradCAMArtifacts(BaseModel):
    target_class: str
    target_display_name: str
    target_index: int
    original_png: bytes
    resnet18_heatmap_png: bytes
    resnet18_overlay_png: bytes
    efficientnet_b0_heatmap_png: bytes
    efficientnet_b0_overlay_png: bytes
    combined_overlay_png: bytes
    disclaimer: str = (
        "Grad-CAM is an attention visualization only. It is NOT a verified tumour "
        "boundary, segmentation, tumour size, tumour stage, location, or severity measurement."
    )
