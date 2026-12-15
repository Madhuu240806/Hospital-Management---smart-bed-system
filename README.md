# Smart Hospital Bed Management System

AI-assisted bed management for government hospitals. One database, two portals:
a staff portal (reception, doctor, nurse, bed manager) and a patient/family portal.

**Status:** Phase 1, Step 4 (API plus Streamlit screens: bed board, registration and triage, ward round, family view).

## Run it (Windows, VS Code terminal)

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.seed
uvicorn app.main:app --reload
```

On Mac/Linux, activate with `source venv/bin/activate` instead.

Then open http://127.0.0.1:8000/docs and try `GET /beds` and `GET /beds/summary`.

## Database

Local default is a SQLite file (`hospital.db`). To use PostgreSQL (Neon/Supabase),
set the `DATABASE_URL` environment variable to your connection string.

## Demo logins (after seeding)

`reception1`, `doctor1`, `cardio1`, `nephro1`, `nurse1`, `bedmgr1`, `family1`
Password for all: `demo123` (logins are wired up in Step 2).

## Screens (Streamlit)

Open two terminals, both with `(venv)` active, in the project folder:

```
uvicorn app.main:app --reload          # terminal 1: the API
pip install -r frontend/requirements.txt
streamlit run frontend/app.py          # terminal 2: the screens
```

Streamlit opens http://localhost:8501. Set `API_URL` if the API is not on 127.0.0.1:8000.
