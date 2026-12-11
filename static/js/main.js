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
  const mpgInput = document.querySelector(`[data-min-mpg="${tableName}"]`);
  const minMpg = mpgInput ? parseFloat(mpgInput.value) || 0 : 0;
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
  if (mpgInput) localStorage.setItem(`minmpg2:${tableName}`, mpgInput.value);
}

document.querySelectorAll("[data-min-mpg]").forEach((el) => {
  const saved = localStorage.getItem(`minmpg2:${el.dataset.minMpg}`);
  if (saved !== null) el.value = saved;
});

document.querySelectorAll("[data-filter-table], [data-min-mpg]").forEach((el) => {
  const name = el.dataset.filterTable || el.dataset.minMpg;
  el.addEventListener("input", () => applyFilters(name));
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
