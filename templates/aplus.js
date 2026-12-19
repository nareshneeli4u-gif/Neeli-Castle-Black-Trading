const AP = D.ap || {};
const CY = AP.cycle || {};
const QN = {leading: "Leading", improving: "Improving", weakening: "Weakening", lagging: "Lagging"};
const MODE = {full: ["▲ Trade full size", "full"], half: ["◆ Trade half size", "half"], cash: ["■ No new trades", "cash"]};

// ---------- account settings (shared with the rest of the site)
const capEl = $("cap"), riskEl = $("risk");
capEl.value = ACC.cap;
riskEl.value = [0.5, 0.75, 1].includes(+ACC.risk) ? String(+ACC.risk) : (ACC.risk > 0.75 ? "1" : "0.5");
ACC.risk = +riskEl.value;
function saveAcc() {
  ACC.cap = Math.max(10000, +capEl.value || 0); ACC.risk = +riskEl.value;
  store("msd-acct", JSON.stringify({cap: ACC.cap, risk: ACC.risk}));
  $("saved").textContent = "Saved ✓"; setTimeout(() => $("saved").textContent = "", 1500);
  drawCards();
}
capEl.addEventListener("change", saveAcc); riskEl.addEventListener("change", saveAcc);

// risk actually used today: your setting, lowered by the market
const effRisk = () => CY.mode === "cash" ? 0 : CY.mode === "half" ? Math.min(ACC.risk, 0.5) : ACC.risk;
function sizeOf(a) {
  const r = effRisk(), cap = ACC.cap, per = a.entry - a.stop;
  if (!(per > 0)) return null;
  const rr = r || 0.5;                      // in cash mode show what it would be at 0.5%
  let q = Math.floor(cap * rr / 100 / per), note = "";
  if (q * a.entry > cap * MAXPOS) { q = Math.floor(cap * MAXPOS / a.entry); note = "capped at 25% of capital"; }
  const pos = q * a.entry / cap * 100;
  if (pos < 10) note = `At ${rr}% risk this is under 10% of capital. Skip it, or use 1% risk if the market allows`;
  return {q, pos, rupees: q * per, note, watch: !r};
}

// ---------- 0. today's answer
$("asof2").textContent = "For the session after " + (D.asof_txt || "");
const nA = (AP.aplus || []).length;
const sIcon = {1: "1", 2: "2", 3: "3", 4: "4"};
$("flow").innerHTML = [
  ["1 · Market", `${CY.stage_txt || "–"}`, `${CY.p50 ?? "–"}% of stocks above 50-day avg`],
  ["2 · Groups", `${((AP.focus || {}).industry || []).length} industries · ${((AP.focus || {}).theme || []).length} themes`, [...((AP.focus || {}).theme || []).slice(0, 2), ...((AP.focus || {}).industry || []).slice(0, 2)].join(", ")],
  ["3 · Stocks", `${AP.n_checked || 0} Stage 2 setups checked`, "breakouts, pivots, pullbacks, patterns"],
  ["4 · Reasons not to", `${(AP.n_checked || 0) - nA - (AP.more || []).length} rejected`, "extended, weak sector, wide stop…"],
  ["A+", `${nA + (AP.more || []).length} passed`, nA ? `best ${nA} below` : "none today"],
].map((s, i) => `<div class="st${i === 4 ? " last" : ""}"><b>${s[0]}</b><span>${esc(s[1])}</span><small>${esc(s[2])}</small></div>`).join("");
const say = CY.mode === "cash"
  ? "The market is weak. Don't open new trades. Protect capital, manage open positions with their stops, and use the list below only as a watchlist."
  : CY.mode === "half"
  ? `The market is mixed. Risk at most 0.5% of capital per trade, and take only the best one or two A+ setups.`
  : `The market is healthy. Risk up to ${ACC.risk}% of capital per trade on A+ setups and let winners run.`;
$("big").innerHTML = `<div class="vd">${["cash", "half", "full"].map(k => `<div class="${k}${k === CY.mode ? " on" : ""}">${MODE[k][0]}</div>`).join("")}</div>
  <p class="lede" style="margin-top:12px">${esc(say)}</p>`;

