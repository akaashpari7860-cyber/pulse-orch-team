import os
from fastapi import Header, HTTPException, Depends
from supabase import create_client
from dotenv import load_dotenv

load_dotenv()
sb_admin = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

def get_current_user(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing token")
    token = authorization.split(" ", 1)[1]
    try:
        user = sb_admin.auth.get_user(token).user
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    if not user:
        raise HTTPException(401, "Invalid token")
    rows = sb_admin.table("profiles").select("*").eq("id", user.id).execute().data
    if not rows:
        # signed up before the trigger existed: treat as patient
        sb_admin.table("profiles").insert(
            {"id": user.id, "email": user.email, "role": "patient"}).execute()
        rows = [{"role": "patient", "full_name": None, "hospital_id": None}]
    p = rows[0]
    return {"id": user.id, "email": user.email, "role": p["role"],
            "full_name": p.get("full_name"), "hospital_id": p.get("hospital_id")}

def require_role(*roles):
    def checker(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "Requires role: " + ", ".join(roles))
        return user
    return checker