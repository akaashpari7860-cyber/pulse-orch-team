const sb = supabase.createClient(CONFIG.SUPABASE_URL, CONFIG.SUPABASE_KEY);
const HOME = { patient: "patient.html", doctor: "index.html", admin: "admin.html" };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function apiFetch(path, opts = {}) {
  const { data } = await sb.auth.getSession();
  const token = data.session ? data.session.access_token : "";
  const res = await fetch(CONFIG.API + path, {
    ...opts,
    headers: { "Content-Type": "application/json", ...(opts.headers || {}),
               Authorization: "Bearer " + token },
  });
  if (res.status === 401) { await sb.auth.signOut(); location.href = "login.html"; }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}

async function guard(allowedRoles) {
  const { data } = await sb.auth.getSession();
  if (!data.session) { location.href = "login.html"; return null; }
  try {
    const me = await apiFetch("/api/me");
    if (!allowedRoles.includes(me.role)) { location.href = "login.html"; return null; }
    return me;
  } catch (e) { location.href = "login.html"; return null; }
}

async function logout() { await sb.auth.signOut(); location.href = "login.html"; }