// ---------- 1. market cycle
const tr = {improving: "improving ↑", worsening: "worsening ↓", steady: "steady →"}[CY.breadth_trend] || "";
$("ckpi").innerHTML = `
  <div class="kpi stg s${CY.stage}"><b>${esc(CY.stage_txt || "–")}</b><span>for ${CY.days || 0} trading days. ${esc(CY.stage_say || "")}</span></div>
  <div class="kpi"><b>${CY.nifty_txt ? esc(CY.nifty_txt.split(" · ")[1]) : "–"}</b><span>Nifty 50 on its own${CY.nifty_txt ? " (" + esc(CY.nifty_txt.split(" · ")[0]) + ")" : ""}</span></div>
  <div class="kpi"><b>${CY.p50 ?? "–"}%</b><span>stocks above their 50-day average (a month ago ${CY.p50_ago ?? "–"}%): breadth ${tr}</span></div>
  <div class="kpi"><b>${CY.p200 ?? "–"}%</b><span>stocks above their 200-day average (long-term health)</span></div>
  <div class="kpi"><b class="${cls(CY.ew_r63)}">${pct(CY.ew_r63)}</b><span>average stock over 3 months (1 month ${pct(CY.ew_r21)})</span></div>`;
const CH_ = CY.hist || {d: [], s: []};
$("cyc").innerHTML = CH_.s.map((s, i) => `<i class="s${s || 0}" data-i="${i}"></i>`).join("");
$("c0").textContent = CH_.d[0] || ""; $("c1").textContent = (CH_.d[CH_.d.length - 1] || "") + " (latest)";
const SN = {1: "Stage 1 basing", 2: "Stage 2 rising", 3: "Stage 3 topping", 4: "Stage 4 falling", 0: "not enough data"};
$("cyc").addEventListener("mousemove", e => { const t = e.target.closest("i[data-i]"); if (t) { const i = +t.dataset.i; $("cday").textContent = `${CH_.d[i]}: ${SN[CH_.s[i] || 0]}, ${CH_.p200[i] ?? "–"}% above 200-day`; } });
$("cyc").addEventListener("click", e => $("cyc").dispatchEvent(new MouseEvent("mousemove", {bubbles: true, clientX: e.clientX})));
if ((CY.size || []).length) {           // compact chip: both size tables live side by side on the Market page
  const t = CY.size[0], fl = D.flow_lead;
  $("size").innerHTML = `<p class="sizechip"><span class="xbadge">★ 3M Return leader <span class="mut sm">(Nifty 50 / Mid 150 / Small 250 / Micro 250 indices)</span>: <b>${esc(t.name)}</b> <span class="${cls(t.r63)}">${pct(t.r63)}</span></span>
    ${fl ? `<span class="xbadge">5D/20D Money-flow leader <span class="mut sm">(liquid stocks)</span>: <b>${esc({Large: "Large caps", Mid: "Mid caps", Small: "Small caps", Micro: "Micro caps"}[fl.lead] || fl.lead)}</b></span>` : ""}
    <a href="market.html#flows">Both tables on Market →</a></p>`;
}

