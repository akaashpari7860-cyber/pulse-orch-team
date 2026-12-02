# Pulse-Orch
Backend: FastAPI + Supabase + Anthropic (port 8000)
Frontend: single HTML page (port 3000, open via localhost:3000)

## Run
Terminal 1: cd backend, venv\Scripts\activate, uvicorn main:app --reload
Terminal 2: cd frontend, python -m http.server 3000
Open http://localhost:3000

## Setup on a new PC
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Create backend\.env with SUPABASE_URL, SUPABASE_KEY, ANTHROPIC_API_KEY (never commit it)

## Notes
Supabase free projects pause when inactive. Restore the project from the dashboard if the API returns 500 errors.
