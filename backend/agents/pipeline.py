"""Google ADK 6-agent orchestration pipeline using Qwen3-1.7B via Ollama + LiteLLM."""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx

from backend.agents.schemas import (
    AIDraftReportSchema,
    AgentPipelineResult,
    VerificationResult,
)
from backend.agents.tools import (
    deterministic_verify_report,
    format_draft_report_text,
    generate_gradcam_tool,
    run_ml_inference_tool,
    strip_thinking_tags,
)
from backend.config import get_settings
from backend.services.storage_service import get_storage_service
from backend.ml.schemas import CLASS_DISPLAY_NAMES
from backend.services.db_service import get_db_service


async def _check_ollama_available(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{base_url.rstrip('/')}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


async def _run_adk_llm_step(
    agent_name: str,
    instruction: str,
    prompt: str,
    litellm_model: str,
    timeout_seconds: int,
    ollama_base_url: Optional[str] = None,
) -> str:
    """Execute a single Google ADK LlmAgent backed by Groq or Ollama via LiteLLM."""
    from google.adk.agents import LlmAgent
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    if ollama_base_url:
        os.environ["OLLAMA_API_BASE"] = ollama_base_url

    llm_model = LiteLlm(model=litellm_model)
    agent = LlmAgent(
        name=agent_name,
        model=llm_model,
        instruction=instruction,
        description=f"MarsShotX {agent_name}",
    )
    session_service = InMemorySessionService()
    app_name = "marsshotx_agents"
    user_id = "system_coordinator"
    session_id = str(uuid.uuid4())

    await session_service.create_session(app_name=app_name, user_id=user_id, session_id=session_id)
    runner = Runner(agent=agent, app_name=app_name, session_service=session_service)
    content = types.Content(role="user", parts=[types.Part(text=prompt)])

    final_text = ""

    async def _consume() -> str:
        text_parts: List[str] = []
        async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=content):
            if event.is_final_response() and event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "text", None) and not getattr(part, "thought", False):
                        text_parts.append(part.text)
        return "\n".join(text_parts)

    final_text = await asyncio.wait_for(_consume(), timeout=timeout_seconds)
    return strip_thinking_tags(final_text)


