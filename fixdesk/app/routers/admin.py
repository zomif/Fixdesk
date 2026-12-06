from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import User, Ticket, Role, Status
from ..schemas import UserOut
from ..auth import require_admin, require_superadmin

router = APIRouter(prefix="/api/admin", tags=["Administration"])

@router.get("/users", response_model=list[UserOut])
def users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return list(db.scalars(select(User).order_by(User.id)).all())

@router.post("/users/{user_id}/promote", response_model=UserOut)
def promote_user(user_id: int, db: Session = Depends(get_db),
                 superadmin: User = Depends(require_superadmin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "User not found")
    if user.is_banned: raise HTTPException(409, "Unban this account before changing its role")
    user.role = Role.admin
    db.commit(); db.refresh(user)
    return user

@router.post("/users/{user_id}/demote", response_model=UserOut)
def demote_user(user_id: int, db: Session = Depends(get_db),
                superadmin: User = Depends(require_superadmin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "User not found")
    if user.id == superadmin.id: raise HTTPException(400, "You cannot remove your own access")
    if user.role == Role.superadmin: raise HTTPException(403, "Superadmin accounts cannot be changed here")
    if user.role != Role.admin: raise HTTPException(409, "This account is not an admin")
    user.role = Role.customer
    # Hand their active requests back to the team: unassigned and open again.
    active = db.scalars(select(Ticket).where(
        Ticket.assigned_admin_id == user.id,
        Ticket.status.notin_([Status.resolved, Status.closed]))).all()
    for ticket in active:
        ticket.assigned_admin_id = None
        ticket.status = Status.open
    db.commit(); db.refresh(user)
    return user

@router.patch("/users/{user_id}/ban", response_model=UserOut)
def ban_user(user_id: int, db: Session = Depends(get_db),
             superadmin: User = Depends(require_superadmin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "User not found")
    if user.id == superadmin.id: raise HTTPException(400, "You cannot suspend your own account")
    if user.role == Role.superadmin: raise HTTPException(403, "Superadmin accounts cannot be suspended here")
    user.is_banned = True
    db.commit(); db.refresh(user)
    return user

@router.patch("/users/{user_id}/unban", response_model=UserOut)
def unban_user(user_id: int, db: Session = Depends(get_db),
               superadmin: User = Depends(require_superadmin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "User not found")
    user.is_banned = False
    db.commit(); db.refresh(user)
    return user
