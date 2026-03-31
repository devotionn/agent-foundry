"""
ReviewService — HITL operator decisions (approve / reject / escalate).
Phase 3: emits outbound TicketMessage on approval, validates escalation details.
Phase 4: optimistic locking, auto-fill draft content on approve, eval write-back.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from audit.logger import append_event
from models.draft import TicketDraft
from models.message import TicketMessage
from models.review import TicketReview
from models.ticket import Ticket
from repositories.ticket_repo import TicketRepository


class ReviewService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._ticket_repo = TicketRepository(db)

    async def submit(
        self,
        ticket_id: str,
        payload: dict,
        actor: str,
    ) -> TicketReview:
        """Submit an operator review decision.

        payload keys:
            action (required): 'approve' | 'reject' | 'escalate'
            draft_id (required): the draft being reviewed
            version (required): ticket optimistic lock version
            final_reply: operator-edited reply text (optional for approve; auto-filled from draft)
            reject_reason: required for reject
            escalate_to: optional target team for escalate
            escalate_reason: required for escalate
        """
        action = payload.get("action")
        if action not in ("approve", "reject", "escalate"):
            raise HTTPException(
                status_code=422,
                detail={"error": "VALIDATION_ERROR", "message": "action must be approve|reject|escalate"},
            )

        # Validate escalation fields
        if action == "escalate" and not payload.get("escalate_reason"):
            raise HTTPException(
                status_code=422,
                detail={"error": "VALIDATION_ERROR", "message": "escalate_reason is required for escalate"},
            )

        draft_id = payload.get("draft_id")
        draft = await self._db.get(TicketDraft, draft_id) if draft_id else None
        if draft_id and (draft is None or draft.ticket_id != ticket_id):
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Draft {draft_id} not found for ticket {ticket_id}"},
            )

        # Validate ticket exists and is in a reviewable state
        ticket = await self._ticket_repo.get(ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "Ticket not found"})
        if ticket.status not in ("PENDING_REVIEW", "AUTO_DRAFT"):
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "INVALID_TRANSITION",
                    "message": f"Ticket {ticket_id} is not pending review (status={ticket.status})",
                },
            )

        # ── Optimistic locking ────────────────────────────────────────────────
        # The client must supply the version it read; reject if the ticket was
        # modified in the meantime (e.g. another operator acted first).
        supplied_version = payload.get("version")
        if supplied_version is None:
            raise HTTPException(
                status_code=422,
                detail={"error": "VALIDATION_ERROR", "message": "version is required"},
            )
        if supplied_version != ticket.version:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "CONCURRENT_MODIFICATION",
                    "message": (
                        f"Ticket was modified since you loaded it. "
                        f"Your version: {supplied_version}, current: {ticket.version}. "
                        "Please refresh and try again."
                    ),
                    "current_version": ticket.version,
                },
            )

        # ── Auto-fill reply from draft on approve ─────────────────────────────
        # If the operator clicks "approve as-is" without editing, we fall back to
        # the draft content so the outbound message is always populated.
        explicit_reply: str | None = payload.get("final_reply") or None
        if action == "approve" and not explicit_reply and draft is not None:
            explicit_reply = draft.content
        operator_edited = bool(payload.get("final_reply"))  # True only if operator changed text

        now = datetime.now(timezone.utc)

        # Build review record
        review = TicketReview(
            id=str(uuid.uuid4()),
            ticket_id=ticket_id,
            draft_id=draft_id or "",
            reviewer_actor=actor,
            action=action,
            final_reply=explicit_reply,
            reject_reason=payload.get("reject_reason"),
            resume_from=payload.get("resume_from"),
            operator_hint=payload.get("operator_hint"),
            escalate_to=payload.get("escalate_to"),
            escalate_reason=payload.get("escalate_reason"),
            reviewed_at=now,
        )
        self._db.add(review)

        # Apply status transition
        if action == "approve":
            ticket.status = "APPROVED"
        elif action == "escalate":
            ticket.status = "ESCALATED"
            ticket.escalation_reason = payload.get("escalate_reason")
            ticket.escalated_to = payload.get("escalate_to")
        elif action == "reject":
            # Reject → back to PENDING_REVIEW so operator can re-trigger agent
            ticket.status = "PENDING_REVIEW"
            # Persist reject_context so the next pipeline run can do a partial resume.
            # Use operator-supplied resume_from directly; default to 'draft_response'.
            import json as _json
            reject_reason: str = payload.get("reject_reason") or ""
            resume_from: str = payload.get("resume_from") or "draft_response"
            operator_hint: str = payload.get("operator_hint") or ""
            ticket.reject_context_json = _json.dumps({
                "reject_reason":  reject_reason,
                "resume_from":    resume_from,
                "operator_hint":  operator_hint,
            })
        ticket.version = supplied_version + 1

        await self._db.flush()

        # ── On approve: always emit outbound message ──────────────────────────
        # explicit_reply is guaranteed non-empty at this point if action == approve
        if action == "approve" and explicit_reply:
            outbound_msg = TicketMessage(
                id=str(uuid.uuid4()),
                ticket_id=ticket_id,
                direction="outbound",
                body=explicit_reply,
                sender=actor,
                source="review",
                draft_id=draft_id or "",
                sent_at=now,
            )
            self._db.add(outbound_msg)
            await self._db.flush()

        # ── Write operator feedback back to eval_results ──────────────────────
        # Locate the EvalResult row via the ticket's most recent agent run so the
        # operator_action_distribution in the eval dashboard stays populated.
        run_id = ticket.current_run_id
        if run_id:
            try:
                from repositories.eval_repo import EvalRepository
                await EvalRepository(self._db).update_operator_feedback(
                    run_id=run_id,
                    operator_action=action,
                    operator_edited=operator_edited,
                )
            except Exception:
                # Non-critical — never let eval write-back break the main flow
                import logging
                logging.getLogger(__name__).warning(
                    "Failed to write eval feedback for run %s", run_id, exc_info=True
                )

        audit_detail: dict = {
            "action": action,
            "draft_id": draft_id,
            "operator_edited": operator_edited,
        }
        if action == "reject":
            audit_detail["reject_reason"]  = payload.get("reject_reason")
            audit_detail["resume_from"]    = payload.get("resume_from") or "draft_response"
            audit_detail["operator_hint"]  = payload.get("operator_hint") or ""
        if action == "escalate":
            audit_detail["escalate_to"] = payload.get("escalate_to")
            audit_detail["escalate_reason"] = payload.get("escalate_reason")

        await append_event(
            db=self._db,
            action="TICKET_REVIEWED",
            actor=actor,
            ticket_id=ticket_id,
            detail=audit_detail,
        )
        return review
