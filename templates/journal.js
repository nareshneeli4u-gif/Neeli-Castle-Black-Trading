const KEY = "msd-journal";
const load = () => { try { return JSON.parse(store(KEY) || "[]"); } catch (e) { return []; } };
let J = load();
const save = () => store(KEY, JSON.stringify(J));
const today = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10);
const MIST = [["", "— choose —"], ["good", "Good loss: followed every rule"], ["notaplus", "Not an A+ setup"], ["market", "Traded in a weak market"],
  ["chased", "Chased: bought too far above the buy price"], ["tight", "Stop too tight"], ["moved", "Moved or ignored the stop"],
  ["big", "Position too big"], ["panic", "Sold in panic / too early"], ["sector", "Weak sector"], ["other", "Other"]];
const MN = Object.fromEntries(MIST);
const XR = ["Stop hit", "Momentum lost (closed below 21 EMA)", "Target hit", "Sold part / trailed", "Sold early", "Other"];
const COST = (e, x, q) => e * q * 0.00119 + x * q * 0.001035 + 15.93;      // rough brokerage + taxes, as in the backtest
const R = t => (t.exit - t.entry) / (t.entry - t.stop);
const PNL = t => (t.exit - t.entry) * t.qty - COST(t.entry, t.exit, t.qty);
const fresh = id => { const o = $(id), n = o.cloneNode(false); o.replaceWith(n); return n; };
// System / account filter (old trades saved before these fields existed have none: they show under "All" only)
const JF = {sys: store("msd-jsys") || "", acct: store("msd-jacct") || ""};
const inView = t => (!JF.sys || t.system === JF.sys) && (!JF.acct || t.acct === JF.acct);
const closed = () => J.filter(t => t.exit != null && t.exit !== "" && inView(t));

// ---------- add form
const F = $("f");
F.date.value = today();
try {
  const h = JSON.parse(sessionStorage.getItem("msd-j") || "null");
  if (h) {
    F.sym.value = h.sym; F.entry.value = h.entry; F.stop.value = h.stop; F.qty.value = h.qty || ""; F.mode.value = h.mode || ""; F.sector.value = h.sector || "";
    const fromFz = h.system === "Frozen";
    F.system.value = h.system || "A+";                       // came from an A+ card unless the Frozen page said otherwise
    if (h.acct) F.acct.value = h.acct;
    F.aplus.value = fromFz ? "na" : "yes";
    if (fromFz && ![...F.setup.options].some(o => o.value === h.setup)) F.setup.insertAdjacentHTML("afterbegin", `<option>${esc(h.setup)}</option>`);
    if ([...F.setup.options].some(o => o.value === h.setup)) F.setup.value = h.setup;
    sessionStorage.removeItem("msd-j"); $("fmsg").textContent = fromFz ? "Filled from the Frozen page as Frozen · Paper. Check the numbers, then save." : "Filled from the A+ list as A+. Pick Paper or Live, check the numbers, then save.";
  }
} catch (e) {}
function riskLine() {
  const e = +F.entry.value, s = +F.stop.value, q = +F.qty.value;
  if (!(e > s && s > 0 && q > 0)) { $("riskline").textContent = `Your rules: risk 0.5–1% of ₹${Math.round(ACC.cap).toLocaleString("en-IN")} per trade, position 10–25% of capital, total open risk under 5%.`; return; }
  const rk = (e - s) * q, rp = rk / ACC.cap * 100, pp = e * q / ACC.cap * 100;
  const bad = [];
  if (rp > 1.05) bad.push(`risk ${rp.toFixed(2)}% is over your 1% limit`);
  if (pp > 25.5) bad.push(`position ${pp.toFixed(0)}% is over 25%`);
  const o = openRisk(); if (o.pct + rp > 5.05) bad.push(`open trades would risk ${(o.pct + rp).toFixed(1)}% in total, over your 5% limit`);
  if (pp < 9.5) bad.push(`position ${pp.toFixed(0)}% is under 10%`);
  $("riskline").innerHTML = `Money at risk <b>${inr(rk)}</b> (${rp.toFixed(2)}% of capital) · position <b>${inr(e * q)}</b> (${pp.toFixed(0)}% of capital)` +
    (bad.length ? ` · <span class="warn">⚠ ${esc(bad.join("; "))}</span>` : ` · <span class="ok">within your rules ✓</span>`);
}
["entry", "stop", "qty"].forEach(n => F[n].addEventListener("input", riskLine)); riskLine();
F.addEventListener("submit", ev => {
  ev.preventDefault();
  const t = {id: F.id.value || String(Date.now()), date: F.date.value, sym: F.sym.value.trim().toUpperCase(), setup: F.setup.value, aplus: F.aplus.value,
    system: F.system.value, acct: F.acct.value, mode: F.mode.value, entry: +F.entry.value, stop: +F.stop.value, qty: Math.round(+F.qty.value), why: F.why.value.trim(), sector: F.sector.value};
  if (!(t.entry > t.stop)) { toast("The stop must be below the buy price"); return; }
  const i = J.findIndex(x => x.id === t.id);
  if (i >= 0) J[i] = {...J[i], ...t}; else J.push(t);
  save(); F.reset(); F.date.value = today(); F.id.value = ""; riskLine();
  $("fmsg").textContent = "Saved ✓"; setTimeout(() => $("fmsg").textContent = "", 2000);
  drawAll();
});

