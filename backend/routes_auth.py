from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth import get_current_user, require_role, sb_admin

router = APIRouter()

class NewStaff(BaseModel):
    email: str
    password: str
    full_name: str
    role: str
    hospital_id: str | None = None

class LinkReq(BaseModel):
    email: str
    patient_id: str

@router.get("/api/me")
def me(user=Depends(get_current_user)):
    return user

@router.get("/api/patient/me")
def patient_me(user=Depends(require_role("patient"))):
    rec = sb_admin.table("patients").select("*").eq("user_id", user["id"]).execute().data
    if not rec:
        return {"linked": False}
    p = rec[0]
    hospital = []
    if p.get("hospital_id"):
        hospital = sb_admin.table("hospitals").select("name,location").eq("id", p["hospital_id"]).execute().data
    return {
        "linked": True, "patient": p, "hospital": hospital,
        "allergies": sb_admin.table("allergies").select("*").eq("patient_id", p["id"]).execute().data,
        "events": sb_admin.table("agent_events").select("*").eq("patient_id", p["id"])
                  .order("created_at", desc=True).execute().data,
    }

@router.get("/api/admin/users")
def list_users(user=Depends(require_role("admin"))):
    return sb_admin.table("profiles").select("*").order("created_at", desc=True).execute().data

@router.post("/api/admin/users")
def create_staff(body: NewStaff, user=Depends(require_role("admin"))):
    if body.role not in ("doctor", "admin"):
        raise HTTPException(400, "role must be doctor or admin")
    created = sb_admin.auth.admin.create_user({
        "email": body.email, "password": body.password, "email_confirm": True,
        "user_metadata": {"full_name": body.full_name}})
    sb_admin.table("profiles").update(
        {"role": body.role, "full_name": body.full_name, "hospital_id": body.hospital_id}
    ).eq("id", created.user.id).execute()
    return {"ok": True, "id": created.user.id}

@router.post("/api/admin/link-patient")
def link_patient(body: LinkReq, user=Depends(require_role("admin"))):
    prof = sb_admin.table("profiles").select("id").eq("email", body.email).execute().data
    if not prof:
        raise HTTPException(404, "No user with that email")
    sb_admin.table("patients").update({"user_id": prof[0]["id"]}).eq("id", body.patient_id).execute()
    return {"ok": True}