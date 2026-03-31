"""
Agent Worker -- drives LangGraph pipeline and persists results.

Phase 3 implementation:
  - Updates ticket status (PENDING_REVIEW or AUTO_DRAFT)
  - Writes ticket_drafts row with citations JSON
  - Writes agent_steps summary records for the run
  - Updates agent_runs.status (COMPLETED / FAILED) with token counts
  - Writes audit event
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

log = logging.getLogger(__name__)



async def run_agent(
    ticket_id: str,
    run_id: str,
    subject: str,
    body: str,
    customer_email: str,
    source_channel: str = "api",
) -> None:
    """Drive the LangGraph pipeline for one ticket.

    Called via FastAPI BackgroundTask. Creates its own DB session.
    """
    log.info("Agent run started ticket=%s run=%s", ticket_id, run_id)
    started = datetime.now(timezone.utc)

    # Import here to avoid circular deps at module level
    from database import get_session_factory
    from agent.state import build_initial_state
    from agent.workflow import workflow

    factory = get_session_factory()

    async with factory() as db:
        try:
            # --- Mark run as RUNNING ---
            from repositories.agent_run_repo import AgentRunRepository
            run_repo = AgentRunRepository(db)
            run = await run_repo.get_run(run_id)
            if run:
                run.status = "RUNNING"
                await db.flush()

            # --- Build initial state ---
            # Load reject_context if operator previously rejected this ticket,
            # then clear it so subsequent runs start fresh.
            reject_context: dict | None = None
            graded_chunks_init: list = []

            from repositories.ticket_repo import TicketRepository as _TR
            ticket_pre = await _TR(db).get(ticket_id)
            if ticket_pre and ticket_pre.reject_context_json:
                try:
                    reject_context = json.loads(ticket_pre.reject_context_json)
                    ticket_pre.reject_context_json = None  # consume once
                    await db.flush()
                    log.info(
                        "reject_context loaded ticket=%s resume_from=%s hint=%r",
                        ticket_id,
                        reject_context.get("resume_from"),
                        (reject_context.get("operator_hint") or "")[:60],
                    )
                except Exception:
                    pass

            # For draft_response resume: restore graded evidence from previous draft.
            # The pipeline will skip retrieve_knowledge/grade_retrieval and go straight
            # to draft_response, producing an observably different execution trace.
            if reject_context and reject_context.get("resume_from") == "draft_response":
                from models.draft import TicketDraft
                from sqlalchemy import select as _select
                draft_row = (await db.execute(
                    _select(TicketDraft)
                    .where(TicketDraft.ticket_id == ticket_id)
                    .order_by(TicketDraft.created_at.desc())
                    .limit(1)
                )).scalar_one_or_none()
                if draft_row and draft_row.citations:
                    try:
                        from agent.state import GradedChunk
                        citations = json.loads(draft_row.citations)
                        graded_chunks_init = [
                            GradedChunk(
                                chunk_id=c.get("chunk_id", f"restored-{i}"),
                                content=c.get("excerpt", ""),
                                source=c.get("source", ""),
                                similarity=float(c.get("relevance_score", 0.5)),
                                relevance_score=float(c.get("relevance_score", 0.5)),
                                relevance_reason="restored from previous graded citations",
                                citation_label=c.get("citation_label", str(i + 1)),
                                excerpt=c.get("excerpt", ""),
                                rerank_score=float(c.get("rerank_score", 0.0)),
                                rrf_score=float(c.get("rrf_score", 0.0)),
                                vector_rank=int(c.get("vector_rank", -1)),
                                keyword_rank=int(c.get("keyword_rank", -1)),
                            )
                            for i, c in enumerate(citations)
                        ]
                        log.info(
                            "Restored %d graded chunks for draft-only resume ticket=%s",
                            len(graded_chunks_init), ticket_id,
                        )
                    except Exception as _e:
                        log.warning("Failed to restore graded chunks: %s", _e)
                        graded_chunks_init = []

            initial_state = build_initial_state(
                ticket_id=ticket_id,
                run_id=run_id,
                subject=subject,
                body=body,
                customer_email=customer_email,
                source_channel=source_channel,
                reject_context=reject_context,
                graded_chunks_init=graded_chunks_init or None,
            )

            # --- Execute pipeline ---
            final_state = await workflow.ainvoke(initial_state)

            elapsed_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
            log.info(
                "Agent run completed ticket=%s run=%s next_step=%s elapsed_ms=%d",
                ticket_id, run_id,
                final_state.get("next_step"),
                elapsed_ms,
            )

            # --- Persist draft with citations ---
            from models.draft import TicketDraft
            draft_id = str(uuid.uuid4())
            citations_json = json.dumps(final_state.get("draft_citations") or [])
            draft = TicketDraft(
                id=draft_id,
                ticket_id=ticket_id,
                run_id=run_id,
                content=final_state.get("draft_content") or "",
                citations=citations_json,
                char_count=final_state.get("draft_char_count") or 0,
                draft_type=final_state.get("draft_type") or "template",
            )
            db.add(draft)
            await db.flush()

            # --- Write per-node AgentStep records from StepLog ---
            from models.agent_run import AgentStep
            for sl in (final_state.get("step_logs") or []):
                db.add(AgentStep(
                    id=str(uuid.uuid4()),
                    run_id=run_id,
                    ticket_id=ticket_id,
                    node_name=sl.node_name,
                    sequence_order=sl.sequence_order,
                    input_summary=json.dumps(sl.input_summary),
                    output_summary=json.dumps(sl.output_summary),
                    full_prompt=getattr(sl, "full_prompt", None),
                    duration_ms=sl.duration_ms,
                    started_at=sl.started_at,
                    llm_model=sl.llm_model,
                    prompt_tokens=sl.prompt_tokens,
                    completion_tokens=sl.completion_tokens,
                    error=sl.error,
                    prompt_version=sl.prompt_version or None,
                    temperature=sl.temperature,
                    max_tokens=sl.max_tokens,
                    error_type=sl.error_type,
                ))
            await db.flush()

            # --- Update ticket status + classification results ---
            from repositories.ticket_repo import TicketRepository
            ticket_repo = TicketRepository(db)
            ticket = await ticket_repo.get(ticket_id)
            if ticket:
                next_step = final_state.get("next_step", "HITL")
                new_status = "PENDING_REVIEW" if next_step == "HITL" else "AUTO_DRAFT"

                ticket.category = final_state.get("category")
                ticket.sub_category = final_state.get("sub_category")
                ticket.confidence = final_state.get("classification_confidence")
                ticket.priority = final_state.get("priority")
                ticket.status = new_status
                ticket.version += 1
                await db.flush()

            # --- Update run status ---
            if run:
                run.status = "COMPLETED"
                run.completed_at = datetime.now(timezone.utc)
                run.total_prompt_tokens = final_state.get("total_prompt_tokens") or 0
                run.total_completion_tokens = final_state.get("total_completion_tokens") or 0
                await db.flush()

            # --- Write audit event ---
            from audit.logger import append_event
            await append_event(
                db=db,
                action="AGENT_RUN_COMPLETED",
                actor="system:agent",
                ticket_id=ticket_id,
                detail={
                    "run_id": run_id,
                    "next_step": final_state.get("next_step"),
                    "category": final_state.get("category"),
                    "priority": final_state.get("priority"),
                    "risk_level": final_state.get("risk_level"),
                    "risk_flags": final_state.get("risk_flags") or [],
                    "policy_flags": final_state.get("policy_flags") or [],
                    "hitl_reason": final_state.get("hitl_reason"),
                    "draft_id": draft_id,
                },
            )

            # --- Persist EvalResult (Phase 4) ---
            eval_signal = final_state.get("eval_signal")
            if eval_signal:
                from repositories.eval_repo import EvalRepository
                eval_repo = EvalRepository(db)
                await eval_repo.create({"run_id": run_id, "ticket_id": ticket_id, **eval_signal})
                await db.flush()

            await db.commit()
            log.info("Agent run persisted ticket=%s run=%s status=%s draft=%s",
                     ticket_id, run_id, new_status if ticket else "?", draft_id)

        except Exception as exc:
            log.error("Agent run failed ticket=%s run=%s error=%s",
                      ticket_id, run_id, str(exc), exc_info=True)
            try:
                # Best-effort: mark run as FAILED
                from repositories.agent_run_repo import AgentRunRepository as R
                run2 = await R(db).get_run(run_id)
                if run2:
                    run2.status = "FAILED"
                    run2.error_message = str(exc)[:500]
                    run2.completed_at = datetime.now(timezone.utc)
                # Ticket back to OPEN
                from repositories.ticket_repo import TicketRepository as TR
                t = await TR(db).get(ticket_id)
                if t:
                    t.status = "OPEN"
                    t.version += 1
                await db.commit()
            except Exception as inner:
                log.error("Failed to persist error state: %s", inner)
            raise
