"""Weighted ensemble combination for MarsShotX."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np


def compute_weighted_ensemble(
    classes: List[str],
    resnet_probs: np.ndarray,
    eff_probs: np.ndarray,
    weight_resnet: float,
    weight_eff: float,
) -> Tuple[str, int, Dict[str, float], float]:
    """Combine softmax probabilities using saved weights from config.json.

    Formula: ensemble_scores = weight_v1 * resnet_scores + weight_v2 * efficientnet_scores
    """
    if resnet_probs.shape != (len(classes),) or eff_probs.shape != (len(classes),):
        raise ValueError(
            f"Probability vector shape mismatch: expected ({len(classes)},), "
            f"got {resnet_probs.shape} and {eff_probs.shape}."
        )

    combined = (weight_resnet * resnet_probs) + (weight_eff * eff_probs)
    total = float(combined.sum())
    if total > 0.0 and abs(total - 1.0) > 1e-4:
        combined = combined / total

    best_idx = int(np.argmax(combined))
    best_class = classes[best_idx]
    scores_dict = {cls: float(combined[i]) for i, cls in enumerate(classes)}
    top_score = float(combined[best_idx])
    return best_class, best_idx, scores_dict, top_score
