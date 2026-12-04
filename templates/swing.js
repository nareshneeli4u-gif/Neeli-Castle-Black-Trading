$("verdict").innerHTML = verdictHTML(D.verdict);
const KINDS = {breakout: "Breakout", ready: "Near pivot", pullback: "Pullback"};
const SW = D.swing || [];
const F = {kind: "all", top: false, nowide: false, sort: "score", q: ""};
$("cap").value = ACC.cap; $("risk").value = ACC.risk;
const saveAcc = () => { store("msd-acct", JSON.stringify(ACC)); draw(); if (typeof calc === "function") { $("c_cap").value = ACC.cap; $("c_risk").value = ACC.risk; calc(); } };
$("cap").addEventListener("input", e => { const v = parseFloat(e.target.value.replace(/[₹,\s]/g, "")); if (v > 0) { ACC.cap = v; saveAcc(); } });
$("risk").addEventListener("input", e => { const v = parseFloat(e.target.value); if (v > 0 && v <= 10) { ACC.risk = v; saveAcc(); } });

const counts = {all: SW.length}; SW.forEach(s => counts[s.kind] = (counts[s.kind] || 0) + 1);
$("kinds").innerHTML = [["all", "All"], ...Object.entries(KINDS)].map(([k, t]) => `<button class="pill sm" type="button" data-k="${k}" aria-pressed="${k === "all"}">${t} <small>${counts[k] || 0}</small></button>`).join("");
$("kinds").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.kind = b.dataset.k; $("kinds").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
const flip = (id, k) => $(id).addEventListener("click", e => { F[k] = !F[k]; e.currentTarget.setAttribute("aria-pressed", String(F[k])); draw(); });
flip("toponly", "top"); flip("nowide", "nowide");
$("sort").addEventListener("change", e => { F.sort = e.target.value; draw(); });
$("q").addEventListener("input", e => { F.q = e.target.value.trim().toLowerCase(); draw(); });