// ---------- open trades with a close form
function drawOpen() {
  const O = J.filter(t => (t.exit == null || t.exit === "") && inView(t));
  $("openn").textContent = O.length;
  $("opens").innerHTML = O.length ? O.map(t => `<div class="jo" data-id="${t.id}">
      <div><b><a href="${tvUrl(t.sym)}" target="_blank" rel="noopener">${esc(t.sym)}</a></b> <span class="tag">${esc(t.setup)}</span> ${t.aplus === "no" ? '<span class="tag k-out">not A+</span>' : ""}${t.system ? ` <span class="tag">${esc(t.system)}</span>` : ""}${t.acct ? ` <span class="tag ${t.acct === "Live" ? "k-breakout" : ""}">${esc(t.acct)}</span>` : ""}
      <div class="fine" style="margin:2px 0 0">Bought ${esc(t.date)} · ${t.qty} @ ₹${n2(t.entry)} · stop ₹${n2(t.stop)} · risk ${inr((t.entry - t.stop) * t.qty)}</div></div>
      <div class="jx"><input type="number" step="any" placeholder="Sold at ₹" class="xp"><input type="date" class="xd" value="${today()}">
      <select class="xr">${XR.map(r => `<option>${r}</option>`).join("")}</select>
      <button class="pill sm" type="button" data-close>Close trade</button><button class="pill sm" type="button" data-edit>Edit</button><button class="pill sm" type="button" data-del>Delete</button></div></div>`).join("")
    : '<p class="empty">No open trades.</p>';
}
$("opens").addEventListener("click", e => {
  const row = e.target.closest(".jo"); if (!row) return;
  const t = J.find(x => x.id === row.dataset.id); if (!t) return;
  if (e.target.closest("[data-close]")) {
    const x = +row.querySelector(".xp").value; if (!(x > 0)) { toast("Enter the price you sold at"); return; }
    t.exit = x; t.xdate = row.querySelector(".xd").value; t.xreason = row.querySelector(".xr").value;
    save(); drawAll(); toast(`Closed: ${R(t) >= 0 ? "+" : ""}${R(t).toFixed(2)}R`);
  } else if (e.target.closest("[data-edit]")) {
    ["id", "date", "sym", "setup", "aplus", "system", "acct", "mode", "entry", "stop", "qty", "why", "sector"].forEach(k => { if (F[k]) F[k].value = t[k] ?? ""; });
    riskLine(); location.hash = "#new";
  } else if (e.target.closest("[data-del]")) {
    if (confirm(`Delete ${t.sym} from the journal?`)) { J = J.filter(x => x.id !== t.id); save(); drawAll(); }
  }
});

// ---------- weekend review
let days = 7;
$("rng").addEventListener("click", e => { const b = e.target.closest("[data-d]"); if (!b) return; days = +b.dataset.d;
  $("rng").querySelectorAll("[data-d]").forEach(x => x.setAttribute("aria-pressed", x === b)); drawReview(); });
