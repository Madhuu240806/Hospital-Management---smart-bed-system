from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_account
from app.database import get_db
from app.models import FamilyAccess, Staff
from app.security import verify_password

router = APIRouter(prefix="/auth", tags=["login"])


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    kind: str          # "staff" or "family"
    role: str          # reception / doctor / nurse / bed_manager / family
    full_name: str


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """One login for everyone. Checks the staff table first, then family."""
    staff = db.scalar(select(Staff).where(Staff.username == form.username))
    if staff and verify_password(form.password, staff.password_hash):
        return TokenOut(
            access_token=create_access_token(staff.username, "staff", staff.role),
            kind="staff", role=staff.role, full_name=staff.full_name,
        )

    family = db.scalar(select(FamilyAccess).where(FamilyAccess.username == form.username))
    if family and verify_password(form.password, family.password_hash):
        if not family.consent_given:
            raise HTTPException(
                status_code=403,
                detail="The patient's consent has not been recorded yet. Please ask at the reception.",
            )
        return TokenOut(
            access_token=create_access_token(family.username, "family", "family"),
            kind="family", role="family", full_name=family.full_name,
        )

    raise HTTPException(status_code=401, detail="Wrong username or password.")


@router.get("/me")
def who_am_i(account=Depends(get_current_account)):
    """Shows who the current token belongs to."""
    kind, person = account
    return {
        "id": person.id,
        "kind": kind,
        "username": person.username,
        "full_name": person.full_name,
        "role": person.role if kind == "staff" else "family",
    }
