"""Puts the pieces together: clean the question, find passages, ask the LLM, log it."""
from sqlalchemy.orm import Session

from app.config import RAG_MIN_SCORE
from app.models import AssistantLog, Patient, Staff, TriageRecord
from app.schemas import AssistantAnswer, AssistantSource
from app.services.llm import LlmError, generate
from app.services.rag import build_prompt, get_index, redact

DISCLAIMER = "Decision support only. This is not a diagnosis. The nurse or doctor decides."
NOT_FOUND = "The loaded documents do not answer this."


def _case_text(triage: TriageRecord, patient: Patient) -> str:
    """Age, sex, complaint and vitals. Never the name, phone or address."""
    parts = [f"{patient.age} years, {patient.sex}", f"complaint: {redact(triage.complaint)}"]
    vitals = [
        ("heart rate", triage.heart_rate, "/min"), ("systolic BP", triage.systolic_bp, ""),
        ("diastolic BP", triage.diastolic_bp, ""), ("breathing rate", triage.resp_rate, "/min"),
        ("SpO2", triage.spo2, "%"), ("temperature", triage.temperature_c, " C"),
    ]
    parts += [f"{label} {value}{unit}" for label, value, unit in vitals if value is not None]
    return "; ".join(parts)


def _log(db: Session, staff: Staff, triage_id, question: str, sources: str, answered: bool) -> None:
    db.add(AssistantLog(staff_id=staff.id, triage_id=triage_id, question=question,
                        sources=sources or None, answered=answered))
    db.commit()


def answer_question(db: Session, staff: Staff, question: str, triage_id: int | None) -> AssistantAnswer:
    question = redact(question).strip()

    case_text = ""
    if triage_id is not None:
        triage = db.get(TriageRecord, triage_id)
        if triage is None:
            raise LookupError("Triage record not found.")
        case_text = _case_text(triage, db.get(Patient, triage.patient_id))

    index = get_index()
    hits = index.search(f"{question} {case_text}") if index else []

    # Nothing relevant in the documents: do NOT ask the LLM, so it cannot invent an answer.
    if not hits or hits[0][1] < RAG_MIN_SCORE:
        _log(db, staff, triage_id, question, "", False)
        return AssistantAnswer(answer=NOT_FOUND, answered=False, sources=[], disclaimer=DISCLAIMER)

    try:
        text = generate(build_prompt(question, case_text, hits))
    except LlmError:
        _log(db, staff, triage_id, question, "", False)
        raise

    sources = [
        AssistantSource(
            number=n, document=chunk.document, page=chunk.page,
            excerpt=chunk.text[:350], score=round(score, 3),
        )
        for n, (chunk, score) in enumerate(hits, start=1)
    ]
    used = "; ".join(f"{s.document}{' p.' + str(s.page) if s.page else ''}" for s in sources)
    answered = NOT_FOUND not in text
    _log(db, staff, triage_id, question, used, answered)
    return AssistantAnswer(answer=text, answered=answered, sources=sources, disclaimer=DISCLAIMER)
