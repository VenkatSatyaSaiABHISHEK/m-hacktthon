"""Structured schemas for Google ADK multi-agent execution and verification."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AIDraftReportSchema(BaseModel):
    case_code: str
    mri_image_reference: str
    resnet18_classification: str
    resnet18_top_score: float
    efficientnet_b0_classification: str
    efficientnet_b0_top_score: float
    ensemble_classification: str
    ensemble_scores: Dict[str, float]
    models_agree: bool
    calibration_status: str = "uncalibrated"
    explainability_summary: str
    heatmap_references: List[str] = Field(default_factory=list)
    uncertainty_summary: str
    uncertainty_flags: List[str] = Field(default_factory=list)
    model_limitations: List[str] = Field(default_factory=list)
    doctor_review_requirement: str = (
        "MANDATORY: This AI-generated draft is a research prototype output and has NOT been "
        "clinically validated. A qualified specialist doctor must review, edit, and approve "
        "this report before any findings are released to the patient."
    )
    narrative_summary: str


class VerificationResult(BaseModel):
    status: str  # 'verified' | 'flagged' | 'failed'
    issues: List[str] = Field(default_factory=list)
    checked_fields: List[str] = Field(default_factory=list)


class AgentPipelineResult(BaseModel):
    run_id: str
    status: str  # 'completed' | 'incomplete' | 'failed'
    coordinator_summary: str
    verification: VerificationResult
    draft_report: Optional[AIDraftReportSchema] = None
    draft_text: Optional[str] = None
    error_message: Optional[str] = None
