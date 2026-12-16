let PROF = null, BARS = null, SCNAMES = {}, sym = "", tf = "d6";
const QN2 = {leading: "Leading", improving: "Improving", weakening: "Weakening", lagging: "Lagging"};
const CHK = {stage2: "Stage 2 uptrend", rs: "RS 80 or more", focus: "In a hot industry or theme", ext: "Not extended (≤10% over 21 EMA)",
  high: "Within 15% of 52-week high", tight: "Tight last 10 days (≤12%)", sellers: "No heavy selling", chase: "Not a chase",
  liq: "Liquid (₹10 Cr+/day)", smooth: "Smooth trend", dow: "Higher highs & higher lows (Dow)"};

async function loadAll() {
  const get = async u => { const r = await fetch(u, {cache: "no-cache"}); if (!r.ok) throw new Error(u); return r.json(); };
  try {
    const [p, b, i] = await Promise.all([get("data/stocks.json"), get("data/bars.json"), loadIndex()]);
    PROF = p; BARS = b; (i.scans || []).forEach(s => SCNAMES[s.id] = s.name);
  } catch (e) {
    $("head").innerHTML = `<p class="empty">Could not load the stock data (${esc(e.message)}). Open this page from your website link, not from a saved file.</p>`;
  }
}

function ema(arr, n, seed) {
  const k = 2 / (n + 1); let e = seed ?? null;
  return arr.map(x => { if (x == null) return e; e = e == null ? x : x * k + e * (1 - k); return e; });
}
function weekly(b) {
  // daily -> weekly candles (weeks end on Friday; dates look like "08 Dec 26")
  const out = {o: [], h: [], l: [], c: [], v: [], d: []}; let key = null;
  b.d.forEach((ds, i) => {
    const dt = new Date(ds.replace(/(\d+) (\w+) (\d+)/, "$2 $1, 20$3"));
    const mon = new Date(dt); mon.setDate(dt.getDate() - ((dt.getDay() + 6) % 7));
    const k = mon.toDateString();
    if (b.c[i] == null) return;
    if (k !== key) { key = k; out.o.push(b.o[i]); out.h.push(b.h[i]); out.l.push(b.l[i]); out.c.push(b.c[i]); out.v.push(b.v[i]); out.d.push(ds); }
    else { const j = out.c.length - 1; out.h[j] = Math.max(out.h[j], b.h[i]); out.l[j] = Math.min(out.l[j], b.l[i]); out.c[j] = b.c[i]; out.v[j] += b.v[i]; }
  });
  return out;
}
function drawBig() {
  const raw = BARS && BARS.s[sym]; const el = $("fig");
  if (!raw) { el.innerHTML = '<p class="empty" style="padding:10px">No chart data</p>'; return; }
  const [o, h, l, c, v, s21, s50] = raw, d = BARS.d, e21 = ema(c, 21, s21), e50 = ema(c, 50, s50);
  let ch;
  if (tf === "w") {
    const w = weekly({o, h, l, c, v, d});
    ch = {o: w.o, h: w.h, l: w.l, c: w.c, v: w.v, ma: [["10 wk", "--e10", ema(w.c, 10)], ["30 wk", "--e50", ema(w.c, 30)]], dl: [w.d[0], w.d[w.d.length - 1]]};
    $("leg").innerHTML = legendFor("10-week average", "30-week average");
  } else {
    const n = tf === "d3" ? 63 : c.length, cut = a => a.slice(-n);
    ch = {o: cut(o), h: cut(h), l: cut(l), c: cut(c), v: cut(v), e10: cut(ema(c, 10)), e21: cut(e21), e50: cut(e50), dl: [d[d.length - n] || d[0], d[d.length - 1]]};
    $("leg").innerHTML = chartLegend;
  }
  const P = PROF[sym];
  ch.pv = P.pivot;
  CH[sym] = ch;
  el.dataset.sym = sym;
  if (P.plan) { el.dataset.entry = P.plan.entry; el.dataset.stop = P.plan.stop; } else { delete el.dataset.entry; delete el.dataset.stop; }
  drawChart(el); drawn.add(el);
}

