const API = "";
let hospitalsById = {};

async function api(path, opts){
  const { data: s } = await sb.auth.getSession();
  const o = {
    ...(opts || {}),
    headers: {
      ...((opts || {}).headers || {}),
      Authorization: "Bearer " + (s.session ? s.session.access_token : "")
    }
  };
  const r = await fetch(API + path, o);
  if(r.status === 401){
    await sb.auth.signOut();
    location.href = "login.html";
  }
  if(!r.ok){
    let detail = "";
    try{ detail = (await r.json()).detail || ""; }catch(e){}
    throw new Error(r.status + " " + r.statusText + (detail ? ": " + detail : ""));
  }
  return r.json();
}

function setStatus(ok, text){
  document.getElementById("dot").className = "dot " + (ok ? "on" : "off");
  document.getElementById("statusText").textContent = text;
}

function meter(label, avail, total){
  total = Number(total) || 0; avail = Number(avail) || 0;
  const pct = total ? Math.round(avail / total * 100) : 0;
  const cls = pct >= 50 ? "" : pct >= 25 ? "mid" : "low";
  return `<div class="meter"><div class="row"><span>${label}</span><span>${avail} of ${total} free</span></div>
    <div class="bar"><i class="${cls}" style="width:${pct}%"></i></div></div>`;
}

async function loadHospitals(){
  const box = document.getElementById("hospitals");
  try{
    const list = await api("/api/hospitals");
    hospitalsById = Object.fromEntries(list.map(h => [h.id, h]));
    box.innerHTML = list.map(h => `<div class="hosp">
      <h3>${esc(h.name)}</h3><div class="loc">${esc(h.location)}</div>
      ${meter("ICU beds", h.icu_beds_available, h.icu_beds_total)}
      ${meter("Trauma beds", h.trauma_beds_available, h.trauma_beds_total)}
      ${meter("Operating rooms", h.operating_rooms_available, h.operating_rooms_total)}
      ${meter("Ventilators", h.ventilators_available, h.ventilators_total)}
    </div>`).join("") || '<span class="empty">No hospitals found.</span>';
    setStatus(true, "Backend connected");
  }catch(e){
    box.innerHTML = `<span class="err">Could not load hospitals. ${esc(e.message)}. Check that uvicorn is running on port 8000 and that this page is open at http://localhost:3000.</span>`;
    setStatus(false, "Backend not reachable");
  }
}

const HIDE = new Set(["id","name","patient_name","created_at","hospital_id","user_id"]);

async function loadPatients(){
  const box = document.getElementById("patients");
  try{
    const list = await api("/api/patients");
    if(!list.length){ box.innerHTML = '<span class="empty">No patients found.</span>'; return; }
    box.innerHTML = list.map(p => {
      const title = p.name || p.patient_name || p.id;
      const hosp = hospitalsById[p.hospital_id];
      const chips = Object.entries(p)
        .filter(([k,v]) => !HIDE.has(k) && v !== null && v !== "" && typeof v !== "object")
        .map(([k,v]) => `<span class="chip">${esc(k.replace(/_/g," "))}: ${esc(v)}</span>`).join("");
      return `<div class="patient">
        <div><div class="pname">${esc(title)}</div>
        <div class="chips">${hosp ? `<span class="chip">at ${esc(hosp.name)}</span>` : ""}${chips}</div></div>
        <div class="actions">
          <button class="primary" data-act="recommend" data-id="${esc(p.id)}">Recommend transfer</button>
          <button data-act="orchestrate" data-id="${esc(p.id)}">Run agents</button>
        </div></div>`;
    }).join("");
  }catch(e){
    box.innerHTML = `<span class="err">Could not load patients. ${esc(e.message)}</span>`;
  }
}
function renderResult(data, title){
  const rec = data.recommended || data.recommendation || null;
  const cands = data.candidates || data.ranked || data.options || [];
  const brain = data.brain || data.decision || {};
  const reason = brain.reasoning || brain.reason || brain.explanation || data.reasoning || "";
  const chosenId = brain.chosen_hospital_id || (rec && rec.hospital_id);
  let html = `<div class="result"><h2>${esc(title)}</h2>`;
  if(rec){
    html += `<div class="pick">Recommended: ${esc(rec.hospital || rec.name || chosenId)}</div>`;
  }
  if(reason) html += `<p class="reason">${esc(reason)}</p>`;
  if(Array.isArray(cands) && cands.length){
    html += cands.map(c => `<div class="cand">
      <span class="${c.hospital_id === chosenId ? "pick" : ""}">${esc(c.hospital || c.name)}</span>
      <span>score ${esc(c.score)} · ICU free ${esc(c.icu_beds_available)} · blood ${esc(c.blood_units)} · specialist ${c.specialist_available ? "yes" : "no"}</span>
    </div>`).join("");
  }
  html += `<details><summary>Full response</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details></div>`;
  document.getElementById("result").innerHTML = html;
}

document.getElementById("patients").addEventListener("click", async ev => {
  const btn = ev.target.closest("button[data-act]");
  if(!btn) return;
  const id = btn.dataset.id, act = btn.dataset.act;
  const out = document.getElementById("result");
  btn.disabled = true;
  out.innerHTML = '<div class="result empty">Working… the AI decision can take a few seconds.</div>';
  try{
    const data = act === "recommend"
      ? await api("/api/recommend-transfer/" + encodeURIComponent(id))
      : await api("/api/orchestrate/" + encodeURIComponent(id), {method:"POST"});
    renderResult(data, act === "recommend" ? "Transfer recommendation" : "Agent run result");
    loadEvents();
  }catch(e){
    out.innerHTML = `<div class="result err">Request failed. ${esc(e.message)}</div>`;
  }finally{ btn.disabled = false; }
});

async function loadEvents(){
  const box = document.getElementById("events");
  try{
    let list = await api("/api/agent-events");
    if(!Array.isArray(list)) list = list.events || [];
    list = list.slice().sort((a,b) => String(b.created_at||"").localeCompare(String(a.created_at||""))).slice(0,30);
    box.innerHTML = list.length ? list.map(e => {
      const who = e.agent || e.agent_name || e.source || "agent";
      const what = e.event_type || e.type || e.action || "";
      const msg = e.message || e.details || e.description || e.payload || "";
      const text = typeof msg === "object" ? JSON.stringify(msg) : msg;
      return `<div class="event"><div class="meta">${esc(who)} ${what ? "· " + esc(what) : ""} · ${esc(e.created_at ? new Date(e.created_at).toLocaleString() : "")}</div>${esc(text)}</div>`;
    }).join("") : '<span class="empty">No events yet. Click "Run agents" on a patient to create some.</span>';
  }catch(e){
    box.innerHTML = `<span class="err">Could not load events. ${esc(e.message)}</span>`;
  }
}

(async () => {
  const me = await guard(["doctor", "admin"]);
  if(!me) return;
  document.documentElement.style.visibility = "visible";
  document.getElementById("who").textContent = (me.full_name || me.email) + " (" + me.role + ")";
  if(me.role === "admin") document.getElementById("adminLink").style.display = "inline";
  document.getElementById("logoutBtn").onclick = logout;

  await loadHospitals();
  loadPatients();
  loadEvents();
  setInterval(loadEvents, 5000);
  setInterval(loadHospitals, 15000);
  setInterval(loadPatients, 15000);
})();