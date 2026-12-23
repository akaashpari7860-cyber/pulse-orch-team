// Adds a sidebar and live summary cards to the dashboard. Other pages are left alone.
(() => {
  const patients = document.getElementById("patients");
  const hospitals = document.getElementById("hospitals");
  if (!patients || !hospitals) return;

  const side = document.createElement("nav");
  side.id = "side";
  [["Hospitals", hospitals], ["Patients", patients], ["Agent events", document.getElementById("events")]]
    .forEach(([label, el]) => {
      if (!el) return;
      const card = el.closest("section") || el;
      const a = document.createElement("a");
      a.href = "#";
      a.textContent = label;
      a.onclick = e => { e.preventDefault(); card.scrollIntoView({behavior: "smooth"}); };
      side.append(a);
    });
  document.body.prepend(side);
  document.body.classList.add("has-side");

  const stats = document.createElement("div");
  stats.id = "stats";
  const first = hospitals.closest("section") || hospitals;
  first.before(stats);

  function update() {
    const rows = [...patients.querySelectorAll(".patient")];
    const critical = rows.filter(r => /triage level: critical/i.test(r.textContent)).length;
    let icu = 0;
    hospitals.querySelectorAll(".meter .row").forEach(r => {
      const m = r.textContent.match(/ICU beds\s*(\d+) of/);
      if (m) icu += Number(m[1]);
    });
    stats.innerHTML = [[rows.length, "Patients"], [icu, "Free ICU beds"], [critical, "Critical cases"]]
      .map(([n, label]) => `<div><b>${n}</b>${label}</div>`).join("");
  }
  const watch = new MutationObserver(update);
  watch.observe(patients, {childList: true, subtree: true});
  watch.observe(hospitals, {childList: true, subtree: true});
  update();
})();
