from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select
from ..database import get_db
from ..models import User, Ticket, Message, Role
from ..auth import get_current_user
from ..documents import ticket_docx

router = APIRouter(prefix="/api/tickets", tags=["Documents"])

@router.get("/{ticket_id}/document")
def export_ticket(ticket_id: int, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id).options(
        selectinload(Ticket.messages).selectinload(Message.author),
        selectinload(Ticket.customer), selectinload(Ticket.assigned_admin)))
    # Staff (admin and superadmin) can export any request; customers only their own.
    if not ticket or (user.role == Role.customer and ticket.customer_id != user.id):
        raise HTTPException(404, "Ticket not found")
    return StreamingResponse(ticket_docx(ticket),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="request-{ticket.id}.docx"'})
