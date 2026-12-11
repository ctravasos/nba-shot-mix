// Toggles (FGA / FGM), table sorting, text / minutes-per-game filters, hover tooltips.

document.querySelectorAll(".toggle").forEach((group) => {
  const name = group.dataset.toggle;
  group.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      group.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(`[data-panel="${name}"]`).forEach((panel) => {
        panel.hidden = panel.dataset.name !== btn.dataset.show;
      });
    });
  });
});

document.querySelectorAll("table.sortable").forEach((table) => {
  table.querySelectorAll("th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const idx = [...th.parentNode.children].indexOf(th);
      const numeric = th.dataset.sort === "num";
      const desc = !th.classList.contains("sorted-desc");  // first click sorts high -> low
      table.querySelectorAll("th").forEach((h) => h.classList.remove("sorted-asc", "sorted-desc"));
      th.classList.add(desc ? "sorted-desc" : "sorted-asc");
      const body = table.tBodies[0];
      const value = (row) => {
        const cell = row.children[idx];
        if (!numeric) return cell.textContent.trim().toLowerCase();
        const v = parseFloat(cell.dataset.v ?? cell.textContent);
        return Number.isNaN(v) ? -Infinity : v;
      };
      const rows = [...body.rows].sort((a, b) => {
        const [x, y] = [value(a), value(b)];
        const cmp = numeric ? x - y : x.localeCompare(y);
        return desc ? -cmp : cmp;
      });
      body.append(...rows);
      body.prepend(...body.querySelectorAll("tr[data-pin]"));
    });
  });
});

function applyFilters(tableName) {
  const input = document.querySelector(`[data-filter-table="${tableName}"]`);
  const mpgGroup = document.querySelector(`[data-min-mpg="${tableName}"]`);
  const activeMpg = mpgGroup && mpgGroup.querySelector(".pill.active");
  const minMpg = activeMpg ? parseFloat(activeMpg.dataset.mpg) || 0 : 0;
  const q = input ? input.value.trim().toLowerCase() : "";
  let shown = 0;
  const rows = document.querySelectorAll(`table[data-table="${tableName}"] tbody tr`);
  rows.forEach((row) => {
    if (row.hasAttribute("data-pin")) return;  // league-average row always shows
    const textOk = !q || row.textContent.toLowerCase().includes(q);
    const mpgOk = row.dataset.mpg === undefined || parseFloat(row.dataset.mpg) >= minMpg;
    row.hidden = !(textOk && mpgOk);
    if (!row.hidden) shown++;
  });
  const count = document.querySelector(`[data-count="${tableName}"]`);
  if (count) count.textContent = `${shown} players`;
  if (activeMpg) localStorage.setItem(`minmpg3:${tableName}`, activeMpg.dataset.mpg);
}

// MPG pills: one active at a time; remembered per table
document.querySelectorAll("[data-min-mpg]").forEach((group) => {
  const name = group.dataset.minMpg;
  const pills = [...group.querySelectorAll(".pill")];
  const saved = localStorage.getItem(`minmpg3:${name}`);
  if (saved !== null && pills.some((p) => p.dataset.mpg === saved)) {
    pills.forEach((p) => p.classList.toggle("active", p.dataset.mpg === saved));
  }
  pills.forEach((p) => p.addEventListener("click", () => {
    pills.forEach((q) => q.classList.toggle("active", q === p));
    applyFilters(name);
  }));
});

document.querySelectorAll("[data-filter-table], [data-min-mpg]").forEach((el) => {
  const name = el.dataset.filterTable || el.dataset.minMpg;
  if (el.dataset.filterTable) el.addEventListener("input", () => applyFilters(name));
  applyFilters(name);
});

// A link to #p<id> (from a team page) must show that row even if it's a small sample
if (location.hash.startsWith("#p")) {
  const row = document.querySelector(location.hash);
  if (row) { row.hidden = false; row.scrollIntoView({ block: "center" }); }
}

// Tooltips for anything with data-tip (bars, impact cells)
const tip = document.querySelector(".tip");
if (tip) {
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest("[data-tip]");
    if (!el) { tip.hidden = true; return; }
    tip.textContent = el.dataset.tip;
    tip.hidden = false;
  });
  document.addEventListener("mousemove", (e) => {
    if (tip.hidden) return;
    const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = `${x}px`;
    tip.style.top = `${e.clientY + 16}px`;
  });
}

// Today page: the build ships yesterday / today / tomorrow; show the visitor's current
// Eastern-time date (falls back to the latest earlier day, then the first).
const days = [...document.querySelectorAll("section.day[data-date]")];
if (days.length) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
  const pick = days.find((d) => d.dataset.date === today)
    || days.filter((d) => d.dataset.date <= today).pop() || days[0];
  days.forEach((d) => { d.hidden = d !== pick; });
}