function drawReview() {
  const from = new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
  const C = closed().filter(t => (t.xdate || t.date) >= from);
  const L = C.filter(t => R(t) < 0);
  const counts = {}; L.forEach(t => { if (t.mistake) counts[t.mistake] = (counts[t.mistake] || 0) + 1; });
  const top = Object.entries(counts).filter(([k]) => k !== "good").sort((a, b) => b[1] - a[1])[0];
  const net = C.reduce((s, t) => s + PNL(t), 0);
  const broke = C.filter(t => t.aplus === "no" || t.mode === "cash").length;
  $("rk").innerHTML = `<div class="kpi"><b>${C.length}</b><span>trades closed</span></div>
    <div class="kpi"><b>${L.length}</b><span>losses to review</span></div>
    <div class="kpi"><b class="${cls(net)}">${inr(net)}</b><span>result after approx. charges</span></div>
    <div class="kpi"><b>${broke}</b><span>trades that broke a rule (not A+ or weak market)</span></div>
    <div class="kpi"><b style="font-size:20px">${top ? esc(MN[top[0]]) : L.length ? "—" : "No losses 🎉"}</b><span>${top ? `most common mistake (${top[1]}×)` : "most common mistake"}</span></div>`;
  $("losses").innerHTML = L.length ? L.map(t => `<div class="jl" data-id="${t.id}">
      <div class="jlh"><b>${esc(t.sym)}</b> <span class="tag">${esc(t.setup)}</span> <span class="dn">${R(t).toFixed(2)}R · ${inr(PNL(t))}</span>
      <span class="fine" style="margin:0">${esc(t.date)} → ${esc(t.xdate || "")} · ${esc(t.xreason || "")}</span></div>
      ${t.why ? `<div class="fine" style="margin:2px 0 6px">Why I took it: ${esc(t.why)}</div>` : ""}
      <div class="jx"><label>What happened?<select class="mk">${MIST.map(([k, v]) => `<option value="${k}"${t.mistake === k ? " selected" : ""}>${v}</option>`).join("")}</select></label>
      <label style="flex:1">Lesson<input class="ls" value="${esc(t.lesson || "")}" placeholder="What will I do differently?"></label></div></div>`).join("")
    : '<p class="empty">No losing trades in this period.</p>';
}
$("losses").addEventListener("change", e => {
  const row = e.target.closest(".jl"); if (!row) return; const t = J.find(x => x.id === row.dataset.id); if (!t) return;
  t.mistake = row.querySelector(".mk").value; t.lesson = row.querySelector(".ls").value; save(); drawReview(); toast("Saved");
});

// ---------- numbers
function drawStats() {
  const C = closed(), n = C.length;
  const rs = C.map(R), W = rs.filter(r => r > 0), Ls = rs.filter(r => r <= 0);
  const avg = a => a.length ? a.reduce((s, x) => s + x, 0) / a.length : null;
  let streak = 0, cur = 0;
  C.slice().sort((a, b) => (a.xdate || a.date) < (b.xdate || b.date) ? -1 : 1).forEach(t => { if (R(t) <= 0) { cur++; streak = Math.max(streak, cur); } else cur = 0; });
  const ex = avg(rs), tot = C.reduce((s, t) => s + PNL(t), 0);
  const brk = C.filter(t => t.aplus === "no" || t.mode === "cash"), brkP = brk.reduce((s, t) => s + PNL(t), 0);
  const f2 = x => x == null ? "–" : (x > 0 ? "+" : "") + x.toFixed(2) + "R";
  $("sk").innerHTML = `<div class="kpi"><b>${n}</b><span>closed trades</span></div>
    <div class="kpi"><b>${n ? Math.round(W.length / n * 100) + "%" : "–"}</b><span>winners</span></div>
    <div class="kpi"><b class="up">${f2(avg(W))}</b><span>average win</span></div>
    <div class="kpi"><b class="dn">${f2(avg(Ls))}</b><span>average loss</span></div>
    <div class="kpi"><b class="${cls(ex)}">${f2(ex)}</b><span>expectancy (average R per trade)${n && n < 30 ? " · too few trades to trust yet" : ""}</span></div>
    <div class="kpi"><b class="${cls(tot)}">${inr(tot)}</b><span>total after approx. charges</span></div>
    <div class="kpi"><b>${streak}</b><span>longest losing streak</span></div>
    <div class="kpi"><b class="${cls(brkP)}">${inr(brkP)}</b><span>from ${brk.length} rule-breaking trades</span></div>`;
  const by = {};
  C.forEach(t => { const b = by[t.setup] = by[t.setup] || {setup: t.setup, n: 0, w: 0, r: 0, p: 0}; b.n++; if (R(t) > 0) b.w++; b.r += R(t); b.p += PNL(t); });
  table(fresh("bysetup"), [
    {k: "setup", t: "Setup", cl: () => "nm"}, {k: "n", t: "Trades", r: 1},
    {k: "win", t: "Winners", r: 1, f: r => r.win + "%"}, {k: "avg", t: "Avg R", r: 1, f: r => `<span class="${cls(r.avg)}">${f2(r.avg)}</span>`},
    {k: "p", t: "Total ₹", r: 1, f: r => `<span class="${cls(r.p)}">${inr(r.p)}</span>`},
  ], Object.values(by).map(b => ({...b, win: Math.round(b.w / b.n * 100), avg: b.r / b.n})), "avg");
}

