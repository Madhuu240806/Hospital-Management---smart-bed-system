"""Settings. Everything comes from environment variables so the same code
runs on your laptop (SQLite) and on Render (PostgreSQL on Neon/Supabase)."""
import os


def _fix_db_url(url: str) -> str:
    # Neon / Supabase / Render give "postgres://..." or "postgresql://...".
    # SQLAlchemy needs the driver name in it.
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


# Local default: a file called hospital.db in the project folder.
DATABASE_URL = _fix_db_url(os.environ.get("DATABASE_URL", "sqlite:///./hospital.db"))

# Secret used to sign login tokens. On Render, set a long random SECRET_KEY.
# The default below is for local development ONLY.
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-key-change-me-before-deploying-1234567890")
TOKEN_EXPIRE_MINUTES = int(os.environ.get("TOKEN_EXPIRE_MINUTES", "480"))  # 8 hours = one shift

# A reserved bed is released if the patient has not arrived by then.
RESERVATION_MINUTES = int(os.environ.get("RESERVATION_MINUTES", "15"))

# How often the server checks for expired reservations in the background.
RELEASE_CHECK_SECONDS = int(os.environ.get("RELEASE_CHECK_SECONDS", "30"))

# ---- Clinical assistant (RAG) ----
# The API key and model name are NEVER written in the code. Set them as environment
# variables. Get a free key from Google AI Studio and copy the model id from its code sample.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").removeprefix("models/")

# Folder with the guideline documents (.pdf, .txt, .md) the assistant may quote from.
KNOWLEDGE_DIR = os.environ.get("KNOWLEDGE_DIR", "knowledge")

# If the best matching passage scores below this, the assistant says "not found"
# instead of asking the LLM (so it cannot make things up).
RAG_MIN_SCORE = float(os.environ.get("RAG_MIN_SCORE", "0.08"))
