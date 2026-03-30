"""
Durable job worker — polls the `jobs` table and executes AGENT_RUN and INGEST jobs.

Usage
-----
    python worker.py

    # With explicit settings:
    DATABASE_URL=postgresql+asyncpg://... LOG_LEVEL=INFO python worker.py

Environment variables (shared with API)
----------------------------------------
    DATABASE_URL          — SQLAlchemy async URL (Postgres or SQLite)
    DASHSCOPE_API_KEY     — Required for LLM + embedding calls
    CHROMA_PERSIST_DIR    — ChromaDB storage path
    WORKER_POLL_INTERVAL  — Seconds between idle polls (default 5)
    WORKER_LEASE_SECONDS  — Job lease duration in seconds (default 120)
    WORKER_HEARTBEAT_INTERVAL — Seconds between heartbeats (default 30)
    LOG_LEVEL             — Python logging level (default INFO)

Fault tolerance
---------------
  - API crashes: all enqueued jobs survive in the `jobs` table (QUEUED).
  - Worker crashes mid-job: lease expires → another worker re-claims the job.
  - Permanent failures: job is retried up to max_retries, then marked DEAD
    (retained in the DB for operator inspection).
  - Heartbeats extend the lease every WORKER_HEARTBEAT_INTERVAL seconds so
    that long-running jobs (large KB ingests) are not prematurely re-claimed.

Scaling
-------
  Multiple worker instances can run in parallel. SELECT ... FOR UPDATE SKIP
  LOCKED (Postgres) prevents double-claiming. SQLite serialises at the engine
  level and is safe with a single worker (dev only).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import signal
import sys
from pathlib import Path

# ── path setup ────────────────────────────────────────────
# When running as `python worker.py` from apps/worker/, we need the API package
# and the shared packages/ directory on sys.path.
HERE = Path(__file__).resolve().parent          # apps/worker
API_DIR = HERE.parent / "api"                   # apps/api
PACKAGES_DIR = HERE.parent.parent / "packages"  # packages/ (agent, retrieval…)

for _p in (str(API_DIR), str(PACKAGES_DIR)):
    if _p not in sys.path and Path(_p).is_dir():
        sys.path.insert(0, _p)

# ── config ────────────────────────────────────────────────
POLL_INTERVAL = int(os.getenv("WORKER_POLL_INTERVAL", "5"))
LEASE_SECONDS = int(os.getenv("WORKER_LEASE_SECONDS", "120"))
HEARTBEAT_INTERVAL = int(os.getenv("WORKER_HEARTBEAT_INTERVAL", "30"))
JOB_TYPES = ["AGENT_RUN", "INGEST"]

log = logging.getLogger("worker")


# ── heartbeat helper ──────────────────────────────────────

async def _heartbeat_loop(
    job_id: str,
    factory,
    stop_event: asyncio.Event,
) -> None:
    """Extend the job lease every HEARTBEAT_INTERVAL seconds until stopped."""
    from repositories.job_repo import JobRepository

    while True:
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=HEARTBEAT_INTERVAL)
            break  # stop_event was set → exit
        except asyncio.TimeoutError:
            pass  # normal: time to send a heartbeat

        try:
            async with factory() as db:
                await JobRepository(db).heartbeat(job_id, LEASE_SECONDS)
                await db.commit()
            log.debug("Heartbeat sent for job %s", job_id[:8])
        except Exception as exc:
            log.warning("Heartbeat failed for job %s: %s", job_id[:8], exc)


# ── job dispatcher ────────────────────────────────────────

async def _dispatch(job_type: str, payload: dict) -> None:
    """Call the right handler for the job type. Raises on failure."""
    if job_type == "AGENT_RUN":
        from agent_worker import run_agent

        await run_agent(**payload)

    elif job_type == "INGEST":
        from services.knowledge_service import _background_ingest

        await _background_ingest(**payload)

    else:
        raise ValueError(f"Unknown job type: {job_type!r}")


async def _process_job(job, factory) -> None:
    """Execute one job with heartbeating; mark SUCCEEDED or re-queue/DEAD."""
    from repositories.job_repo import JobRepository

    payload = json.loads(job.payload)
    stop_event = asyncio.Event()
    hb_task = asyncio.create_task(
        _heartbeat_loop(job.id, factory, stop_event)
    )

    try:
        log.info(
            "Processing job id=%s type=%s attempt=%d/%d",
            job.id[:8], job.job_type, job.retry_count + 1, job.max_retries,
        )
        await _dispatch(job.job_type, payload)

    except Exception as exc:
        stop_event.set()
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass

        error_msg = f"{type(exc).__name__}: {exc}"
        log.error(
            "Job %s (%s) failed attempt %d/%d: %s",
            job.id[:8], job.job_type,
            job.retry_count + 1, job.max_retries,
            error_msg, exc_info=True,
        )
        async with factory() as db:
            updated = await JobRepository(db).mark_failed(job.id, error_msg)
            await db.commit()
        if updated and updated.status == "DEAD":
            log.error(
                "Job %s exhausted retries — moved to DEAD (last error: %s)",
                job.id[:8], error_msg,
            )
        return

    # Success
    stop_event.set()
    hb_task.cancel()
    try:
        await hb_task
    except asyncio.CancelledError:
        pass

    async with factory() as db:
        await JobRepository(db).mark_succeeded(job.id)
        await db.commit()
    log.info("Job %s (%s) succeeded", job.id[:8], job.job_type)


# ── main loop ─────────────────────────────────────────────

async def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    )

    log.info(
        "Worker starting (poll=%ds lease=%ds heartbeat=%ds)",
        POLL_INTERVAL, LEASE_SECONDS, HEARTBEAT_INTERVAL,
    )

    # Graceful shutdown on SIGINT / SIGTERM (Unix only — Windows uses Ctrl-C)
    shutdown = asyncio.Event()
    if platform.system() != "Windows":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, shutdown.set)

    from database import get_session_factory
    from repositories.job_repo import JobRepository

    factory = get_session_factory()

    while not shutdown.is_set():
        try:
            # Claim one job per iteration (keeps the claim transaction short)
            async with factory() as db:
                repo = JobRepository(db)
                job = await repo.claim_next(JOB_TYPES, lease_seconds=LEASE_SECONDS)
                if job is not None:
                    await db.commit()   # commit the lease immediately

            if job is None:
                try:
                    await asyncio.wait_for(shutdown.wait(), timeout=POLL_INTERVAL)
                except asyncio.TimeoutError:
                    pass
                continue

            # Process outside the claim session (agent_worker opens its own)
            await _process_job(job, factory)

        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.error("Worker loop error: %s", exc, exc_info=True)
            await asyncio.sleep(POLL_INTERVAL)

    log.info("Worker stopped.")


if __name__ == "__main__":
    asyncio.run(main())