// ---------- all trades + backup
const COLS = ["id", "date", "sym", "setup", "aplus", "system", "acct", "mode", "entry", "stop", "qty", "why", "sector", "exit", "xdate", "xreason", "mistake", "lesson"];
function drawAllT() {
  $("alln").textContent = J.filter(inView).length + (J.filter(inView).length < J.length ? ` of ${J.length}` : "");
  table(fresh("tt"), [
    {k: "date", t: "Date"}, {k: "sym", t: "Stock", cl: () => "nm"}, {k: "system", t: "System", f: r => esc(r.system || "–")}, {k: "acct", t: "Account", f: r => esc(r.acct || "–")}, {k: "setup", t: "Setup"},
    {k: "entry", t: "Buy", r: 1, f: r => n2(r.entry)}, {k: "stop", t: "Stop", r: 1, f: r => n2(r.stop)}, {k: "qty", t: "Qty", r: 1},
    {k: "exit", t: "Sold", r: 1, f: r => r.exit ? n2(r.exit) : "open"},
    {k: "rr", t: "R", r: 1, f: r => r.rr == null ? "–" : `<span class="${cls(r.rr)}">${r.rr.toFixed(2)}</span>`},
    {k: "pp", t: "₹ result", r: 1, f: r => r.pp == null ? "–" : `<span class="${cls(r.pp)}">${inr(r.pp)}</span>`},
    {k: "mistake", t: "Review", f: r => r.mistake ? esc(MN[r.mistake] || "") : ""},
  ], J.filter(inView).map(t => ({...t, rr: t.exit ? R(t) : null, pp: t.exit ? PNL(t) : null})), "date");
}
const csvq = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
$("exp").addEventListener("click", () => {
  const txt = [COLS.join(","), ...J.map(t => COLS.map(k => csvq(t[k])).join(","))].join("\n")
    + "\n#process," + csvq(JSON.stringify(PR));
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([txt], {type: "text/csv"})); a.download = `trade-journal-${today()}.csv`; a.click();
  store("msd-lastbk", String(Date.now())); drawBackup();
});
function drawBackup() {
  const t = +(store("msd-lastbk") || 0), d = t ? Math.floor((Date.now() - t) / 864e5) : null;
  $("lastbk").innerHTML = d == null ? '<span class="warn" style="padding:0 4px">Last backup: never</span>'
    : `Last backup: ${d === 0 ? "today" : d === 1 ? "1 day ago" : d + " days ago"}${d >= 7 ? ' <span class="warn" style="padding:0 4px">time for a new one</span>' : ""}`;
}
drawBackup();
// system / account filter buttons
[["jsys", "sys", "msd-jsys"], ["jacct", "acct", "msd-jacct"]].forEach(([id, k, key]) => {
  $(id).querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.v === JF[k]));
  $(id).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; JF[k] = b.dataset.v; store(key, JF[k]);
    $(id).querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); drawAll(); });
});
function parseCSV(txt) {
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < txt.length; i++) { const ch = txt[i];
    if (q) { if (ch === '"' && txt[i + 1] === '"') { f += '"'; i++; } else if (ch === '"') q = false; else f += ch; }
    else if (ch === '"') q = true; else if (ch === ",") { row.push(f); f = ""; } else if (ch === "\n" || ch === "\r") { if (ch === "\r" && txt[i + 1] === "\n") i++; row.push(f); rows.push(row); row = []; f = ""; } else f += ch; }
  if (f || row.length) { row.push(f); rows.push(row); }
  return rows;
}
$("imp").addEventListener("change", async e => {
  const file = e.target.files[0]; if (!file) return;
  const raw = await file.text();
  const pm = raw.match(/\n#process,(.*)$/s);
  if (pm) { try { const got = JSON.parse(parseCSV(pm[1])[0][0]); PR = {...got, ...PR}; store(PKEY, JSON.stringify(PR)); } catch (x) {} }
  const rows = parseCSV(pm ? raw.slice(0, pm.index) : raw); const head = rows.shift() || [];
  const num = new Set(["entry", "stop", "qty", "exit"]);
  const got = rows.filter(r => r.length > 3).map(r => Object.fromEntries(head.map((k, i) => [k, num.has(k) ? (r[i] === "" ? "" : +r[i]) : r[i]])));
  const ids = new Set(J.map(t => t.id)); let add = 0;
  got.forEach(t => { if (t.id && !ids.has(t.id)) { J.push(t); add++; } });
  save(); drawAll(); toast(`Restored ${add} trade${add === 1 ? "" : "s"}`); e.target.value = "";
});

// ---------- daily process check
const PKEY = "msd-process";
const PQ = [["planned", "Did I take only planned setups?"], ["stops", "Did I respect my stops (never moved them down)?"],
  ["nochase", "Did I avoid chasing?"], ["logged", "Did I record my trades and mistakes honestly?"]];
const loadP = () => { try { return JSON.parse(store(PKEY) || "{}"); } catch (e) { return {}; } };
let PR = loadP();
$("pdate").value = today();
function drawProcess() {
  const d = $("pdate").value || today(), rec = PR[d] || {};
  $("pq").innerHTML = PQ.map(([k, q]) => `<div class="pqr"><span>${esc(q)}</span><div class="tabs">${["yes", "no"].map(a =>
    `<button class="pill sm ${a}" type="button" data-q="${k}" data-a="${a}" aria-pressed="${rec[k] === a}">${a === "yes" ? "Yes" : "No"}</button>`).join("")}</div></div>`).join("");
  $("pnote").value = rec.note || "";
  // last 7 and 30 days
  const days = Object.keys(PR).filter(k => PQ.some(([q]) => PR[k][q])).sort();
  const score = k => { const r = PR[k]; const ans = PQ.filter(([q]) => r[q]); return ans.length ? ans.filter(([q]) => r[q] === "yes").length / ans.length * 100 : null; };
  const since = n => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
  const avg = ks => { const v = ks.map(score).filter(x => x != null); return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null; };
  const w = days.filter(k => k >= since(7)), m = days.filter(k => k >= since(30));
  let streak = 0; for (let i = days.length - 1; i >= 0 && score(days[i]) === 100; i--) streak++;
  const wk = closed().filter(t => (t.xdate || t.date) >= since(7)), wp = wk.reduce((s_, t) => s_ + PNL(t), 0);
  const worst = PQ.map(([q, t]) => [t, m.filter(k => PR[k][q] === "no").length]).sort((a, b) => b[1] - a[1])[0];
  $("pk").innerHTML = `<div class="kpi"><b>${avg(w) ?? "–"}${avg(w) != null ? "%" : ""}</b><span>process score, last 7 days</span></div>
    <div class="kpi"><b>${avg(m) ?? "–"}${avg(m) != null ? "%" : ""}</b><span>last 30 days</span></div>
    <div class="kpi"><b>${streak}</b><span>perfect days in a row</span></div>
    <div class="kpi"><b class="${cls(wp)}">${inr(wp)}</b><span>result this week, for comparison</span></div>
    <div class="kpi"><b style="font-size:16px">${worst && worst[1] ? esc(worst[0]) : "–"}</b><span>${worst && worst[1] ? `answered "No" ${worst[1]}× this month: fix this first` : "weakest habit"}</span></div>`;
  const last = days.slice(-30);
  $("pbars").innerHTML = last.length ? last.map(k => { const v = score(k); return `<i title="${k}: ${Math.round(v)}%" style="height:${Math.max(6, v)}%" class="${v === 100 ? "g" : v >= 75 ? "y" : "r"}"></i>`; }).join("")
    : '<p class="empty">Your daily scores will show here as bars.</p>';
}
$("pq").addEventListener("click", e => {
  const b = e.target.closest("[data-q]"); if (!b) return;
  const d = $("pdate").value || today(); PR[d] = PR[d] || {}; PR[d][b.dataset.q] = b.dataset.a; store(PKEY, JSON.stringify(PR)); drawProcess();
});
$("pnote").addEventListener("change", () => { const d = $("pdate").value || today(); PR[d] = PR[d] || {}; PR[d].note = $("pnote").value; store(PKEY, JSON.stringify(PR)); });
$("pdate").addEventListener("change", drawProcess);

function drawAll() { drawOpen(); drawProcess(); drawReview(); drawStats(); drawAllT(); }
drawAll();
