from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.database import get_db
from app.models import Role, Staff
from app.schemas import AssistantAnswer
from app.services.assistant import answer_question
from app.services.llm import LlmError, is_configured
from app.services.rag import document_summary

router = APIRouter(prefix="/assistant", tags=["clinical assistant (RAG)"])

# Decision support is for clinical staff only.
CAN_ASK = (Role.NURSE, Role.DOCTOR)


class AskIn(BaseModel):
    question: str = Field(min_length=5, max_length=600)
    triage_id: int | None = Field(default=None, description="Optional: attach a patient's age, sex, complaint and vitals (never the name).")


@router.get("/status")
def assistant_status(staff: Staff = Depends(require_roles(*CAN_ASK))):
    """Is the AI key set, and which documents are loaded? Useful when something does not work."""
    return {"llm_configured": is_configured(), "documents": document_summary()}


@router.post("/ask", response_model=AssistantAnswer)
def ask(body: AskIn, db: Session = Depends(get_db), staff: Staff = Depends(require_roles(*CAN_ASK))):
    """Answers from the loaded guideline documents only, with sources. Decision support, not a diagnosis."""
    try:
        return answer_question(db, staff, body.question, body.triage_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except LlmError as e:
        raise HTTPException(status_code=503, detail=str(e))
