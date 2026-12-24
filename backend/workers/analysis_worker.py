"""Background analysis worker (Redis/RQ + ThreadPool fallback for local dev)."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from backend.agents.pipeline import run_multi_agent_pipeline
from backend.config import get_settings
from backend.services.db_service import get_db_service

logger = logging.getLogger("marsshotx.worker")

_local_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mri-worker")


def execute_case_analysis_job(case_id: str) -> dict:
    """RQ / ThreadPool job entry point for full MRI analysis."""
    db = get_db_service()
    try:
        db.update_case_stage(case_id, "validating", "Image Validation", 20)
        db.update_case_stage(case_id, "preprocessing", "Image Preprocessing", 32)
        result = run_multi_agent_pipeline(case_id)
        return result.model_dump()
    except Exception as exc:
        logger.exception("Analysis job failed for case %s", case_id)
        db.update_case_stage(case_id, "failed", "Analysis Failed", 0, error_message=str(exc))
        raise


def enqueue_case_analysis(case_id: str) -> str:
    """Enqueue case analysis on Redis/RQ if available, else run in background thread pool."""
    settings = get_settings()
    try:
        import redis
        from rq import Queue

        conn = redis.from_url(settings.redis_url, socket_connect_timeout=1.5)
        conn.ping()
        q = Queue("marsshotx-mri", connection=conn)
        job = q.enqueue(execute_case_analysis_job, case_id, job_timeout=300)
        return f"rq:{job.id}"
    except Exception:
        _local_executor.submit(execute_case_analysis_job, case_id)
        return f"local-thread:{case_id}"


def run_rq_worker() -> None:
    """CLI entry point for dedicated ML inference worker container."""
    settings = get_settings()
    import redis
    from rq import Worker

    from backend.ml.model_loader import get_model_bundle

    # Pre-load both PyTorch models once when the inference worker starts
    bundle = get_model_bundle()
    logger.info("Pre-loaded ML models on device=%s", bundle.device)

    conn = redis.from_url(settings.redis_url)
    worker = Worker(["marsshotx-mri"], connection=conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_rq_worker()