def run_multi_agent_pipeline(case_id: str) -> AgentPipelineResult:
    """Run the full 6-agent MarsShotX pipeline for a case.

    Stages executed & logged:
      1. Coordinator Agent (orchestration & status tracking)
      2. MRI Analysis Agent (deterministic ML inference tool)
      3. Explainability Agent (deterministic Dual Grad-CAM tool)
      4. Evidence & Safety Agent (uncertainty & limitation evaluation)
      5. Report Generation Agent (Google ADK + Qwen3-1.7B via Ollama, no PII)
      6. Verification Agent (deterministic Python validation)
    """
    settings = get_settings()
    db = get_db_service()

    case = db.get_case(case_id)
    if not case:
        raise ValueError(f"Case {case_id} not found.")
    if case.get("case_code", "").startswith("VISIT-"):
        raise ValueError("Consultation scans are excluded from AI analysis.")
    images = db.get_case_images(case_id)
    if not images:
        raise ValueError(f"No MRI image uploaded for case {case_id}.")

    use_groq = bool(settings.groq_api_key.strip())
    active_model_label = f"groq/{settings.groq_model}" if use_groq else f"ollama/{settings.ollama_model}"
    run_record = db.create_agent_run(case_id=case_id, model_used=active_model_label)
    run_id = run_record["id"]

    # Step 1: Coordinator starts
    db.add_agent_log(
        agent_run_id=run_id,
        case_id=case_id,
        agent_name="Coordinator Agent",
        step_order=1,
        status="started",
        summary=f"Initiated 6-agent analysis workflow for case {case['case_code']}.",
    )

    # Step 2: MRI Analysis Agent (deterministic ML tool)
    t0 = time.perf_counter()
    db.update_case_stage(case_id, "inferring", "ResNet18 & EfficientNet-B0 Inference", 45)
    try:
        image_bytes = get_storage_service().download_bytes(images[0]["storage_path"])
        ml_result = run_ml_inference_tool(case_id, image_bytes)
        db.update_case_stage(case_id, "inferring", "Ensemble Calculation Completed", 58)
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="MRI Analysis Agent",
            step_order=2,
            status="completed",
            summary=(
                f"Executed ResNet18 ({ml_result['resnet18']['predicted_class']}), "
                f"EfficientNet-B0 ({ml_result['efficientnet_b0']['predicted_class']}), "
                f"and Weighted Ensemble ({ml_result['ensemble_class']})."
            ),
            output_json={
                "ensemble_class": ml_result["ensemble_class"],
                "ensemble_scores": ml_result["ensemble_scores"],
                "models_agree": ml_result["uncertainty"]["models_agree"],
            },
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
    except Exception as exc:
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="MRI Analysis Agent",
            step_order=2,
            status="failed",
            summary="ML inference failed.",
            error_message=str(exc),
        )
        db.update_agent_run(run_id, status="failed", error_message=str(exc))
        db.update_case_stage(case_id, "failed", "ML Inference Failed", 45, error_message=str(exc))
        raise

    # Step 3: Explainability Agent (deterministic Dual Grad-CAM tool)
    t0 = time.perf_counter()
    db.update_case_stage(case_id, "gradcam", "Generating Dual Grad-CAM Heatmaps", 70)
    try:
        gradcam_result = generate_gradcam_tool(case_id, ml_result["ensemble_index"], image_bytes)
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="Explainability Agent",
            step_order=3,
            status="completed",
            summary=(
                f"Generated Dual Grad-CAM attention maps for target class '{gradcam_result['target_class']}'. "
                "Marked as attention visualization only (not tumour boundary)."
            ),
            output_json=gradcam_result,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
    except Exception as exc:
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="Explainability Agent",
            step_order=3,
            status="failed",
            summary="Dual Grad-CAM generation failed.",
            error_message=str(exc),
        )
        db.update_agent_run(run_id, status="failed", error_message=str(exc))
        db.update_case_stage(case_id, "failed", "Grad-CAM Generation Failed", 70, error_message=str(exc))
        raise

    # Step 4: Evidence and Safety Agent
    t0 = time.perf_counter()
    db.update_case_stage(case_id, "agent_analysis", "Evidence & Safety Evaluation", 80)
    unc = ml_result["uncertainty"]
    safety_notes = [
        f"Models agree: {unc['models_agree']}",
        f"Calibration status: {ml_result['calibration_status']} (softmax probabilities are not calibrated)",
        f"Experimental entropy: {unc['normalized_entropy']:.3f}, top-two margin: {unc['top_two_margin']:.3f}",
        f"Low confidence flag (experimental): {unc['low_confidence_flag']}",
        "External MRI generalization is unverified; specialist doctor review is mandatory.",
    ]
    if not case.get("clinical_notes"):
        safety_notes.append("Clinical notes were not provided by technician; clinical correlation required.")

    uncertainty_summary = " | ".join(safety_notes)
    db.add_agent_log(
        agent_run_id=run_id,
        case_id=case_id,
        agent_name="Evidence and Safety Agent",
        step_order=4,
        status="completed",
        summary=f"Evaluated uncertainty flags ({len(unc['flags'])} flags) and mandatory safety constraints.",
        output_json={"flags": unc["flags"], "safety_notes": safety_notes},
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )

    # Step 5: Report Generation Agent (Google ADK + Groq or Ollama, NO PII)
    db.update_case_stage(case_id, "agent_analysis", "AI Draft Report Generation", 88)
    t0 = time.perf_counter()
    narrative_summary: Optional[str] = None
    llm_error: Optional[str] = None

    if use_groq:
        os.environ["GROQ_API_KEY"] = settings.groq_api_key.strip()
        litellm_target = f"groq/{settings.groq_model}"
        llm_available = True
    else:
        litellm_target = f"ollama_chat/{settings.ollama_model}"
        llm_available = asyncio.run(_check_ollama_available(settings.ollama_base_url))
        if not llm_available:
            llm_error = f"Neither GROQ_API_KEY nor local Ollama ({settings.ollama_base_url}) is available."

    if llm_available:
        # Strict PII-free prompt using case_code only
        safe_payload = {
            "case_code": case["case_code"],
            "ensemble_class": CLASS_DISPLAY_NAMES.get(ml_result["ensemble_class"], ml_result["ensemble_class"]),
            "resnet18_class": ml_result["resnet18"]["predicted_display_name"],
            "resnet18_score": round(ml_result["resnet18"]["top_score"], 4),
            "efficientnet_b0_class": ml_result["efficientnet_b0"]["predicted_display_name"],
            "efficientnet_b0_score": round(ml_result["efficientnet_b0"]["top_score"], 4),
            "models_agree": unc["models_agree"],
            "calibration_status": "uncalibrated",
            "uncertainty_flags": unc["flags"],
        }
        instruction = (
            "You are a medical research documentation assistant. Summarize ONLY the provided JSON ML results "
            "for a doctor to review. Do NOT invent clinical findings, tumour size (cm/mm), tumour stage, "
            "treatment plans, or patient history. Explicitly state that scores are uncalibrated and require "
            "doctor review. Output 3-5 concise, neutral sentences. Do not output <think> tags."
        )
        prompt = f"Summarize these MRI ML research outputs for Case {case['case_code']}:\n{json.dumps(safe_payload, indent=2)}"

        for attempt in range(2):
            try:
                narrative_summary = asyncio.run(
                    _run_adk_llm_step(
                        agent_name="report_generation_agent",
                        instruction=instruction,
                        prompt=prompt,
                        litellm_model=litellm_target,
                        timeout_seconds=settings.adk_agent_timeout_seconds,
                        ollama_base_url=None if use_groq else settings.ollama_base_url,
                    )
                )
                if narrative_summary:
                    break
            except Exception as exc:
                llm_error = str(exc)

    if not narrative_summary:
        # Preserve ML & Grad-CAM results; mark report generation as incomplete (never fake LLM output)
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="Report Generation Agent",
            step_order=5,
            status="failed",
            summary="LLM narrative generation skipped/failed; ML and Grad-CAM results preserved.",
            error_message=llm_error or "Empty LLM response.",
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
        db.add_agent_log(
            agent_run_id=run_id,
            case_id=case_id,
            agent_name="Verification Agent",
            step_order=6,
            status="skipped",
            summary="Skipped verification because LLM draft generation was incomplete.",
        )
        fallback_draft = AIDraftReportSchema(
            case_code=case["case_code"],
            mri_image_reference=images[0]["original_filename"],
            resnet18_classification=ml_result["resnet18"]["predicted_class"],
            resnet18_top_score=ml_result["resnet18"]["top_score"],
            efficientnet_b0_classification=ml_result["efficientnet_b0"]["predicted_class"],
            efficientnet_b0_top_score=ml_result["efficientnet_b0"]["top_score"],
            ensemble_classification=ml_result["ensemble_class"],
            ensemble_scores=ml_result["ensemble_scores"],
            models_agree=unc["models_agree"],
            explainability_summary=gradcam_result["disclaimer"],
            heatmap_references=gradcam_result["heatmap_paths"],
            uncertainty_summary=uncertainty_summary,
            uncertainty_flags=unc["flags"],
            model_limitations=ml_result["limitations"],
            narrative_summary=(
                f"[AI NARRATIVE INCOMPLETE: {active_model_label} did not produce a summary. "
                "Verified ML predictions and Dual Grad-CAM heatmaps are preserved above for doctor review.]"
            ),
        )
        draft_text = format_draft_report_text(fallback_draft)
        db.upsert_ai_draft_report(
            case_id=case_id,
            ai_draft_json=fallback_draft.model_dump(),
            ai_draft_text=draft_text,
            status="ai_incomplete",
        )
        summary_msg = f"ML & Grad-CAM completed; AI narrative incomplete ({llm_error}). Waiting for doctor review."
        db.update_agent_run(
            run_id=run_id,
            status="incomplete",
            coordinator_summary=summary_msg,
            verification_status="skipped",
            error_message=llm_error,
        )
        db.update_case_stage(case_id, "awaiting_review", "Waiting for Doctor Review (AI Draft Incomplete)", 100)
        return AgentPipelineResult(
            run_id=run_id,
            status="incomplete",
            coordinator_summary=summary_msg,
            verification=VerificationResult(status="skipped", issues=[llm_error or f"{active_model_label} unavailable"]),
            draft_report=fallback_draft,
            draft_text=draft_text,
            error_message=llm_error,
        )

    db.add_agent_log(
        agent_run_id=run_id,
        case_id=case_id,
        agent_name="Report Generation Agent",
        step_order=5,
        status="completed",
        summary=f"Generated structured AI draft report using Google ADK + {active_model_label}.",
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )

    # Step 6: Verification Agent (deterministic Python validation)
    db.update_case_stage(case_id, "agent_analysis", "Verifying AI Draft Report", 95)
    t0 = time.perf_counter()
    draft_obj = AIDraftReportSchema(
        case_code=case["case_code"],
        mri_image_reference=images[0]["original_filename"],
        resnet18_classification=ml_result["resnet18"]["predicted_class"],
        resnet18_top_score=ml_result["resnet18"]["top_score"],
        efficientnet_b0_classification=ml_result["efficientnet_b0"]["predicted_class"],
        efficientnet_b0_top_score=ml_result["efficientnet_b0"]["top_score"],
        ensemble_classification=ml_result["ensemble_class"],
        ensemble_scores=ml_result["ensemble_scores"],
        models_agree=unc["models_agree"],
        explainability_summary=gradcam_result["disclaimer"],
        heatmap_references=gradcam_result["heatmap_paths"],
        uncertainty_summary=uncertainty_summary,
        uncertainty_flags=unc["flags"],
        model_limitations=ml_result["limitations"],
        narrative_summary=narrative_summary,
    )
    verification = deterministic_verify_report(draft_obj, ml_result, gradcam_result)
    db.add_agent_log(
        agent_run_id=run_id,
        case_id=case_id,
        agent_name="Verification Agent",
        step_order=6,
        status="completed",
        summary=f"Deterministic verification status: {verification.status} ({len(verification.issues)} issues).",
        output_json=verification.model_dump(),
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )

    draft_text = format_draft_report_text(draft_obj)
    db.upsert_ai_draft_report(
        case_id=case_id,
        ai_draft_json=draft_obj.model_dump(),
        ai_draft_text=draft_text,
        status="draft",
    )

    coord_summary = (
        f"6-agent pipeline completed for {case['case_code']}. "
        f"Ensemble: {ml_result['ensemble_class']}. Verification: {verification.status}."
    )
    db.update_agent_run(
        run_id=run_id,
        status="completed",
        coordinator_summary=coord_summary,
        verification_status=verification.status,
        verification_issues=verification.issues,
    )
    db.update_case_stage(case_id, "awaiting_review", "Waiting for Doctor Review", 100)

    return AgentPipelineResult(
        run_id=run_id,
        status="completed",
        coordinator_summary=coord_summary,
        verification=verification,
        draft_report=draft_obj,
        draft_text=draft_text,
    )
