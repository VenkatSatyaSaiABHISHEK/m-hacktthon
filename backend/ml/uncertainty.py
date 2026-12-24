"""Experimental uncertainty estimation and safety flags for MarsShotX."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

from backend.ml.schemas import UncertaintyIndicators


# Experimental, unvalidated heuristic thresholds.
EXPERIMENTAL_LOW_CONFIDENCE_THRESHOLD = 0.75
EXPERIMENTAL_MARGIN_THRESHOLD = 0.20
EXPERIMENTAL_ENTROPY_THRESHOLD = 0.55


def compute_uncertainty_indicators(
    resnet_class: str,
    eff_class: str,
    ensemble_scores: Dict[str, float],
) -> UncertaintyIndicators:
    """Compute experimental uncertainty metrics and mandatory review flags."""
    probs = np.array(list(ensemble_scores.values()), dtype=np.float64)
    probs = np.clip(probs, 1e-12, 1.0)
    probs = probs / probs.sum()

    num_classes = len(probs)
    entropy = float(-np.sum(probs * np.log(probs)))
    max_entropy = math.log(num_classes) if num_classes > 1 else 1.0
    normalized_entropy = float(entropy / max_entropy) if max_entropy > 0 else 0.0

    sorted_probs = np.sort(probs)[::-1]
    top_score = float(sorted_probs[0])
    second_score = float(sorted_probs[1]) if len(sorted_probs) > 1 else 0.0
    top_two_margin = float(top_score - second_score)

    models_agree = resnet_class == eff_class

    flags: List[str] = ["uncalibrated_confidence_scores", "mandatory_doctor_review"]
    low_confidence = False

    if not models_agree:
        flags.append("model_disagreement")
        low_confidence = True

    if top_score < EXPERIMENTAL_LOW_CONFIDENCE_THRESHOLD:
        flags.append("experimental_low_top_score")
        low_confidence = True

    if top_two_margin < EXPERIMENTAL_MARGIN_THRESHOLD:
        flags.append("experimental_narrow_top_two_margin")
        low_confidence = True

    if normalized_entropy > EXPERIMENTAL_ENTROPY_THRESHOLD:
        flags.append("experimental_high_prediction_entropy")
        low_confidence = True

    return UncertaintyIndicators(
        models_agree=models_agree,
        prediction_entropy=round(entropy, 6),
        normalized_entropy=round(normalized_entropy, 6),
        top_two_margin=round(top_two_margin, 6),
        low_confidence_flag=low_confidence,
        manual_review_required=True,
        flags=flags,
    )
