"""Deterministic Python tools for Google ADK agents (no PII, no fake outputs)."""

from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

from backend.agents.schemas import AIDraftReportSchema, VerificationResult
from backend.ml.gradcam import generate_dual_gradcam
from backend.ml.inference import run_mri_inference
from backend.ml.schemas import CLASS_DISPLAY_NAMES
from backend.services.db_service import get_db_service
from backend.services.storage_service import get_storage_service


def strip_thinking_tags(text: str) -> str:
    """Remove hidden reasoning blocks (e.g. Qwen3 <think>...</think>) from LLM output."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


def run_ml_inference_tool(case_id: str, image_bytes: bytes) -> Dict[str, Any]:
    """Deterministic tool: run ResNet18, EfficientNet-B0, and weighted ensemble on stored MRI."""
    db = get_db_service()

    result = run_mri_inference(image_bytes)
    db.save_ml_prediction(
        case_id=case_id,
        pred_data={
            "model_version": result.model_version,
            "resnet18_class": result.resnet18.predicted_class,
            "resnet18_scores": result.resnet18.class_scores,
            "efficientnet_b0_class": result.efficientnet_b0.predicted_class,
            "efficientnet_b0_scores": result.efficientnet_b0.class_scores,
            "ensemble_class": result.ensemble_class,
            "ensemble_scores": result.ensemble_scores,
            "ensemble_weights": result.ensemble_weights,
            "models_agree": result.uncertainty.models_agree,
            "prediction_entropy": result.uncertainty.prediction_entropy,
            "normalized_entropy": result.uncertainty.normalized_entropy,
            "top_two_margin": result.uncertainty.top_two_margin,
            "low_confidence_flag": result.uncertainty.low_confidence_flag,
            "manual_review_required": result.uncertainty.manual_review_required,
            "calibration_status": result.calibration_status,
            "uncertainty_flags": result.uncertainty.flags,
            "limitations": result.limitations,
            "processing_time_ms": result.processing_time_ms,
        },
    )
    return result.model_dump()


_uploads = ThreadPoolExecutor(max_workers=3, thread_name_prefix="heatmap")


def generate_gradcam_tool(case_id: str, target_index: int, image_bytes: bytes) -> Dict[str, Any]:
    """Deterministic tool: generate dual Grad-CAM heatmaps & overlays and store privately."""
    db = get_db_service()
    storage = get_storage_service()

    artifacts = generate_dual_gradcam(image_bytes=image_bytes, target_index=target_index)

    files_to_store = [
        ("original", "original", f"cases/{case_id}/gradcam/original.png", artifacts.original_png),
        ("resnet18", "heatmap", f"cases/{case_id}/gradcam/resnet18_heatmap.png", artifacts.resnet18_heatmap_png),
        ("resnet18", "overlay", f"cases/{case_id}/gradcam/resnet18_overlay.png", artifacts.resnet18_overlay_png),
        ("efficientnet_b0", "heatmap", f"cases/{case_id}/gradcam/efficientnet_b0_heatmap.png", artifacts.efficientnet_b0_heatmap_png),
        ("efficientnet_b0", "overlay", f"cases/{case_id}/gradcam/efficientnet_b0_overlay.png", artifacts.efficientnet_b0_overlay_png),
        ("ensemble", "combined", f"cases/{case_id}/gradcam/combined_overlay.png", artifacts.combined_overlay_png),
    ]

    rows = []
    futures = []
    for model_name, map_type, path, data in files_to_store:
        revision = str(uuid.uuid4())
        futures.append(_uploads.submit(storage.upload_bytes, path, data, "image/png", revision))
        rows.append(
            {
                "id": revision,
                "case_id": case_id,
                "target_class": artifacts.target_class,
                "target_index": artifacts.target_index,
                "model_name": model_name,
                "map_type": map_type,
                "storage_path": path,
                "released_to_patient": False,
                "disclaimer": artifacts.disclaimer,
            }
        )
    for future in futures:
        future.result()
    db.save_heatmaps(rows)

    return {
        "target_class": artifacts.target_class,
        "target_display_name": artifacts.target_display_name,
        "target_index": artifacts.target_index,
        "heatmap_paths": [row["storage_path"] for row in rows],
        "disclaimer": artifacts.disclaimer,
    }


def deterministic_verify_report(
    draft: AIDraftReportSchema,
    ml_result: Dict[str, Any],
    gradcam_result: Dict[str, Any],
) -> VerificationResult:
    """Deterministic Python verification of numerical scores, classes, heatmaps, and limitations."""
    issues: List[str] = []
    checked: List[str] = []

    checked.append("ensemble_classification")
    if draft.ensemble_classification != ml_result["ensemble_class"]:
        issues.append(
            f"Ensemble class mismatch: draft='{draft.ensemble_classification}' vs ML='{ml_result['ensemble_class']}'."
        )

    checked.append("individual_classifications")
    if draft.resnet18_classification != ml_result["resnet18"]["predicted_class"]:
        issues.append("ResNet18 classification mismatch.")
    if draft.efficientnet_b0_classification != ml_result["efficientnet_b0"]["predicted_class"]:
        issues.append("EfficientNet-B0 classification mismatch.")

    checked.append("ensemble_scores")
    actual_scores = ml_result["ensemble_scores"]
    for cls, actual_val in actual_scores.items():
        draft_val = draft.ensemble_scores.get(cls)
        if draft_val is None or abs(float(draft_val) - float(actual_val)) > 1e-4:
            issues.append(f"Score mismatch for class '{cls}': draft={draft_val}, actual={actual_val:.4f}.")

    checked.append("calibration_status")
    if draft.calibration_status != "uncalibrated":
        issues.append("Calibration status must be explicitly 'uncalibrated'.")

    checked.append("heatmap_references")
    expected_paths = set(gradcam_result.get("heatmap_paths", []))
    if not expected_paths.issubset(set(draft.heatmap_references)):
        issues.append("Draft report is missing one or more generated Grad-CAM heatmap references.")

    checked.append("mandatory_limitations")
    if len(draft.model_limitations) < 3:
        issues.append("Draft report must include mandatory research prototype limitations.")

    # Check for forbidden clinical claims in narrative_summary
    checked.append("unsupported_clinical_claims")
    forbidden_patterns = [
        r"\bstage\s+(?:I|II|III|IV|1|2|3|4)\b",
        r"\b\d+(?:\.\d+)?\s*(?:cm|mm)\b",
        r"\bclinically\s+validated\b",
        r"\b100%\s+certain\b",
        r"\bprescribe\b",
    ]
    for pattern in forbidden_patterns:
        if re.search(pattern, draft.narrative_summary, flags=re.IGNORECASE):
            issues.append(f"Unsupported clinical claim detected matching pattern: {pattern}")

    status = "verified" if not issues else "flagged"
    return VerificationResult(status=status, issues=issues, checked_fields=checked)


def format_draft_report_text(draft: AIDraftReportSchema) -> str:
    """Format structured AI draft report into clean clinical-style review text."""
    ens_display = CLASS_DISPLAY_NAMES.get(draft.ensemble_classification, draft.ensemble_classification)
    res_display = CLASS_DISPLAY_NAMES.get(draft.resnet18_classification, draft.resnet18_classification)
    eff_display = CLASS_DISPLAY_NAMES.get(draft.efficientnet_b0_classification, draft.efficientnet_b0_classification)

    scores_lines = "\n".join(
        f"  - {CLASS_DISPLAY_NAMES.get(k, k)}: {v * 100:.2f}% (uncalibrated)"
        for k, v in draft.ensemble_scores.items()
    )
    limits_lines = "\n".join(f"  - {lim}" for lim in draft.model_limitations)

    return (
        f"CARESYNC MRI · TEAM AVISHKAR — AI DRAFT REPORT (FOR DOCTOR REVIEW ONLY)\n"
        f"================================================================\n"
        f"Case Reference: {draft.case_code}\n"
        f"MRI Image Reference: {draft.mri_image_reference}\n\n"
        f"1. MODEL CLASSIFICATION OUTPUTS (UNCALIBRATED)\n"
        f"  - Weighted Ensemble (0.3 ResNet18 + 0.7 EfficientNet-B0): {ens_display}\n"
        f"  - ResNet18: {res_display} ({draft.resnet18_top_score * 100:.2f}%)\n"
        f"  - EfficientNet-B0: {eff_display} ({draft.efficientnet_b0_top_score * 100:.2f}%)\n"
        f"  - Model Agreement: {'Yes' if draft.models_agree else 'No (Disagreement Flagged)'}\n"
        f"  - Calibration Status: {draft.calibration_status.upper()}\n\n"
        f"2. ENSEMBLE CLASS SCORES\n{scores_lines}\n\n"
        f"3. AI NARRATIVE SUMMARY\n{draft.narrative_summary}\n\n"
        f"4. EXPLAINABILITY (DUAL GRAD-CAM)\n{draft.explainability_summary}\n\n"
        f"5. UNCERTAINTY & SAFETY ASSESSMENT\n{draft.uncertainty_summary}\n\n"
        f"6. MANDATORY LIMITATIONS\n{limits_lines}\n\n"
        f"7. DOCTOR REVIEW REQUIREMENT\n{draft.doctor_review_requirement}\n"
    )
