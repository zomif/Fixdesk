from datetime import datetime, timezone
from io import BytesIO
from docx import Document
from .models import Ticket

STATUS_NAMES = {"open": "Open", "in_progress": "In progress", "waiting_customer": "Waiting for customer",
                "resolved": "Resolved", "closed": "Closed"}

def _when(value: datetime) -> str:
    if value.tzinfo is None:  # SQLite hands back naive UTC
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")

def ticket_docx(ticket: Ticket):
    doc = Document()
    doc.add_heading(f"Service request #{ticket.id}", 0)
    for label, value in [
        ("Title", ticket.title), ("Device", ticket.device),
        ("Status", STATUS_NAMES.get(ticket.status.value, ticket.status.value)),
        ("Customer", ticket.customer_name or f"#{ticket.customer_id}"),
        ("Assigned to", ticket.assigned_admin_name or "Not assigned"),
        ("Created", _when(ticket.created_at)), ("Last updated", _when(ticket.updated_at)),
        ("Description", ticket.description),
    ]:
        p = doc.add_paragraph()
        p.add_run(label + ": ").bold = True
        p.add_run(value)
    doc.add_heading("Conversation", level=1)
    if not ticket.messages:
        doc.add_paragraph("No replies yet.")
    for msg in sorted(ticket.messages, key=lambda m: m.created_at):
        who = msg.author.name if msg.author else ("Support team" if msg.is_admin else "Customer")
        role = "Support team" if msg.is_admin else "Customer"
        head = doc.add_paragraph()
        head.add_run(f"{who} ({role}) - {_when(msg.created_at)}").bold = True
        doc.add_paragraph(msg.body)
    output = BytesIO()
    doc.save(output); output.seek(0)
    return output
