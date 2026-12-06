import os, logging
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from pwdlib import PasswordHash
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, Role

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
if SECRET_KEY in {"dev-only-change-me", "replace-this-with-a-long-random-secret"}:
    logging.getLogger("uvicorn.error").warning(
        "SECRET_KEY is a public placeholder - set a long random value in .env before real use.")
ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)

def create_token(user: User) -> str:
    payload = {"sub": str(user.id), "role": user.role.value,
               "exp": datetime.now(timezone.utc) + timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    error = HTTPException(status_code=401, detail="Invalid or expired token",
                          headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise error
    user = db.get(User, user_id)
    if not user:
        raise error
    if user.is_banned:
        raise HTTPException(status_code=403, detail="This account has been suspended")
    return user

def require_admin(user: User = Depends(get_current_user)):
    if user.role not in (Role.admin, Role.superadmin):
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


def require_superadmin(user: User = Depends(get_current_user)):
    if user.role != Role.superadmin:
        raise HTTPException(status_code=403, detail="Superadmin access required")
    return user
