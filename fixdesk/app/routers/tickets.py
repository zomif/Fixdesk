import os, uuid
from pathlib import Path
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select
from ..database import get_db
from ..models import User, Ticket, Message, Attachment, Role, Status, now
from ..schemas import TicketCreate, TicketOut, StatusUpdate, MessageCreate, MessageOut
from ..auth import get_current_user, require_admin, require_superadmin
from ..telegram import notify_staff

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
ALLOWED = {".png", ".jpg", ".jpeg", ".pdf", ".txt", ".docx"}

def fetch_ticket(db, ticket_id):
    stmt = select(Ticket).where(Ticket.id == ticket_id).options(
        selectinload(Ticket.messages), selectinload(Ticket.attachments),
        selectinload(Ticket.customer), selectinload(Ticket.assigned_admin))
    return db.scalar(stmt)

def visible(ticket, user):
    if user.role in (Role.admin, Role.superadmin) or ticket.customer_id == user.id:
        return True
    raise HTTPException(404, "Ticket not found")

@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(data: TicketCreate, background: BackgroundTasks, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    ticket = Ticket(**data.model_dump(), customer_id=user.id)
    db.add(ticket); db.commit(); db.refresh(ticket)
    background.add_task(notify_staff, f"New request #{ticket.id} from {user.name}\n"
                                      f"{ticket.title} ({ticket.device})")
    return fetch_ticket(db, ticket.id)

@router.get("", response_model=list[TicketOut])
def list_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Ticket).options(selectinload(Ticket.messages), selectinload(Ticket.attachments),
        selectinload(Ticket.customer), selectinload(Ticket.assigned_admin))
    if user.role == Role.customer:
        stmt = stmt.where(Ticket.customer_id == user.id)
    return list(db.scalars(stmt.order_by(Ticket.updated_at.desc())).all())

@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    ticket = fetch_ticket(db, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    visible(ticket, user)
    return ticket

@router.post("/{ticket_id}/claim", response_model=TicketOut)
def claim_ticket(ticket_id: int, db: Session = Depends(get_db),
                 admin: User = Depends(require_admin)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    if ticket.status in (Status.resolved, Status.closed):
        raise HTTPException(409, "Resolved or closed tickets cannot be claimed")
    if ticket.assigned_admin_id and ticket.assigned_admin_id != admin.id:
        raise HTTPException(409, "Ticket is already assigned")
    ticket.assigned_admin_id = admin.id
    ticket.status = Status.in_progress
    db.commit()
    return fetch_ticket(db, ticket_id)

@router.patch("/{ticket_id}/status", response_model=TicketOut)
def update_status(ticket_id: int, data: StatusUpdate, db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    ticket.status = data.status
    if data.status == Status.closed:
        ticket.assigned_admin_id = ticket.assigned_admin_id or admin.id
    db.commit()
    return fetch_ticket(db, ticket_id)

@router.post("/{ticket_id}/messages", response_model=MessageOut, status_code=201)
def add_message(ticket_id: int, data: MessageCreate, background: BackgroundTasks,
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    visible(ticket, user)
    if ticket.status == Status.closed:
        raise HTTPException(409, "This ticket is closed")
    msg = Message(body=data.body, ticket_id=ticket.id, author_id=user.id,
                  is_admin=(user.role != Role.customer))
    if user.role == Role.customer and ticket.status == Status.waiting_customer:
        ticket.status = Status.in_progress
    if user.role in (Role.admin, Role.superadmin) and ticket.status not in (Status.resolved, Status.closed):
        ticket.status = Status.waiting_customer
        ticket.assigned_admin_id = ticket.assigned_admin_id or user.id
    ticket.updated_at = now()
    db.add(msg); db.commit(); db.refresh(msg)
    if user.role == Role.customer:  # staff are told about customer replies only
        background.add_task(notify_staff, f"Reply from {user.name} on #{ticket.id} ({ticket.title}):\n{data.body[:500]}")
    return msg

@router.post("/{ticket_id}/attachments", status_code=201)
async def upload_attachment(ticket_id: int, file: UploadFile = File(...),
                            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    visible(ticket, user)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, "File type not allowed")
    content = await file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_BYTES // (1024*1024)} MB")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{suffix}"
    (UPLOAD_DIR / stored).write_bytes(content)
    attachment = Attachment(filename=Path(file.filename).name, stored_name=stored,
                            ticket_id=ticket.id, uploaded_by_id=user.id)
    db.add(attachment); db.commit(); db.refresh(attachment)
    return {"id": attachment.id, "filename": attachment.filename}

@router.get("/{ticket_id}/attachments/{attachment_id}")
def download_attachment(ticket_id: int, attachment_id: int, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket: raise HTTPException(404, "Ticket not found")
    visible(ticket, user)
    attachment = db.get(Attachment, attachment_id)
    if not attachment or attachment.ticket_id != ticket_id:
        raise HTTPException(404, "Attachment not found")
    path = UPLOAD_DIR / attachment.stored_name
    if not path.is_file(): raise HTTPException(404, "File missing from storage")
    return FileResponse(path, filename=attachment.filename)


@router.delete("/{ticket_id}", status_code=204)
def delete_ticket(ticket_id: int, db: Session = Depends(get_db),
                  superadmin: User = Depends(require_superadmin)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    db.delete(ticket)
    db.commit()
    return None