function sizeFor(pl) {
  const r = D.mode === "cash" ? 0 : D.mode === "half" ? Math.min(ACC.risk, 0.5) : ACC.risk, rr = r || 0.5, per = pl.entry - pl.stop;
  if (!(per > 0)) return null;
  let q = Math.floor(ACC.cap * rr / 100 / per), note = "";
  if (q * pl.entry > ACC.cap * MAXPOS) { q = Math.floor(ACC.cap * MAXPOS / pl.entry); note = "capped at 25% of capital"; }
  const pos = q * pl.entry / ACC.cap * 100;
  if (pos < 10) note = "under 10% of capital: stop too wide for your rules";
  return {q, pos, risk: q * per, rr, watch: !r, note};
}

function render() {
  sym = decodeURIComponent(location.hash.slice(1)).toUpperCase();
  const P = PROF && PROF[sym];
  document.title = (sym || "Stock") + " · Castle Black Trading";
  if (!P) {
    $("head").innerHTML = sym ? `<p class="lede">No data for <b>${esc(sym)}</b>. Only liquid NSE stocks (₹${5} Cr+ traded a day, price ₹20+) are tracked. <a href="#" id="s2">Search again</a></p>`
      : `<p class="lede">Search for a stock to see its full page. <a href="#" id="s2">Open search</a></p>`;
    document.getElementById("s2").addEventListener("click", e => { e.preventDefault(); openSearch(); });
    ["chartsec", "verdict", "pretrade", "plansec", "nums", "where", "looksec"].forEach(id => $(id).hidden = true);
    return;
  }
  ["chartsec", "verdict", "pretrade", "nums", "where"].forEach(id => $(id).hidden = false);
  loadLook(false).then(() => { $("lookout").innerHTML = lookBox(sym, true); $("looksec").hidden = false; });
  const g = P.grp || {};
  const stTag = P.ap ? (P.ap[0] === "A+" ? '<span class="tag aplus">A+ today</span>' : '<span class="tag k-out">Near miss</span>') : "";
  $("head").innerHTML = `
    <div class="sthead">
      <div><h2 class="stsym">${esc(sym)} ${rsb(P.rs)}${P.rsd ? ` <small class="${cls(P.rsd)}">${P.rsd > 0 ? "+" : ""}${P.rsd} this week</small>` : ""}</h2>
        <div class="sub">${esc(P.name)}</div>
        <div class="sub">${esc(P.sector)} › <b>${esc(P.group)}</b>${g.rank ? ` (#${g.rank} of ${g.of}${g.q ? ", " + QN2[g.q] : ""}${g.hot ? ", 🔥 hot" : ""})` : ""}</div></div>
      <div class="stpx"><b>₹${n2(P.close)}</b><span class="${cls(P.chg)}">${pct(P.chg)} today</span><div style="margin-top:8px">${watchBtn(sym)}</div></div>
    </div>
    <div class="stchips"><span class="tag ${P.stage2 ? "st2" : ""}">${esc(P.stage)}</span>${stTag}
      ${(P.th || []).map(t => `<span class="tag ${t.hot ? "k-ready" : ""}">${t.hot ? "🔥 " : ""}${esc(t.name)}${t.rank ? " #" + t.rank : ""}</span>`).join("")}</div>
    <div class="rets">${[["1 day", P.chg], ["1 week", P.r5], ["1 month", P.r21], ["3 months", P.r63], ["6 months", P.r126]].map(([k, x]) => `<div><span>${k}</span><b class="${cls(x)}">${pct(x)}</b></div>`).join("")}</div>`;

  drawTf(); drawBig();

  // verdict
  const pass = P.checks.filter(c => c[1]).length;
  $("vcnt").textContent = `${pass} of ${P.checks.length} checks`;
  $("vsay").innerHTML = P.ap && P.ap[0] === "A+" ? "<b>A+ today.</b> It passed every check on the A+ page. Trade it only if it triggers next session and the market allows."
    : P.ap ? `<b>Near miss.</b> One reason against it today: ${esc(P.ap[1])}. Keep it on the watchlist.`
    : pass >= 8 ? "<b>Close to an A+ setup,</b> but not on today's list. Watch for a proper entry point."
    : pass >= 5 ? "<b>Not a trade today.</b> Too many checks fail. It may become one later."
    : "<b>Avoid for now.</b> Most checks fail.";
  $("checks").innerHTML = P.checks.map(([k, ok, t]) => `<div class="ck ${ok ? "yes" : "nope"}"><i>${ok ? "✓" : "✗"}</i><b>${esc(CHK[k] || k)}</b><span>${esc(t)}</span></div>`).join("");

  drawPretrade();

  // plan
  $("plansec").hidden = !P.plan;
  if (P.plan) {
    const pl = P.plan, z = sizeFor(pl), sp = (pl.entry - pl.stop) / pl.entry * 100;
    $("pfrom").textContent = "From: " + pl.from;
    $("plan").innerHTML = `<div><span>Buy above</span><b>₹${n2(pl.entry)}</b></div><div><span>Don't buy above</span><b>₹${n2(maxBuy(pl))}</b></div><div><span>Stop loss</span><b>₹${n2(pl.stop)}</b></div><div><span>Stop distance</span><b>${sp.toFixed(1)}%</b></div>
      <div><span>Quantity</span><b>${z ? z.q.toLocaleString("en-IN") : "–"}</b></div><div><span>Position</span><b>${z ? z.pos.toFixed(0) + "%" : "–"}</b>${z ? `<small class="pv">${inr(z.q * pl.entry)}</small>` : ""}</div><div><span>Money at risk</span><b>${z ? inr(z.risk) : "–"}</b></div>
      <div><span>Target 2R</span><b>₹${n2(pl.t2)}</b></div><div><span>Target 3R</span><b>₹${n2(pl.t3)}</b></div>`;
    $("psize").innerHTML = z ? `Sized at ${z.rr}% risk on capital ${inr(ACC.cap)} (change it on the <a href="index.html#rules">A+ page</a>).${z.watch ? " The market is weak: watch only." : ""}${z.note ? ` <span class="warn">${esc(z.note)}</span>` : ""}` : "";
  }

  // key numbers
  const lg = P.leg || {};
  const e = P.ema || {}, K = [
    ["Prior leg", lg.pct != null ? `+${lg.pct}% · ${lg.grade}` : (lg.grade || "–"), lg.text || ""],
    ["52-week high", `₹${n2(P.hi52)}`, `${pct(P.from_high)} away`], ["52-week low", `₹${n2(P.lo52)}`, P.lo52 ? `${pct((P.close / P.lo52 - 1) * 100, 0)} above` : ""],
    ["Pivot (40-day high)", `₹${n2(P.pivot)}`, P.below != null ? (P.below > 0 ? `${P.below.toFixed(1)}% below` : `${(-P.below).toFixed(1)}% above`) : ""],
    ["vs 10 / 21 EMA", `${pct(e.e10)} / ${pct(e.e21)}`, "distance from the averages"], ["vs 50 / 200 EMA", `${pct(e.e50)} / ${pct(e.e200)}`, ""],
    ["Daily range (ATR)", P.atrp != null ? P.atrp.toFixed(1) + "%" : "–", "a normal day's move"], ["Last 10 days swing", P.rng10 != null ? P.rng10.toFixed(1) + "%" : "–", "lower = tighter"],
    ["Volume today", P.vtoday != null ? P.vtoday.toFixed(1) + "× normal" : "–", P.vdry != null ? `last 10 days ${P.vdry.toFixed(2)}×` : ""],
    ["Delivery", P.deliv != null ? P.deliv + "%" : "–", P.deliv_avg != null ? `20-day avg ${P.deliv_avg}%` : ""],
    ["Traded value", P.turn != null ? `₹${P.turn} Cr/day` : "–", "20-day average"], ["Trend straightness", P.r2 != null ? P.r2.toFixed(2) : "–", "1.00 = perfectly straight"],
  ];
  $("kg").innerHTML = K.map(([a, b, c]) => `<div><span>${esc(a)}</span><b>${b}</b><small>${esc(c)}</small></div>`).join("");

  // scans + group + peers
  $("scl").innerHTML = P.scans.length ? `<div class="movr">${P.scans.map(id => `<a class="tag k-ready" href="scans.html#${esc(id)}">${esc(SCNAMES[id] || id)}</a>`).join(" ")}</div>`
    : '<p class="empty">Not in any scan today.</p>';
  $("grp").innerHTML = `<div class="movr"><a class="tag" href="scans.html#grp=${encodeURIComponent(P.group)}">${esc(P.group)}: all stocks →</a>
    ${g.rank ? `<span class="tag ${g.q ? "q-" + g.q : ""}">#${g.rank} of ${g.of}${g.q ? " · " + QN2[g.q] : ""}</span>` : ""}${g.hot ? '<span class="tag k-ready">🔥 focus industry</span>' : ""}</div>`;
  const fresh = $("peers").cloneNode(false); $("peers").replaceWith(fresh);
  table(fresh, [
    {k: "s", t: "Stock", f: r => `<a href="${stockUrl(r.s)}">${esc(r.s)}</a>`, cl: () => "nm"}, {k: "rs", t: "RS", r: 1},
    {k: "r21", t: "1 month", r: 1, f: r => `<span class="${cls(r.r21)}">${pct(r.r21)}</span>`}, {k: "st2", t: "Stage 2", f: r => r.st2 ? "✓" : ""},
  ], (P.peers || []).map(p => ({s: p[0], rs: p[1], r21: p[2], st2: p[3]})), "rs");
  $("links").innerHTML = `<a class="pill sm" href="${tvUrl(sym)}" target="_blank" rel="noopener">TradingView chart</a>
    <a class="pill sm" href="https://www.nseindia.com/get-quotes/equity?symbol=${encodeURIComponent(sym)}" target="_blank" rel="noopener">NSE page (results dates)</a>
    <a class="pill sm" href="https://www.screener.in/company/${encodeURIComponent(sym)}/" target="_blank" rel="noopener">Screener.in (financials)</a>`;
  window.scrollTo(0, 0);
}
// ---------- pre-trade checklist (6 automatic answers + 2 of yours, remembered for today)
const ptKey = () => "msd-pt-" + sym + "-" + new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10);
function ptManual() { try { return JSON.parse(store(ptKey()) || "{}"); } catch (e) { return {}; } }
function pretradeItems() {
  const P = PROF[sym], e = P.ema || {}, pl = P.plan;
  const ab = e.e21 > 0 && e.e50 > 0 && (e.e200 == null || e.e200 > 0);
  const aligned = e.e21 != null && e.e50 != null && e.e21 <= e.e50 && (e.e200 == null || e.e50 <= e.e200);   // 21 EMA over 50 over 200
  const piv = P.pivot, near = pl && piv ? Math.abs(pl.entry / piv - 1) * 100 : (P.below != null ? Math.abs(P.below) : null);
  const stopPct = pl ? (pl.entry - pl.stop) / pl.entry * 100 : null;
  const volOk = (P.vtoday != null && P.vtoday >= 1.5) || (P.scans || []).some(id => /breakout|patti|vol|sellers|top10|tight/.test(id));
  const M_ = ptManual();
  const lg = P.leg || {};
  return [
    ["auto", "Strong prior leg before the base", lg.grade === "Strong", lg.text ? `${lg.grade}: ${lg.text}` : "not enough data"],
    ["auto", "Clear Stage 2 uptrend", !!P.stage2, P.stage],
    ["auto", "Above the 21, 50 and 200 EMA, lined up", ab && aligned, ab ? (aligned ? "21 > 50 > 200 EMA, price above all" : "price above, but the EMAs are not lined up yet") : `price vs 21 EMA ${pct(e.e21)}, 50 EMA ${pct(e.e50)}, 200 EMA ${pct(e.e200)}`],
    ["you", "A proper base, not a random pause", !!M_.base, P.rng10 != null ? `Hint: last 10 days swung ${P.rng10.toFixed(1)}%${P.rng10 <= 12 ? " (tight)" : " (loose)"}. Look at the chart: weeks of sideways action with a clear floor?` : "Look at the chart"],
    ["auto", "Resistance clearly defined", piv != null && P.below != null && P.below <= 8, piv ? `pivot ₹${n2(piv)}, ${P.below > 0 ? P.below.toFixed(1) + "% above price" : "price is above it"}` : "no clear pivot"],
    ["auto", "Breakout volume expanding", volOk, P.vtoday != null ? `volume today ${P.vtoday.toFixed(1)}× normal${volOk && P.vtoday < 1.5 ? "; the breakout day had heavy volume (see scans)" : ""}` : "–"],
    ["auto", "Stronger than the market", P.rs != null && P.rs >= 70, `RS ${P.rs ?? "–"}${P.rsd ? ` (${P.rsd > 0 ? "+" : ""}${P.rsd} this week)` : ""}`],
    ["auto", "Entry close to the pivot (reasonable risk)", pl ? ((!piv || pl.entry <= piv * 1.05) && stopPct <= 8) : (P.below != null && P.below >= -5 && P.below <= 3),
      pl ? `buy ₹${n2(pl.entry)} is ${piv ? (pl.entry > piv ? ((pl.entry / piv - 1) * 100).toFixed(1) + "% above" : ((1 - pl.entry / piv) * 100).toFixed(1) + "% below") + " the pivot" : "set by the scan"}; stop ${stopPct.toFixed(1)}% away (want ≤ 8%, and no more than 5% over the pivot)`
         : (P.below != null ? `price ${P.below > 0 ? P.below.toFixed(1) + "% under" : (-P.below).toFixed(1) + "% over"} the pivot` : "–")],
    ["you", "Stop and position size planned before entering", !!M_.plan, pl ? "Check the trade plan below: buy, stop and quantity" : "No plan from the scans: set your own buy, stop and quantity first"],
  ];
}
function drawPretrade() {
  const L = pretradeItems(), ok = L.filter(x => x[2]).length, all = ok === L.length;
  $("ptcnt").textContent = `${ok} of ${L.length}`;
  $("ptlist").innerHTML = L.map(([who, t, pass, why], i) => who === "you"
    ? `<label class="ck ${pass ? "yes" : "nope"} you"><i>${pass ? "✓" : "?"}</i><b><input type="checkbox" data-pt="${/base/.test(t) ? "base" : "plan"}" ${pass ? "checked" : ""}> ${esc(t)}</b><span>${esc(why)}</span></label>`
    : `<div class="ck ${pass ? "yes" : "nope"}"><i>${pass ? "✓" : "✗"}</i><b>${esc(t)}</b><span>${esc(why)}</span></div>`).join("");
  const autoFail = L.filter(x => x[0] === "auto" && !x[2]).map(x => x[1]);
  $("ptsay").innerHTML = all ? "<b>All eight ✓.</b> This is a planned trade. Take it only if it triggers, and never move the stop down."
    : autoFail.length ? `<b>Not a trade today.</b> Failed: ${esc(autoFail.join(", "))}. Skip it, or wait until it qualifies.`
    : "<b>Almost.</b> Answer your two questions honestly before buying.";
  const j = $("pj");
  j.classList.toggle("locked", !all);
  j.setAttribute("aria-disabled", String(!all));
  j.textContent = all ? "Add to journal" : "Add to journal (checklist first)";
}
$("ptlist").addEventListener("change", e => {
  const c = e.target.closest("[data-pt]"); if (!c) return;
  const m = ptManual(); m[c.dataset.pt] = c.checked; store(ptKey(), JSON.stringify(m)); drawPretrade();
});

function drawTf() {
  $("tf").innerHTML = [["d3", "3 months"], ["d6", "6 months"], ["w", "Weekly"]].map(([k, t]) => `<button class="pill sm" type="button" data-k="${k}" aria-pressed="${k === tf}">${t}</button>`).join("");
}
$("tf").addEventListener("click", e => { const b = e.target.closest("[data-k]"); if (!b) return; tf = b.dataset.k; drawTf(); drawBig(); });
$("pj").addEventListener("click", e => {
  if ($("pj").classList.contains("locked")) { e.preventDefault(); toast("Finish the 8-point checklist first"); $("pretrade").scrollIntoView({behavior: "smooth"}); return; }
  const P = PROF[sym]; if (!P || !P.plan) return; const z = sizeFor(P.plan);
  try { sessionStorage.setItem("msd-j", JSON.stringify({sym, setup: "Other", entry: P.plan.entry, stop: P.plan.stop, qty: z ? z.q : "", mode: D.mode, sector: P.group})); } catch (e) {}
});
$("pc").addEventListener("click", () => {
  const P = PROF[sym]; if (!P || !P.plan) return; const pl = P.plan, z = sizeFor(pl);
  copyText(`${sym} · ${pl.from}\nBUY above ₹${n2(pl.entry)}${z ? " · Qty " + z.q : ""}\nSL ₹${n2(pl.stop)} · Targets 2R ₹${n2(pl.t2)} · 3R ₹${n2(pl.t3)}`, "Plan copied");
});
window.addEventListener("hashchange", render);
loadAll().then(() => { if (PROF) render(); });
