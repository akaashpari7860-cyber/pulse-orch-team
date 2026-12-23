from fastapi import Depends, HTTPException
from auth import get_current_user, require_role
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client, Client
from dotenv import load_dotenv
import os

load_dotenv()
supabase: Client = create_client(os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY"))

from google import genai
import json

gemini_client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

app = FastAPI()
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:3000"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

@app.get("/api/health")
def read_root():
    return {"message": "PULSE-ORCH backend is running"}

@app.get("/api/hospitals", dependencies=[Depends(require_role("doctor","admin"))])
def get_hospitals():
    return supabase.table("hospitals").select("*").execute().data

@app.get("/api/patients", dependencies=[Depends(require_role("doctor","admin"))])
def get_patients():
    return supabase.table("patients").select("*").execute().data

@app.get("/api/patients/{patient_id}", dependencies=[Depends(require_role("doctor","admin"))])
def get_patient(patient_id: str):
    result = supabase.table("patients").select("*").eq("id", patient_id).execute().data
    return result[0] if result else {"error": "Patient not found"}

@app.get("/api/doctors", dependencies=[Depends(require_role("doctor","admin"))])
def get_doctors():
    return supabase.table("doctors").select("*").execute().data

@app.get("/api/blood-inventory", dependencies=[Depends(require_role("doctor","admin"))])
def get_blood_inventory():
    return supabase.table("blood_inventory").select("*").execute().data

@app.get("/api/equipment", dependencies=[Depends(require_role("doctor","admin"))])
def get_equipment():
    return supabase.table("equipment").select("*").execute().data

@app.get("/api/allergies/{patient_id}", dependencies=[Depends(require_role("doctor","admin"))])
def get_allergies(patient_id: str):
    return supabase.table("allergies").select("*").eq("patient_id", patient_id).execute().data

from datetime import datetime

EMERGENCY_SPECIALTY_MAP = {
    "Road Accident": "Trauma Surgeon", "Gunshot Wound": "Trauma Surgeon",
    "Cardiac Event": "Cardiologist", "Stroke": "Neurosurgeon",
    "Fall Injury": "Orthopedic Surgeon", "Burn Injury": "Trauma Surgeon",
    "Respiratory Distress": "Emergency Physician",
    "Allergic Reaction": "Emergency Physician",
}

def log_event(patient_id, agent_name, message, status):
    supabase.table("agent_events").insert({
        "patient_id": patient_id, "agent_name": agent_name,
        "message": message, "status": status,
    }).execute()

@app.post("/api/orchestrate/{patient_id}", dependencies=[Depends(require_role("doctor","admin"))])
def orchestrate_patient(patient_id: str):
    patient = supabase.table("patients").select("*").eq("id", patient_id).execute().data[0]
    hospital = supabase.table("hospitals").select("*").eq("id", patient["hospital_id"]).execute().data[0]
    events = []

    msg = f'Patient classified as {patient["triage_level"].upper()}'
    log_event(patient_id, "TRIAGE AGENT", msg, "success")
    events.append({"agent": "TRIAGE AGENT", "message": msg, "status": "success"})

    ok = hospital["icu_beds_available"] > 0
    msg = f'{"ICU bed available" if ok else "No ICU beds available"} at {hospital["name"]}'
    log_event(patient_id, "BED AGENT", msg, "success" if ok else "warning")
    events.append({"agent": "BED AGENT", "message": msg, "status": "success" if ok else "warning"})

    if patient["emergency_type"] in ["Road Accident", "Gunshot Wound", "Burn Injury"]:
        blood = supabase.table("blood_inventory").select("*").eq("hospital_id", hospital["id"]).execute().data
        total = sum(b["units_available"] for b in blood)
        status = "success" if total >= 3 else "warning"
        msg = f"Blood supply: {total} units at {hospital['name']}"
        log_event(patient_id, "BLOOD AGENT", msg, status)
        events.append({"agent": "BLOOD AGENT", "message": msg, "status": status})

    specialty = EMERGENCY_SPECIALTY_MAP.get(patient["emergency_type"], "Emergency Physician")
    doctors = supabase.table("doctors").select("*").eq("hospital_id", hospital["id"]).eq("specialty", specialty).execute().data
    available = next((d for d in doctors if d["is_available"]), None)
    status = "success" if available else "warning"
    msg = f'{specialty} {"available" if available else "unavailable"} at {hospital["name"]}'
    log_event(patient_id, "DOCTOR AGENT", msg, status)
    events.append({"agent": "DOCTOR AGENT", "message": msg, "status": status})

    has_warning = any(e["status"] == "warning" for e in events)
    msg = "Resource conflict detected" if has_warning else "All resources confirmed"
    log_event(patient_id, "ORCHESTRATOR", msg, "warning" if has_warning else "success")
    events.append({"agent": "ORCHESTRATOR", "message": msg, "status": "warning" if has_warning else "success"})

    return {"patient_id": patient_id, "events": events}

@app.get("/api/agent-events", dependencies=[Depends(require_role("doctor","admin"))])
def get_agent_events():
    return supabase.table("agent_events").select("*").order("created_at", desc=True).limit(20).execute().data
@app.get("/api/shadow-mode/{hospital_id}", dependencies=[Depends(require_role("doctor","admin"))])
def shadow_mode(hospital_id: str):
    hospital = supabase.table("hospitals").select("*").eq("id", hospital_id).execute().data[0]
    critical_incoming = supabase.table("patients").select("*") \
        .eq("hospital_id", hospital_id).eq("status", "registered") \
        .eq("triage_level", "critical").execute().data

    icu_available = hospital["icu_beds_available"]
    incoming_needing_icu = len(critical_incoming)

    if incoming_needing_icu >= icu_available and icu_available > 0:
        minutes = round((icu_available / max(incoming_needing_icu, 1)) * 15)
        return {"hospital": hospital["name"], "warning": True,
                "message": f"ICU CAPACITY SHORTAGE PREDICTED â€” exhausted in ~{minutes} minutes.",
                "icu_beds_available": icu_available, "critical_patients_incoming": incoming_needing_icu}
    elif icu_available == 0:
        return {"hospital": hospital["name"], "warning": True, "message": "ICU CAPACITY ALREADY EXHAUSTED.",
                "icu_beds_available": 0, "critical_patients_incoming": incoming_needing_icu}
    return {"hospital": hospital["name"], "warning": False, "message": "Capacity nominal.",
            "icu_beds_available": icu_available, "critical_patients_incoming": incoming_needing_icu}


@app.get("/api/recommend-transfer/{patient_id}", dependencies=[Depends(require_role("doctor","admin"))])
def recommend_transfer(patient_id: str):
    patient = supabase.table("patients").select("*").eq("id", patient_id).execute().data[0]
    hospitals = supabase.table("hospitals").select("*").execute().data
    specialty = EMERGENCY_SPECIALTY_MAP.get(patient["emergency_type"], "Emergency Physician")

    scored = []
    for h in hospitals:
        if h["id"] == patient["hospital_id"]:
            continue
        doctors = supabase.table("doctors").select("*").eq("hospital_id", h["id"]) \
            .eq("specialty", specialty).eq("is_available", True).execute().data
        blood = supabase.table("blood_inventory").select("*").eq("hospital_id", h["id"]).execute().data
        blood_total = sum(b["units_available"] for b in blood)
        score = (h["icu_beds_available"] * 3 + len(doctors) * 3
                 + min(blood_total, 10) + h["operating_rooms_available"] * 2)
        scored.append({"hospital": h["name"], "hospital_id": h["id"], "score": score,
                        "icu_beds_available": h["icu_beds_available"],
                        "specialist_available": len(doctors) > 0, "blood_units": blood_total})

    scored.sort(key=lambda x: x["score"], reverse=True)

    candidates = scored[:3]
    brain = brain_agent_decision(patient, candidates)

    recommended = next(
        (h for h in candidates
         if h["hospital_id"] == brain["chosen_hospital_id"]),
        candidates[0] if candidates else None
    )

    if recommended:
        log_event(
            patient_id,
            "BRAIN AGENT",
            f"Recommended {recommended['hospital']} - {brain['reasoning']}",
            "success"
        )

    return {
        "patient_id": patient_id,
        "recommended": recommended,
        "brain_agent_reasoning": brain["reasoning"],
        "all_options": scored
    }
def brain_agent_decision(patient, scored_options):
    if not scored_options:
        return {
            "chosen_hospital_id": None,
            "reasoning": "No candidate hospitals available."
        }

    prompt = f"""You are a hospital allocation assistant.

You must choose the safest and most appropriate hospital from the
verified candidate hospitals below.

Do NOT invent resources.
Do NOT change any numbers.
Do NOT choose a hospital that is not in the candidate list.

Patient emergency: {patient['emergency_type']}
Triage level: {patient['triage_level']}

Candidate hospitals:
{json.dumps(scored_options)}

Choose the best hospital based only on the information provided.

Respond ONLY as JSON:
{{
    "chosen_hospital_id": "...",
    "reasoning": "One short sentence explaining why this hospital is preferred."
}}
"""

    try:
        response = gemini_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )

        raw = response.text.strip()
        decision = json.loads(raw)

        valid_ids = {
            option["hospital_id"]
            for option in scored_options
        }

        if decision.get("chosen_hospital_id") not in valid_ids:
            raise ValueError("LLM returned an invalid hospital id")

        return decision

    except Exception as e:
        return {
            "chosen_hospital_id": scored_options[0]["hospital_id"],
            "reasoning": (
                f"Fallback: highest deterministic score. Error: {str(e)}"
            )
        }


from routes_auth import router as auth_router
app.include_router(auth_router)




# Serve the website (keep this at the very end of the file)
from pathlib import Path
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True), name="site")
