from datetime import datetime, timezone
from typing import Annotated
from pydantic import AfterValidator, BaseModel, EmailStr, Field, ConfigDict
from .models import Role, Status

def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes that are really UTC. Without a timezone marker the
    # browser reads them as local time and shows every timestamp shifted.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

UtcDateTime = Annotated[datetime, AfterValidator(_as_utc)]

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    role: Role
    is_banned: bool = False

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class TicketCreate(BaseModel):
    title: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=10)
    device: str = Field(min_length=2, max_length=150)

class StatusUpdate(BaseModel):
    status: Status

class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)

class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    body: str
    is_admin: bool
    author_id: int
    created_at: UtcDateTime

class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    created_at: UtcDateTime

class TicketOut(BaseModel):
    id: int
    title: str
    description: str
    device: str
    status: Status
    customer_id: int
    assigned_admin_id: int | None
    customer_name: str | None = None
    assigned_admin_name: str | None = None
    created_at: UtcDateTime
    updated_at: UtcDateTime
    messages: list[MessageOut] = []
    attachments: list[AttachmentOut] = []