function card(s, i) {
  const p = s.plan, q = qtyFor(p);
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(s.sym)}" target="_blank" rel="noopener">${esc(s.sym)}</a> ${rsb(s.rs)}</h3>
      <div class="sub">${esc(s.name || "")}${s.name ? " · " : ""}${esc(s.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px"><span class="tag k-${s.kind}">${KINDS[s.kind]}</span>${s.top ? '<span class="tag top">Top 7 sector</span>' : ""}${s.contract ? '<span class="tag">Contracting</span>' : ""}${s.ppv15 >= 2 ? `<span class="tag">${s.ppv15} pocket pivots</span>` : ""}</div></div>
      <div class="score" title="Setup score out of 100">${s.score}<small>score</small></div></div>
    <p class="why">${esc(s.why)}</p>
    <div class="fig" data-sym="${esc(s.sym)}" data-entry="${p.entry}" data-stop="${p.stop}"></div>${chartLegend}
    <div class="plan">
      <div><span>Buy above</span><b>₹${n2(p.entry)}</b></div><div><span>Stop loss</span><b>₹${n2(p.stop)}</b></div><div><span>Risk</span><b>${p.risk}%</b></div>
      <div><span>Quantity</span><b>${q == null ? "–" : q.toLocaleString("en-IN")}</b></div><div><span>Target 2R</span><b>₹${n2(p.t2)}</b></div><div><span>Target 3R</span><b>₹${n2(p.t3)}</b></div>
    </div>
    ${p.wide ? `<span class="warn">Wide stop (${p.risk}%). Wait for a tighter entry or use a smaller size.</span>` : ""}
    ${facts(s)}
    <div class="acts" style="margin:0"><a class="pill sm" href="${tvUrl(s.sym)}" target="_blank" rel="noopener">Open chart</a><button class="pill sm" type="button" data-size="${i}">Size this trade</button><button class="pill sm" type="button" data-plan="${i}">Copy plan</button></div>
  </article>`;
}
let shown = [];
function draw() {
  shown = SW.filter(s => (F.kind === "all" || s.kind === F.kind) && (!F.top || s.top) && (!F.nowide || !s.plan.wide)
    && (!F.q || s.sym.toLowerCase().includes(F.q) || s.sector.toLowerCase().includes(F.q) || (s.name || "").toLowerCase().includes(F.q)));
  const key = {score: s => -s.score, rs: s => -(s.rs || 0), rng10: s => s.rng10 ?? 99, risk: s => s.plan.risk ?? 99}[F.sort];
  shown.sort((a, b) => key(a) - key(b));
  $("cnt").textContent = shown.length === SW.length ? SW.length : `${shown.length} of ${SW.length}`;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : '<p class="empty">No setup matches these filters today. On weak days there may be none, and that is a useful signal too.</p>';
  watchCharts($("cards"));
}
$("cards").addEventListener("click", e => {
  const z = e.target.closest("[data-size]");
  if (z) { const s = shown[+z.dataset.size]; calcFill(s.sym, s.plan.entry, s.plan.stop); $("size").scrollIntoView({behavior: "smooth", block: "start"}); return; }
  const b = e.target.closest("[data-plan]"); if (!b) return;
  const s = shown[+b.dataset.plan], p = s.plan, q = qtyFor(p);
  copyText(`${s.sym} · ${KINDS[s.kind]}\nBUY above ₹${n2(p.entry)}${q ? " · Qty " + q : ""}\nSL ₹${n2(p.stop)} (${p.risk}%)\nTargets 2R ₹${n2(p.t2)} · 3R ₹${n2(p.t3)}`, "Plan copied");
});
$("copyall").addEventListener("click", () => copyText(shown.map(s => "NSE:" + s.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
try { const q0 = sessionStorage.getItem("msd-q"); if (q0) { sessionStorage.removeItem("msd-q"); $("q").value = q0; F.q = q0.toLowerCase(); setTimeout(() => $("setups").scrollIntoView({block: "start"}), 50); } } catch (e) {}
draw();

// Stage 2 table
const ST = D.stage2 || [];
$("st2n").textContent = ST.length;
let st2top = false, st2q = "";
const pc = (k, t) => ({k, t, r: 1, f: r => pct(r[k]), cl: r => cls(r[k])});
const cols = [
  {k: "sym", t: "Stock", f: r => `<a href="${tvUrl(r.sym)}" target="_blank" rel="noopener"><b>${esc(r.sym)}</b></a>${r.top ? ' <span class="tag top">Top 7</span>' : ""}`},
  {k: "sector", t: "Sector"}, {k: "rs", t: "RS", r: 1, f: r => rsb(r.rs)}, {k: "score", t: "Score", r: 1},
  pc("chg", "1D"), pc("r5", "1W"), pc("r21", "1M"), pc("from_high", "From high"),
  {k: "below", t: "To pivot", r: 1, f: r => r.below == null ? "–" : r.below <= 0 ? "above" : r.below.toFixed(1) + "%"},
  {k: "rng10", t: "10d range", r: 1, f: r => r.rng10 == null ? "–" : r.rng10.toFixed(1) + "%"},
  {k: "vdry", t: "Vol vs avg", r: 1, f: r => r.vdry == null ? "–" : r.vdry.toFixed(2) + "×"},
  {k: "r2", t: "Straight", r: 1, f: r => r.r2 == null ? "–" : r.r2.toFixed(2)}, {k: "turn", t: "₹ Cr/day", r: 1}
];
function drawSt2() {
  const data = ST.filter(r => (!st2top || r.top) && (!st2q || r.sym.toLowerCase().includes(st2q) || r.sector.toLowerCase().includes(st2q)));
  const old = $("st2tab"), el = old.cloneNode(false); old.replaceWith(el);
  table(el, cols, data, "rs");
}
$("q2").addEventListener("input", e => { st2q = e.target.value.trim().toLowerCase(); drawSt2(); });
$("top2").addEventListener("click", e => { st2top = !st2top; e.currentTarget.setAttribute("aria-pressed", String(st2top)); drawSt2(); });
drawSt2();

// position size calculator
const C = (() => { try { return Object.assign({sym: "", entry: null, stop: null, max: 25}, JSON.parse(store("msd-calc") || "{}")); } catch (e) { return {sym: "", entry: null, stop: null, max: 25}; } })();
const num = v => { const t = String(v == null ? "" : v).replace(/[₹,\s]/g, ""); if (t === "") return null; const x = parseFloat(t); return isFinite(x) ? x : null; };
const setv = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v == null ? "" : v; };
function calc() {
  store("msd-calc", JSON.stringify(C));
  const e = C.entry, sl = C.stop, cap = ACC.cap;
  setv("c_slp", e > 0 && sl > 0 ? (Math.abs(e - sl) / e * 100).toFixed(2) : "");
  $("c_symo").textContent = (C.sym || "").toUpperCase();
  const out = (q, amt, pc, rk, msg, warn) => { $("c_qty").textContent = q; $("c_amt").textContent = amt; $("c_pct").textContent = pc; $("c_rsk").textContent = rk; $("c_msg").textContent = msg; $("c_msg").style.color = warn ? "var(--dn)" : ""; };
  if (!(e > 0) || !(sl > 0) || sl === e) { out("–", "–", "–", "–", !(e > 0) ? "Enter your entry price." : "Enter a stop loss below the entry (₹ or %).", false); $("c_tb").innerHTML = ""; $("c_copy").disabled = true; return; }
  const per = Math.abs(e - sl), long = sl < e;
  $("c_lab").textContent = long ? "Buy quantity" : "Sell (short) quantity";
  let q = Math.floor(cap * ACC.risk / 100 / per + 1e-9), capped = false;
  if (C.max > 0) { const m = Math.floor(cap * C.max / 100 / e + 1e-9); if (m < q) { q = m; capped = true; } }
  const msg = q === 0 ? "Your risk is smaller than the risk on one share. Raise the risk or tighten the stop." : capped ? `Capped at ${C.max}% of capital, so you risk less than planned.` : `1R = ₹${n2(per)} per share.`;
  out(q.toLocaleString("en-IN"), inr(q * e), (q * e / cap * 100).toFixed(1) + "%", inr(q * per) + " (" + (q * per / cap * 100).toFixed(2) + "%)", msg, q === 0 || capped);
  $("c_tb").innerHTML = [1, 2, 3, 4, 5].map(k => { const p = e + (long ? 1 : -1) * k * per; return `<tr><td><b>${k}R</b></td><td class="r">${p > 0 ? "₹" + n2(p) : "–"}</td><td class="r">${(long ? "+" : "−") + (k * per / e * 100).toFixed(1)}%</td><td class="r">${inr(q * k * per)}</td></tr>`; }).join("");
  $("c_copy").disabled = !q;
}
function calcFill(sym, entry, stop) { C.sym = sym; C.entry = entry; C.stop = stop; ["c_sym", "c_entry", "c_stop"].forEach(id => $(id).value = ""); setv("c_sym", sym); setv("c_entry", entry); setv("c_stop", stop); calc(); }
$("c_cap").value = ACC.cap; $("c_risk").value = ACC.risk; $("c_max").value = C.max; $("c_sym").value = C.sym || ""; $("c_entry").value = C.entry ?? ""; $("c_stop").value = C.stop ?? "";
$("c_chips").innerHTML += [0.25, 0.5, 1, 1.5].map(v => `<button class="pill sm" type="button" data-r="${v}">${v}%</button>`).join("");
const paintChips = () => $("c_chips").querySelectorAll("[data-r]").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.r === ACC.risk)));
$("c_chips").addEventListener("click", e => { const b = e.target.closest("[data-r]"); if (!b) return; ACC.risk = +b.dataset.r; $("risk").value = ACC.risk; $("c_risk").value = ACC.risk; paintChips(); saveAcc(); });
$("c_sym").addEventListener("input", e => { C.sym = e.target.value.trim(); calc(); });
$("c_entry").addEventListener("input", e => { C.entry = num(e.target.value); calc(); });
$("c_stop").addEventListener("input", e => { C.stop = num(e.target.value); calc(); });
$("c_slp").addEventListener("input", e => { const p = num(e.target.value); if (C.entry > 0 && p > 0 && p < 100) { C.stop = Math.round(C.entry * (1 - p / 100) * 100) / 100; $("c_stop").value = C.stop; } calc(); });
$("c_max").addEventListener("input", e => { C.max = num(e.target.value); calc(); });
$("c_cap").addEventListener("input", e => { const v = num(e.target.value); if (v > 0) { ACC.cap = v; $("cap").value = v; store("msd-acct", JSON.stringify(ACC)); draw(); calc(); } });
$("c_risk").addEventListener("input", e => { const v = num(e.target.value); if (v > 0 && v <= 10) { ACC.risk = v; $("risk").value = v; paintChips(); store("msd-acct", JSON.stringify(ACC)); draw(); calc(); } });
$("c_clear").addEventListener("click", () => { C.sym = ""; C.entry = null; C.stop = null; ["c_sym", "c_entry", "c_stop", "c_slp"].forEach(id => $(id).value = ""); calc(); $("c_entry").focus(); });
$("c_copy").addEventListener("click", () => {
  const e = C.entry, sl = C.stop, per = Math.abs(e - sl), q = +$("c_qty").textContent.replace(/,/g, "");
  copyText(`${C.sym ? C.sym.toUpperCase() + " · " : ""}${sl < e ? "BUY" : "SELL"} ${q} @ ₹${n2(e)}\nSL ₹${n2(sl)} (${(per / e * 100).toFixed(2)}%)\nAmount ${inr(q * e)} · Risk ${inr(q * per)}`, "Order copied");
});
paintChips(); calc();
try { const z = JSON.parse(sessionStorage.getItem("msd-size") || "null"); if (z) { sessionStorage.removeItem("msd-size"); calcFill(z.sym, z.entry, z.stop); } } catch (e) {}
if (location.hash === "#size") setTimeout(() => $("size").scrollIntoView({block: "start"}), 50);
