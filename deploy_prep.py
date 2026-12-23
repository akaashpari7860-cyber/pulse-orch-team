# Run once from the pulse-orch-team folder: python deploy_prep.py
# Makes the backend serve the website too, so there is one public link.
import re
from pathlib import Path

main = Path("backend/main.py")
code = main.read_text(encoding="utf-8-sig")
Path("backend/main.py.bak").write_text(code, encoding="utf-8")

if "StaticFiles" not in code:
    code = re.sub(r"""@app\.get\((["'])/\1\)""", '@app.get("/api/health")', code)
    code += '''

# Serve the website (keep this at the very end of the file)
from pathlib import Path
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True), name="site")
'''
    main.write_text(code, encoding="utf-8")

for f in Path("frontend").rglob("*"):
    if f.suffix in (".html", ".js"):
        text = f.read_text(encoding="utf-8-sig")
        new = re.sub(r"https?://(127\.0\.0\.1|localhost):8000", "", text)
        new = new.replace("setInterval(loadHospitals, 15000);",
                          "setInterval(loadHospitals, 15000);\n  setInterval(loadPatients, 15000);")
        if new != text:
            f.write_text(new, encoding="utf-8")
            print("updated", f)
print("Done.")
