Smart Hospital Bed Management System

AI-assisted bed management for government hospitals. One database, two portals: a staff portal (registration, triage, live bed board, ward round) and a family portal (where is my patient, and what has the doctor said).

Live demo: https://smart-bed-app.onrender.com (Free hosting: the first page load after a quiet period can take up to a minute while the server wakes up.) 

<img width="960" height="410" alt="image" src="https://github.com/user-attachments/assets/83c7b0cf-c993-4eb4-b85f-1fb5fa3e1fd6" />

<img width="960" height="417" alt="image" src="https://github.com/user-attachments/assets/e0f9a4bb-d432-4255-8461-84ed065d653b" />

<img width="960" height="406" alt="image" src="https://github.com/user-attachments/assets/57af2f08-d006-4edd-b6f6-19309cba3fe9" />



Why this project

In many government hospital emergency wards, a patient is sent from room to room until someone finds a free bed. This system reserves a bed before the patient is sent anywhere, and gives the patient a slip with the colour zone, floor, ward, room, bed and directions. Families can see where their patient is without crowding the ward.

What it does (Phase 1, working)

Staff portal

Role-based logins: reception, doctor, nurse, bed manager
Patient registration and triage (red / yellow / green zone)
Nurse or doctor confirms the decision; a free bed is reserved automatically
Live bed board: free, reserved, occupied, cleaning (refreshes every 10 seconds)
A reserved bed is released automatically if the patient does not arrive within 15 minutes
Male / female ward matching by patient sex
Ward round screen: mark arrival, doctor diagnosis and condition note, discharge, bed cleaning
Printable-style slip: zone, floor, ward, room, bed, directions

Family portal

A family login is created by staff, only with the patient's consent
Family sees bed location, status and doctor-approved updates
Risk is shown as Low / Medium / High, not raw numbers
Every time the family views the record, it is logged

Clinical assistant (RAG, staff only)

Nurses and doctors can ask questions about the loaded guideline documents
Answers come only from the documents, with numbered sources shown
If the documents do not answer the question, it says so and does not call the AI
Phone numbers and e-mails are removed before anything is sent; patient names are never sent
It is decision support only. It does not diagnose and does not give doses. The nurse or doctor decides.
Every question is logged
Tech stack
Part	Technology
API	FastAPI, SQLAlchemy 2, JWT login (PyJWT)
Database	PostgreSQL on Neon (SQLite for local development)
Frontend	Streamlit
Retrieval (RAG)	TF-IDF with scikit-learn, PDF reading with pypdf
LLM	Google Gemini (free tier), called through its REST API
Hosting	Render (API and Streamlit as two services)
Design decisions
No double booking. On PostgreSQL the bed search uses row locks (FOR UPDATE SKIP LOCKED), so two staff members cannot reserve the same bed at the same moment.
Expiry works on a sleeping server. Reservations are released by a background loop and also whenever the bed board or slip is read, so it still works when the free host has been asleep.
RAG with a safety gate. If the best matching passage scores below a threshold, the assistant refuses instead of letting the LLM guess.
Privacy by design. Role checks on every endpoint, family consent, a view log, and redaction before any text leaves the server.
Simple retrieval on purpose. TF-IDF needs no GPU, no vector database and no extra cost, and it is easy to explain and test.
Run it on your computer (Windows, PowerShell)
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.seed
uvicorn app.main:app --reload

In a second terminal:

venv\Scripts\activate
pip install -r frontend/requirements.txt
streamlit run frontend/app.py

Open http://localhost:8501. API documentation is at http://127.0.0.1:8000/docs.

To use the clinical assistant, set these before starting uvicorn (never write them in code or commit them):

$env:GEMINI_API_KEY="your key"
$env:GEMINI_MODEL="a model name from Google AI Studio"

Put guideline documents (.md, .txt or .pdf) in the knowledge/ folder and restart the API. See knowledge/README.md.

Settings (environment variables)
Name	Meaning
DATABASE_URL	PostgreSQL address. If not set, a local SQLite file is used
SECRET_KEY	Long random text that signs login tokens
GEMINI_API_KEY, GEMINI_MODEL	For the clinical assistant
API_URL	Address of the API, used by the Streamlit app
SEED_PASSWORD	Password for the demo accounts created by the seed script
Demo logins

Staff: reception1, doctor1, cardio1, nephro1, nurse1, bedmgr1. Family: family1. The demo password is shared on request (see the contact on my GitHub profile). All patients in the demo are invented.

Status and roadmap
Phase 1: logins, registration and triage, live bed board, slip, doctor updates for families, clinical assistant (done, deployed)
Phase 2: a risk model (scikit-learn) trained on public or synthetic data, reported honestly with recall for high-risk patients, plus specialist alerts with acknowledgement and escalation
Phase 3, if time allows: digital prescription and a QR navigation map
Important

This is a student project built for learning. It is not a medical device, it has not been clinically validated, and it must not be used to make real patient decisions. 
