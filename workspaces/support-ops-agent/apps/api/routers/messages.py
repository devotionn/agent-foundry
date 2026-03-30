"""Messages router -- ticket message thread."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_actor_label, get_current_user, get_db
from models.message import TicketMessage
from schemas.message import MessageCreate, MessageResponse
from services.ticket_service import TicketService

router = APIRouter()


@router.get("/tickets/{ticket_id}/messages", response_model=list[MessageResponse])
async def list_messages(
    ticket_id: str,
    _user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all messages for a ticket, ordered by sent_at asc."""
    await TicketService(db).get(ticket_id)  # 404 if not found
    stmt = select(TicketMessage).where(TicketMessage.ticket_id == ticket_id).order_by(TicketMessage.sent_at)
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/tickets/{ticket_id}/messages", response_model=MessageResponse, status_code=201)
async def add_message(
    ticket_id: str,
    payload: MessageCreate,
    current_user=Depends(get_current_user),
    actor: str = Depends(get_actor_label),
    db: AsyncSession = Depends(get_db),
):
    """Add a message to a ticket thread.

    sender and source are always derived server-side:
    - sender  : actor label (role:key_prefix) from the authenticated session
    - source  : 'approved_draft' when direction='outbound' and a draft_id is
                provided; otherwise 'internal_note' (inbound operator note) or
                'api' (generic API call).
    """
    await TicketService(db).get(ticket_id)  # 404 if not found

    # Derive source without trusting the client
    if payload.direction == "outbound" and payload.draft_id:
        source = "approved_draft"
    elif payload.direction == "inbound":
        source = "operator_note"
    else:
        source = "api"

    msg = TicketMessage(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        direction=payload.direction,
        body=payload.body,
        sender=actor,          # always from auth, never from client
        source=source,         # always derived, never from client
        draft_id=payload.draft_id,
        sent_at=datetime.now(timezone.utc),
    )
    db.add(msg)
    await db.flush()
    return msg
