// Team page: Combine players.
// lineup-data = {players: {id: name}, units: [[ids[5], secs, fga2, fga3, fgm2, fgm3], ...]}.
// A combination (each picked player On or Off) = sum of the units that match every pick.
(() => {
  const root = document.querySelector("[data-combo]");
  const dataEl = document.getElementById("lineup-data");
  if (!root || !dataEl) return;
  const { units } = JSON.parse(dataEl.textContent);
  const MAX = 5;
  const SMALL_FGA = 100;
  const picks = new Map();  // pid -> "on" | "off"

  const pct = (x, d = 0) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
  const share = (a, b) => (a + b ? a / (a + b) : null);
  const signed = (x) => {
    if (x == null) return "–";
    if (Math.round(x * 1000) === 0) return "0.0%";
    return (x > 0 ? "+" : "−") + Math.abs(x * 100).toFixed(1) + "%";
  };
  const bar = (two) => {
    if (two == null) return "–";
    const w2 = (two * 100).toFixed(1), w3 = ((1 - two) * 100).toFixed(1);
    return '<div class="mix"><span class="mix-2" style="width:' + w2 + '%">' + pct(two) +
      '</span><span class="mix-3" style="width:' + w3 + '%">' + pct(1 - two) + "</span></div>";
  };

  function sum(filter) {
    const t = { secs: 0, a2: 0, a3: 0, m2: 0, m3: 0 };
    for (const [five, secs, a2, a3, m2, m3] of units) {
      if (!filter(five)) continue;
      t.secs += secs; t.a2 += a2; t.a3 += a3; t.m2 += m2; t.m3 += m3;
    }
    return Object.assign(t, {
      fga2: share(t.a2, t.a3), fgm2: share(t.m2, t.m3),
      p2: t.a2 ? t.m2 / t.a2 : null, p3: t.a3 ? t.m3 / t.a3 : null,
      fg: t.a2 + t.a3 ? (t.m2 + t.m3) / (t.a2 + t.a3) : null,
    });
  }
  const team = sum(() => true);
  const q = (sel) => root.querySelector(sel);

  function fill(prefix, r) {
    q("." + prefix + "-fga").innerHTML = bar(r.fga2);
    q("." + prefix + "-fgm").innerHTML = bar(r.fgm2);
    q("." + prefix + "-p2").textContent = pct(r.p2, 1);
    q("." + prefix + "-p3").textContent = pct(r.p3, 1);
    q("." + prefix + "-fg").textContent = pct(r.fg, 1);
  }
  fill("t", team);

  // Change in the 2s share, shown as "+x% 2s" or "+x% 3s" (which way the split moves)
  const mixDelta = (x) => {
    if (x == null) return "–";
    if (Math.round(x * 1000) === 0) return "0.0%";
    return '<span class="combo-delta">' + signed(Math.abs(x)) + " " + (x > 0 ? "2s" : "3s") + "</span>";
  };

  function nameOf(pid) {
    return q('.combo-player[data-pid="' + pid + '"] .combo-name').firstChild.textContent.trim();
  }

  function saveToUrl(on, off) {
    const h = new URLSearchParams(location.hash.slice(1));
    h.delete("on"); h.delete("off");
    if (on.length) h.set("on", on.join(","));
    if (off.length) h.set("off", off.join(","));
    const s = h.toString();
    history.replaceState(null, "", s ? "#" + s : location.pathname);
  }

  function render() {
    root.querySelectorAll(".combo-player").forEach((row) => {
      const state = picks.get(row.dataset.pid) || "any";
      row.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.state === state));
      row.classList.toggle("picked", state !== "any");
      row.classList.toggle("locked", state === "any" && picks.size >= MAX);
    });
    const chips = q(".combo-chips");
    chips.innerHTML = "";
    picks.forEach((st, pid) => {
      const c = document.createElement("button");
      c.type = "button";
      c.className = "chip chip-" + st;
      c.innerHTML = nameOf(pid) + " <b>" + st.toUpperCase() + "</b> ×";
      c.addEventListener("click", () => { picks.delete(pid); render(); });
      chips.appendChild(c);
    });

    const on = [], off = [];
    picks.forEach((st, pid) => (st === "on" ? on : off).push(pid));
    saveToUrl(on, off);

    const empty = picks.size === 0;
    q(".combo-empty").hidden = !empty;
    q(".combo-out").hidden = empty;
    if (empty) return;

    const onN = on.map(Number), offN = off.map(Number);
    const r = sum((five) => onN.every((p) => five.includes(p)) && offN.every((p) => !five.includes(p)));
    fill("c", r);
    const d = (k) => (r[k] == null || team[k] == null ? null : r[k] - team[k]);
    q(".d-fga").innerHTML = mixDelta(d("fga2"));
    q(".d-fgm").innerHTML = mixDelta(d("fgm2"));
    q(".d-p2").textContent = signed(d("p2"));
    q(".d-p3").textContent = signed(d("p3"));
    q(".d-fg").textContent = signed(d("fg"));
    const fga = r.a2 + r.a3;
    q(".combo-sample").innerHTML = fga
      ? "<b>" + Math.round(r.secs / 60) + "</b> minutes · <b>" + fga + "</b> team FGA" +
        (fga < SMALL_FGA ? ' · <span class="warn">small sample: treat as noise</span>' : "")
      : '<span class="warn">This combination never happened in these games.</span>';
  }

  root.querySelectorAll(".combo-player").forEach((row) => {
    row.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      const st = b.dataset.state, pid = row.dataset.pid;
      if (st === "any") picks.delete(pid);
      else if (picks.has(pid) || picks.size < MAX) picks.set(pid, st);
      render();
    }));
  });
  q(".combo-clear").addEventListener("click", () => { picks.clear(); render(); });
  q(".combo-search").addEventListener("input", (e) => {
    const s = e.target.value.trim().toLowerCase();
    root.querySelectorAll(".combo-player").forEach((row) => { row.hidden = !!s && !row.dataset.search.includes(s); });
  });

  // Restore picks from the link (#on=1,2&off=3)
  const h = new URLSearchParams(location.hash.slice(1));
  ["on", "off"].forEach((st) => (h.get(st) || "").split(",").filter(Boolean).forEach((p) => {
    if (picks.size < MAX && q('.combo-player[data-pid="' + p + '"]')) picks.set(p, st);
  }));
  render();
  if (picks.size) document.getElementById("combine").scrollIntoView();
})();