// ---------- 2. rotation: sectors / industries / themes
const LV = AP.levels || {sector: [], industry: [], theme: []};
const LVN = {sector: "Sectors", industry: "Industries", theme: "Themes"};
const PER = {"1D": "1 day", "1W": "1 week", "3W": "3 weeks", "6W": "6 weeks"};
let lv = "industry", per = "3W", quad = "all", showAll = false;
try { const x = JSON.parse(store("msd-rot") || "{}"); if (LV[x.lv]) lv = x.lv; if (PER[x.per]) per = x.per; } catch (e) {}
if (!LV[lv].length) lv = "sector";
const QC = {leading: "#1f8a5b", improving: "#3b5bd6", weakening: "#b07c00", lagging: "#c0392b"};
function seg(el, items, cur, cb) {
  el.innerHTML = items.map(([k, t]) => `<button class="pill sm" type="button" data-k="${k}" aria-pressed="${k === cur}">${t}</button>`).join("");
  el.onclick = e => { const b = e.target.closest("[data-k]"); if (!b) return; cb(b.dataset.k); };
}
function drawLevelTabs() {
  seg($("lvl"), Object.keys(LVN).map(k => [k, `${LVN[k]} (${LV[k].length})`]), lv, k => { lv = k; quad = "all"; store("msd-rot", JSON.stringify({lv, per})); drawRotAll(); });
  seg($("per"), Object.keys(PER).map(k => [k, k]), per, k => { per = k; store("msd-rot", JSON.stringify({lv, per})); drawRotAll(); });
  seg($("qf"), [["all", "All"], ...["leading", "improving", "weakening", "lagging"].map(k => [k, `<i class="qd" style="background:${QC[k]}"></i>${QN[k]}`])], quad, k => { quad = k; drawRotAll(); });
}
function drawMovers() {
  const R = LV[lv].filter(d => d.was && d.was[per] != null).map(d => ({...d, ch: d.was[per] - d.rank}));
  const row = d => `<div class="mvr"><span class="nm">${d.focus ? "★ " : ""}${esc(d.name)}</span><span class="mono">#${d.was[per]} → <b>#${d.rank}</b></span><span class="${d.ch > 0 ? "up" : "dn"} mono">${d.ch > 0 ? "▲" : "▼"} ${Math.abs(d.ch)}</span></div>`;
  const up = R.filter(d => d.ch > 0).sort((a, b) => b.ch - a.ch).slice(0, 6), dn = R.filter(d => d.ch < 0).sort((a, b) => a.ch - b.ch).slice(0, 6);
  $("movers").innerHTML = `<div><h3 class="h3 up">Climbers · ${PER[per]}</h3>${up.map(row).join("") || '<p class="empty">No group moved up.</p>'}</div>
    <div><h3 class="h3 dn">Fallers · ${PER[per]}</h3>${dn.map(row).join("") || '<p class="empty">No group moved down.</p>'}</div>`;
}
let rtf = store("msd-rtf") === "w" ? "w" : "d";
function drawRtf() {
  $("rtf").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.t === rtf));
  $("rtfdesc").innerHTML = rtf === "w"
    ? "Weekly view: slower and steadier, for positional trades. Each dot is a group: <b>right</b> = beating the market over the last ~10 weeks, <b>up</b> = getting stronger over the last 2 weeks. Tails show the last 8 weeks."
    : "Daily view: faster, for swing trades. Each dot is a group: <b>right</b> = beating the market over the last ~3 months, <b>up</b> = getting stronger over the last 2 weeks. Focus groups (★) are named, with a tail showing their path over the last 7 weeks.";
}
$("rtf").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; rtf = b.dataset.t; store("msd-rtf", rtf); drawRtf(); drawRot(); });
drawRtf();
function drawRot() {
  const el = $("rot"), W = el.clientWidth || 600, H = W < 520 ? Math.round(W * 1.15) : Math.min(480, Math.max(320, W * 0.62)), P = 30;
  const R = LV[lv].map(d => rtf === "w" ? {...d, trail: d.trailw || [], q: d.qw} : d).filter(d => d.q && (quad === "all" || d.q === quad));
  const named = R.filter(d => d.focus || quad !== "all" && R.length <= 14);
  const pts0 = R.flatMap(d => (named.includes(d) ? d.trail : d.trail.slice(-1))).filter(t => t[0] != null && t[1] != null);
  const xs = pts0.map(t => t[0]), ys = pts0.map(t => t[1]);
  const span = (a, c) => Math.max(Math.abs(Math.max(...a, c) - c), Math.abs(Math.min(...a, c) - c), 1) * 1.12;
  const sx = span(xs.length ? xs : [100], 100), sy = span(ys.length ? ys : [100], 100);
  const X = v => P + (v - 100 + sx) / (2 * sx) * (W - 2 * P), Y = v => H - P - (v - 100 + sy) / (2 * sy) * (H - 2 * P);
  const cx = X(100), cy = Y(100), ink = css("--ink"), mut = css("--mut");
  let s = `<rect x="${cx}" y="${P}" width="${W - P - cx}" height="${cy - P}" fill="#b9e6c9" opacity=".35"/>
    <rect x="${P}" y="${P}" width="${cx - P}" height="${cy - P}" fill="#cfd8ff" opacity=".35"/>
    <rect x="${P}" y="${cy}" width="${cx - P}" height="${H - P - cy}" fill="#f6c9c1" opacity=".35"/>
    <rect x="${cx}" y="${cy}" width="${W - P - cx}" height="${H - P - cy}" fill="#f5d488" opacity=".35"/>
    <line x1="${P}" x2="${W - P}" y1="${cy}" y2="${cy}" stroke="${mut}"/><line x1="${cx}" x2="${cx}" y1="${P}" y2="${H - P}" stroke="${mut}"/>`;
  const lab = (x, y, t, a) => `<text x="${x}" y="${y}" text-anchor="${a}" font-size="12" font-weight="700" font-family="JetBrains Mono,monospace" fill="${ink}" opacity=".7">${t}</text>`;
  s += lab(W - P - 4, P + 14, "LEADING", "end") + lab(P + 4, P + 14, "IMPROVING", "start") + lab(P + 4, H - P - 6, "LAGGING", "start") + lab(W - P - 4, H - P - 6, "WEAKENING", "end");
  s += `<text x="${W / 2}" y="${H - 8}" text-anchor="middle" font-size="11" fill="${mut}">← weaker than market · stronger than market →</text>`;
  R.filter(d => !named.includes(d)).forEach(d => {
    const t = d.trail[d.trail.length - 1]; if (!t || t[0] == null || t[1] == null) return;
    s += `<circle cx="${X(t[0])}" cy="${Y(t[1])}" r="4.5" fill="${QC[d.q]}" opacity=".45"><title>${esc(d.name)}: ${QN[d.q]}, rank #${d.rank}</title></circle>`;
  });
  named.forEach(d => {
    const pts = d.trail.filter(t => t[0] != null && t[1] != null); if (!pts.length) return;
    const col = QC[d.q];
    s += `<polyline points="${pts.map(t => X(t[0]) + "," + Y(t[1])).join(" ")}" fill="none" stroke="${col}" stroke-width="2" opacity=".75"/>`;
    pts.slice(0, -1).forEach(t => { s += `<circle cx="${X(t[0])}" cy="${Y(t[1])}" r="2" fill="${col}" opacity=".6"/>`; });
    const L = pts[pts.length - 1], lx = X(L[0]), right = lx > W - 170;
    s += `<circle cx="${lx}" cy="${Y(L[1])}" r="7" fill="${col}" stroke="${ink}" stroke-width="1.2"><title>${esc(d.name)}: ${QN[d.q]}, rank #${d.rank}</title></circle>`;
    s += `<text x="${lx + (right ? -11 : 11)}" y="${Y(L[1]) + 4}" text-anchor="${right ? "end" : "start"}" font-size="12" font-weight="700" fill="${ink}" paint-order="stroke" stroke="${css("--paper")}" stroke-width="3">${esc(d.name.length > 26 ? d.name.slice(0, 25) + "…" : d.name)}</text>`;
  });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Rotation chart">${s}</svg>`;
}
const spark = rk => { const v = rk.filter(x => x != null); if (v.length < 2) return ""; const mx = Math.max(...v, 10), w = 84, h = 22;
  const pts = rk.map((r, i) => r == null ? null : `${i / (rk.length - 1) * w},${(r - 1) / (mx - 1 || 1) * (h - 4) + 2}`).filter(Boolean).join(" ");
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-label="rank over 12 weeks"><polyline points="${pts}" fill="none" stroke="${css("--teal")}" stroke-width="1.8"/></svg>`; };
const pts_ = (v, d) => `${v ?? "–"}%${d ? ` <span class="mv ${d > 0 ? "up" : "dn"}">${d > 0 ? "+" : ""}${d}</span>` : ""}`;
function drawRotTable() {
  const fresh = $("rottab").cloneNode(false); $("rottab").replaceWith(fresh);
  const all = LV[lv].filter(d => quad === "all" || d.q === quad).map(d => ({...d, ch: d.was && d.was[per] != null ? d.was[per] - d.rank : null}));
  const R = showAll ? all : all.slice(0, 20);
  $("rotmore").innerHTML = all.length > 20 ? `<button class="pill sm" type="button">${showAll ? "Show top 20 only" : `Show all ${all.length}`}</button>` : "";
  table(fresh, [
    {k: "rank", t: "#", r: 1},
    {k: "name", t: {sector: "Sector", industry: "Industry", theme: "Theme"}[lv], f: r => `<div class="gname">${r.focus ? "★ " : ""}${esc(r.name)}</div><div class="fine" style="margin:0">${r.n} stocks</div>`, cl: () => "nm"},
    {k: "q", t: "Verdict", f: r => r.q ? `<span class="tag q-${r.q}">${QN[r.q]}</span>` : "–"},
    {k: "ch", t: `Rank ${per} ago → now`, r: 1, f: r => r.ch == null ? "–" : `${r.was[per]} → <b>${r.rank}</b> <span class="mv ${r.ch > 0 ? "up" : r.ch < 0 ? "dn" : ""}">${r.ch > 0 ? "▲" + r.ch : r.ch < 0 ? "▼" + (-r.ch) : ""}</span>`},
    {k: "hist", t: "12-week rank", f: r => spark(r.hist)},
    {k: "p50", t: "Above 50-DMA (5d)", r: 1, f: r => pts_(r.p50, r.p50d)},
    {k: "nh", t: "Near 52W high (5d)", r: 1, f: r => pts_(r.nh, r.nhd)},
    {k: "money", t: "Money flow (20d)", f: r => r.money ? `<span class="tag mf-${r.money.toLowerCase()}">${r.money === "Accumulating" ? "↗ " : r.money === "Distributing" ? "↘ " : r.money === "Improving" ? "↗ " : "— "}${r.money}</span>` : "–"},
    {k: "a20", t: "% > 20 EMA", r: 1, f: r => (r.a20 ?? "–") + "%"},
    {k: "rsi14", t: "Avg RSI", r: 1},
    {k: "rs", t: "Median RS", r: 1},
    {k: "r21", t: "1M", r: 1, f: r => `<span class="${cls(r.r21)}">${pct(r.r21)}</span>`},
    {k: "r63", t: "3M", r: 1, f: r => `<span class="${cls(r.r63)}">${pct(r.r63)}</span>`},
    {k: "steam", t: "Steam", f: r => `<span class="${r.steam === "Gaining" ? "up" : r.steam === "Fading" ? "dn" : ""}">${r.steam}</span>`},
    {k: "leaders", t: "Leaders (Stage 2, best RS)", f: r => (r.leaders || []).map(x => `<a href="${stockUrl(x)}">${esc(x)}</a>`).join(" ") || "–"},
  ], R, "rank");
  fresh.querySelector('th[data-k="rank"]').click();
}
$("rotmore").addEventListener("click", e => { if (e.target.closest("button")) { showAll = !showAll; drawRotTable(); } });
function drawRotAll() { drawLevelTabs(); drawMovers(); drawRot(); drawRotTable();
  const F = (AP.focus || {})[lv] || [];
  $("focusline").innerHTML = `<b>Focus ${LVN[lv].toLowerCase()} today:</b> ${F.length ? F.map(x => `<span class="tag k-ready">${esc(x)}</span>`).join(" ") : '<span class="empty">none in Leading or Improving</span>'}`;
  $("classnote").textContent = lv === "industry" && AP.n_classified < (D.n || 0) * 0.8
    ? `NSE industry details are known for ${AP.n_classified} of ${D.n} stocks so far (a few hundred are added each evening). Until then, the others are grouped by sector.` : "";
}
drawRotAll();
window.addEventListener("resize", () => { clearTimeout(window._rt); window._rt = setTimeout(drawRot, 200); });

// ---------- 3a. how a stock becomes A+ (a plain copy of the checks in scanner/aplus.py: display only)
const RU = AP.rules || {}, RISKNOW = CY.risk || RU.risk_half || 0.5, POSMIN = RU.pos_min || 10, MAXSTOP = RU.max_stop ?? (RISKNOW * 100 / POSMIN);
const CHECKS = [
  ["Stage 2", "Close above the 50, 150 and 200-day averages, 50 > 150 > 200, the 200-day rising over the last month, at least 25% above the 52-week low and within 25% of the 52-week high. Stocks not in Stage 2 are never checked."],
  ["Real setup", "One of: breakout today, ready at its pivot, pullback to a rising EMA, or a confirmed pattern (falling channel, rectangle, breakout + retest, retest at 50 EMA, Launch · Rest · Release, launch and coil). A breakout must also be a strong one: volume at least 1.5× its 50-day average and a close in the upper half of the day's range."],
  ["Focus industry or theme", "Its NSE industry is one of today's 10 focus industries (Leading or Improving on the rotation chart), or it belongs to one of the 5 focus themes."],
  ["RS 80+", "Relative strength rating of 80 or more: it has beaten at least 80% of liquid stocks over the past year, weighted to the last 3 months."],
  ["Not extended", "No more than 10% above the 21 EMA and no more than 25% above the 50 EMA."],
  ["Stop fits the size rule", `Stop distance between 1.5% and ${(+MAXSTOP).toFixed(1)}%. Today the risk is ${RISKNOW}% and the smallest position is ${POSMIN}% of capital, so the widest stop is ${RISKNOW}% ÷ ${POSMIN}% = ${(+MAXSTOP).toFixed(1)}%.`],
  ["No overhead supply", "Pivot and pullback setups must be within 15% of the 52-week high."],
  ["Tight base", "Breakouts and pivot setups: the last 10 days swung less than 12%."],
  ["No big sellers", "Fewer than 3 heavy-volume down days (down on 1.5× the 50-day volume) in the last 20 sessions."],
  ["Not a chase", "Not up more than 7% today and not more than 40% over the last month."],
  ["Liquid & smooth", "₹10 Cr or more traded a day, and trend straightness (R²) of 0.60 or more."],
];
// which check each "reason against" belongs to (keys from scanner/aplus.py)
const FLAG_CHECK = {sector: 3, rs: 4, ext: 5, wide: 6, tight: 6, overhead: 7, vol: 2, close: 2, loose: 8, dist: 9, gap: 10, climax: 10, liq: 11, choppy: 11};
$("aprchecks").innerHTML = CHECKS.map(([t, d]) => `<li><b>${esc(t)}.</b> ${esc(d)}</li>`).join("");
$("aprq").innerHTML = `<p class="fine" style="margin:0 0 4px"><b>QUALITY = setup score + setup bonus + group bonus + RS bonus</b>, then kept between 0 and 100. It only ranks stocks that already passed; it never lets a stock pass.</p>
  <ul class="apr q">
    <li><b>Setup score (0–100)</b> = RS × 25 ÷ 99 · + 15 if its sector is in today's Top 7 (8 if ranked 8–15) · + up to 15 for a tight base (10-day swing 12% → 0, 4% or less → 15) · + up to 10 for volume dry-up (10-day ÷ 50-day volume 1.2 → 0, 0.6 or less → 10) · + trend straightness R² × 15 · + 2 for each of: close > 10 EMA, 10 > 21, 21 > 50, 50 > 200, close > 200 · + up to 10 for nearness to the 52-week high (25% below → 0, at the high → 10); capped at 100.</li>
    <li><b>Setup bonus:</b> breakout or pattern +10 · ready at pivot +5 · pullback 0.</li>
    <li><b>Group bonus:</b> its industry is Leading +8 · Improving +4 · otherwise 0.</li>
    <li><b>RS bonus:</b> (RS − 80) ÷ 4, so RS 96 adds +4 and RS 80 adds 0.</li>
  </ul>`;
const KB = a => a.kind === "breakout" || a.kind === "pattern" ? 10 : a.kind === "ready" ? 5 : 0, GB = a => a.squad === "leading" ? 8 : a.squad === "improving" ? 4 : 0;
const RB = a => a.rs != null ? (a.rs - 80) / 4 : 0;
const qParts = a => { const base = (a.qs ?? a.q) - KB(a) - GB(a) - RB(a); const tot = a.qs ?? a.q;
  return `${Math.round(base)} setup + ${KB(a)} ${a.kind === "pattern" ? "pattern" : a.kind} + ${GB(a)} ${a.squad || "group"} + ${RB(a).toFixed(1)} RS = ${tot > 100.5 ? Math.round(tot) + ", capped at 100" : tot < -0.5 ? Math.round(tot) + ", floored at 0" : a.q}`; };

// Frozen System's own signals tonight (a different system with a different stop): shown for comparison only
let FZ = {};
fetch("data/frozen.json", {cache: "no-cache"}).then(r => r.json()).then(f => { if (isFail(f)) return; (f.tonight || []).forEach(x => FZ[x.sym] = x); if (Object.keys(FZ).length) drawCards(); }).catch(() => {});

// ---------- 3. A+ cards
const PASS = ["Stage 2", "Real setup", "Focus industry/theme", "RS 80+", "Not extended", "Stop fits size rule", "No overhead supply", "Tight base", "No big sellers", "Not a chase", "Liquid & smooth"];
function card(a, i, extra) {
  const z = sizeOf(a);
  return `<article class="card">
    <div class="ch"><div style="display:flex;gap:12px;align-items:flex-start">
      <span class="rk" style="flex:none;${i === 0 && !extra ? "background:var(--y);color:#18181b" : ""}">${i + 1}</span>
      <div><h3><a href="${stockUrl(a.sym)}">${esc(a.sym)}</a> ${rsb(a.rs)}</h3>
      <div class="sub">${esc(a.name || "")}${a.name ? " · " : ""}${esc(a.group || a.sector)}${a.srank ? ` (#${a.srank} of ${a.nlv}${a.squad ? ", " + QN[a.squad] : ""})` : ""}</div>
      ${(a.themes || []).length ? `<div class="sub">${a.themes.map(t => (a.hot || []).includes(t) ? `<b>🔥 ${esc(t)}</b>` : esc(t)).join(" · ")}</div>` : ""}
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px"><span class="tag ${a.kind === "breakout" || a.kind === "pattern" ? "k-breakout" : a.kind === "ready" ? "k-ready" : "k-pullback"}">${esc(a.label)}</span><span class="tag st2">A+ · 0 reasons against</span></div></div></div>
      <div class="score" title="QUALITY out of 100: ${esc(qParts(a))}">${a.q}<small>quality</small></div></div>
    <p class="why">${esc(a.why || "")}</p>
    <div class="fig" data-sym="${esc(a.sym)}" data-entry="${a.entry}" data-stop="${a.stop}" data-lines='${JSON.stringify(a.lines || [])}'></div>${chartLegend}
    <div class="plan">
      <div><span>Buy above</span><b>₹${n2(a.entry)}</b></div><div><span>Don't buy above</span><b>₹${n2(maxBuy(a))}</b></div><div><span>Structure stop (Legacy A+)</span><b>₹${n2(a.stop)}</b></div><div><span>Stop distance</span><b>${a.stop_pct}%</b></div>
      <div><span>Quantity</span><b>${z ? z.q.toLocaleString("en-IN") : "–"}</b></div><div><span>Position</span><b>${z ? z.pos.toFixed(0) + "% of capital" : "–"}</b>${z ? `<small class="pv">${inr(z.q * a.entry)}</small>` : ""}</div><div><span>Money at risk</span><b>${z ? inr(z.rupees) : "–"}</b></div>
      <div><span>Target 2R</span><b>₹${n2(a.t2)}</b></div><div><span>Target 3R</span><b>₹${n2(a.t3)}</b></div><div><span>Ext. from 21 EMA</span><b>${pct(a.ext21)}</b></div>
    </div>
    ${FZ[a.sym] ? `<p class="fine apfz">Also a Frozen System signal tonight, with its own rules: buy-stop ₹${n2(FZ[a.sym].entry)} · <b>2×ATR stop (Frozen)</b> ₹${n2(FZ[a.sym].stop)} (${FZ[a.sym].risk_pct}%) · exit on a close under the 50 DMA. <a href="forward.html">Frozen page →</a></p>` : ""}
    <p class="fine" style="margin:4px 0 0">QUALITY ${a.q}: ${esc(qParts(a))}</p>
    ${z && z.watch ? `<span class="warn">Weak market: watch only. Quantity shown at 0.5% risk.</span>` : z && z.note ? `<span class="warn">${esc(z.note)}</span>` : ""}
    <details class="pass"><summary>Passed all ${PASS.length} A+ checks · your 3 checks</summary>
      <p class="fine" style="margin:6px 0">${PASS.map(p => "✓ " + p).join(" · ")}</p>
      <ul class="notes"><li>No quarterly results in the next few days? (check the stock's page on NSE or TradingView)</li>
      <li>Next morning: skip it if it opens more than 2–3% above the buy price. Never chase.</li>
      <li>Buy only if price actually trades above ₹${n2(a.entry)}. No trigger, no trade.</li>
      <li>If it opens above ₹${n2(maxBuy(a))}, skip it or wait: the gap has made the risk too big for this plan.</li></ul></details>
    <div class="acts" style="margin:0"><a class="pill sm" href="${stockUrl(a.sym)}">Full info</a>${watchBtn(a.sym)}<a class="pill sm" href="${tvUrl(a.sym)}" target="_blank" rel="noopener">TradingView</a><a class="pill sm" href="journal.html#new" data-j="${extra ? "m" : "a"}${i}">Add to journal</a><button class="pill sm" type="button" data-plan="${extra ? "m" : "a"}${i}">Copy plan</button></div>
  </article>`;
}
function drawCards() {
  const A = AP.aplus || [], Mo = AP.more || [];
  $("cnt").textContent = A.length;
  $("intro").textContent = A.length
    ? `Stage 2 leaders in the focus sectors that passed every check, best first. ${CY.mode === "cash" ? "The market is weak, so treat them as a watchlist only." : "Take only what triggers next session; one or two good trades beat ten average ones."}`
    : "No stock passed every check today. That is an answer too: no A+ setup means no trade. Cash is a position.";
  $("cards").innerHTML = A.map((a, i) => card(a, i, false)).join("");
  $("more").innerHTML = Mo.length ? `<details class="help"><summary>${Mo.length} more also passed (lower quality)</summary><div class="cards">${Mo.map((a, i) => card(a, i + A.length, true)).join("")}</div></details>` : "";
  watchCharts($("list"));
}
drawCards();
$("more").addEventListener("toggle", () => watchCharts($("more")), true);
const pick = k => (k[0] === "m" ? AP.more : AP.aplus)[+k.slice(1)];
$("list").addEventListener("click", e => {
  const j = e.target.closest("[data-j]");
  if (j) { const a = pick(j.dataset.j), z = sizeOf(a); try { sessionStorage.setItem("msd-j", JSON.stringify({sym: a.sym, setup: a.label, entry: a.entry, stop: a.stop, qty: z ? z.q : "", mode: CY.mode, sector: a.sector})); } catch (x) {} return; }
  const b = e.target.closest("[data-plan]"); if (!b) return;
  const a = pick(b.dataset.plan), z = sizeOf(a);
  copyText(`${a.sym} · ${a.label} · A+\nBUY above ₹${n2(a.entry)} · not above ₹${n2(maxBuy(a))}${z ? " · Qty " + z.q + " (" + z.pos.toFixed(0) + "% of capital)" : ""}\nStructure stop (Legacy A+) ₹${n2(a.stop)} (${a.stop_pct}%) · risk ${z ? inr(z.rupees) : "–"}\nTargets 2R ₹${n2(a.t2)} · 3R ₹${n2(a.t3)}`, "Plan copied");
});
$("copyall").addEventListener("click", () => copyText(tvList((AP.aplus || []).map(s => s.sym)), "Symbols copied. Paste into a TradingView watchlist."));

// ---------- near misses + reasons
const NR = AP.near || [];
$("nearn").textContent = NR.length;
table($("neartab"), [
  {k: "sym", t: "Stock", f: r => `<a href="${stockUrl(r.sym)}">${esc(r.sym)}</a>`, cl: () => "nm"},
  {k: "label", t: "Setup", f: r => esc(r.label)},
  {k: "group", t: "Industry", f: r => esc(r.group || r.sector)},
  {k: "rs", t: "RS", r: 1},
  {k: "why", t: "The reason against", f: r => { const c = FLAG_CHECK[r.flags[0][0]]; return `${c ? `<span class="mut sm">Check ${c} · ${esc(CHECKS[c - 1][0])}</span><br>` : ""}<span class="dn">✗ ${esc(r.flags[0][1])}</span>`; }},
  {k: "q", t: "Quality", r: 1, f: r => `<span title="${esc(qParts(r))}">${r.q}</span>`},
], NR, "q");
const RS_ = AP.reasons || [], mx = Math.max(1, ...RS_.map(r => r[1]));
const STOPNOTE = `In a ${CY.mode === "full" ? "strong" : "mixed"} market (${RISKNOW}% risk) with a ${POSMIN}% minimum position rule, any stop wider than ${(+MAXSTOP).toFixed(1)}% is automatically rejected.`;
$("rej").innerHTML = RS_.length ? RS_.map(r => `<div class="rjr"><span>${esc(r[0])}</span><i style="width:${r[1] / mx * 100}%"></i><b>${r[1]}</b></div>${r[0] === "stop too wide for the size rule" ? `<p class="fine rjn">${esc(STOPNOTE)}</p>` : ""}`).join("")
  : '<p class="empty">Nothing was rejected.</p>';

fetch("data/regime.json", {cache: "no-cache"}).then(r => r.json()).then(R => {
  if (isFail(R)) { $("apexp").innerHTML = failNote(R); return; }
  $("apexp").innerHTML = `<p class="rgp" style="margin:10px 0 0"><span class="xbadge">Exposure ladder: <b>${esc(R.final_label || R.label)} (${R.final ?? R.level}%)</b> · unproven</span> <a href="market.html#trade">Details on Market →</a><br><span class="mut sm">Exits are set by each system in its own place: A+ in <a href="#rules">My rules</a> (⅓ at +2R, rest on the 21 EMA); Frozen on the <a href="forward.html">Frozen page</a> (hold until a close under the 50 DMA).</span></p>`;
}).catch(() => {});
