"""
Tickets router -- thin HTTP layer, delegates to TicketService.
"""
from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from deps import PaginationParams, get_actor_label, get_current_user, get_db
from schemas.ticket import TicketCreate, TicketListResponse, TicketResponse
from services.ticket_service import TicketService

router = APIRouter()


@router.post("/tickets", response_model=TicketResponse, status_code=201)
async def create_ticket(
    payload: TicketCreate,
    actor: str = Depends(get_actor_label),
    db: AsyncSession = Depends(get_db),
):
    """Create a new support ticket."""
    return await TicketService(db).create(payload.model_dump(), actor=actor)


@router.get("/tickets", response_model=TicketListResponse)
async def list_tickets(
    response: Response,
    status: str | None = None,
    category: str | None = None,
    pagination: PaginationParams = Depends(),
    _user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List tickets. Query: offset, limit, status, category. Header: X-Total-Count."""
    svc = TicketService(db)
    items, total = await svc.list(
        offset=pagination.offset,
        limit=pagination.limit,
        status=status,
        category=category,
    )
    response.headers["X-Total-Count"] = str(total)
    return TicketListResponse(items=items, total=total, offset=pagination.offset, limit=pagination.limit)


@router.get("/tickets/{ticket_id}", response_model=TicketResponse)
async def get_ticket(
    ticket_id: str,
    _user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a single ticket by ID."""
    return await TicketService(db).get(ticket_id)
