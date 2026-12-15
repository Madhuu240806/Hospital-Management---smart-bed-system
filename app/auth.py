"""Login tokens and role checks.

How it works:
1. User sends username + password to POST /auth/login.
2. If correct, the server returns a signed token (JWT) that says who they are.
3. The user sends that token with every later request.
4. The functions below read the token and decide: who is this, and are they
   allowed to do this?
"""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import SECRET_KEY, TOKEN_EXPIRE_MINUTES
from app.database import get_db
from app.models import FamilyAccess, Staff

ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def create_access_token(username: str, kind: str, role: str) -> str:
    """kind is 'staff' or 'family'."""
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "kind": kind, "role": role, "exp": expires}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def _login_error() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or expired login. Please sign in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_account(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """Returns (kind, account). The account is re-read from the database on
    every request, so a removed user or withdrawn consent stops working at once."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise _login_error()

    kind = payload.get("kind")
    username = payload.get("sub")
    if kind == "staff":
        account = db.scalar(select(Staff).where(Staff.username == username))
    elif kind == "family":
        account = db.scalar(select(FamilyAccess).where(FamilyAccess.username == username))
        if account is not None and not account.consent_given:
            account = None
    else:
        account = None

    if account is None:
        raise _login_error()
    return kind, account


def get_current_staff(account=Depends(get_current_account)) -> Staff:
    kind, person = account
    if kind != "staff":
        raise HTTPException(status_code=403, detail="This page is for hospital staff only.")
    return person


def get_current_family(account=Depends(get_current_account)) -> FamilyAccess:
    kind, person = account
    if kind != "family":
        raise HTTPException(status_code=403, detail="This page is for patient families only.")
    return person


def require_roles(*roles: str):
    """Use as: Depends(require_roles(Role.DOCTOR, Role.NURSE))"""

    def checker(staff: Staff = Depends(get_current_staff)) -> Staff:
        if staff.role not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Your role ({staff.role}) is not allowed to do this.",
            )
        return staff

    return checker
