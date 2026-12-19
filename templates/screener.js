// Screener: stack filter chips over all scanned stocks, see the answer as a grid of charts (or a table)
let P = {}, IX = {}, SCN = [], NW = {}, BR = null, ALL = [];
let SHOWZERO = store("msd-scr0") === "1";
const ON = new Set(); const ORDERED = [];          // chips in the order they were switched on (for the funnel)
let VIEW = "charts", TF = "d", SHOW = 30;

const ema = p => p.ema || {};
// classic pivot points: daily from yesterday's high/low/close, weekly from last week's
const PVC = {};
function pivOf(sym) {
  if (sym in PVC) return PVC[sym];
  if (!BR || !BR.s[sym]) return PVC[sym] = null;
  const [, h, l, c] = BR.s[sym], n = c.length, d = BR.d;
  if (n < 12 || c[n - 1] == null || c[n - 2] == null || c[n - 3] == null) return PVC[sym] = null;
  const pp = (h[n - 2] + l[n - 2] + c[n - 2]) / 3, ppY = (h[n - 3] + l[n - 3] + c[n - 3]) / 3;
  const wk = i => { const t = new Date(d[i].replace(/(\d+) (\w+) (\d+)/, "$1 $2 20$3")); return Math.floor((t.getTime() / 864e5 + 3) / 7); };
  const cw = wk(n - 1); let j = n - 1; while (j > 0 && wk(j) === cw) j--;
  const pw = wk(j); let H = -Infinity, L = Infinity, C = c[j];
  for (let i = j; i >= 0 && wk(i) === pw; i--) { if (h[i] != null) { H = Math.max(H, h[i]); L = Math.min(L, l[i]); } }
  const wpp = (H + L + C) / 3;
  return PVC[sym] = {pp, cross: c[n - 2] <= ppY && c[n - 1] > pp, wpp, wabove: c[n - 1] > wpp};
}
// daily RSI 14 (Wilder) and its 14-day simple average, same as the "RSI 14 + MA" TradingView script
const RSIC = {};
function rsiOf(sym) {
  if (sym in RSIC) return RSIC[sym];
  const c = BR && BR.s[sym] ? BR.s[sym][3].filter(x => x != null) : [];
  if (c.length < 45) return RSIC[sym] = null;
  let g = 0, l = 0; const r = [];
  for (let i = 1; i <= 14; i++) { const d = c[i] - c[i - 1]; g += Math.max(d, 0); l += Math.max(-d, 0); }
  g /= 14; l /= 14; r.push(l === 0 ? 100 : 100 - 100 / (1 + g / l));
  for (let i = 15; i < c.length; i++) { const d = c[i] - c[i - 1]; g = (g * 13 + Math.max(d, 0)) / 14; l = (l * 13 + Math.max(-d, 0)) / 14; r.push(l === 0 ? 100 : 100 - 100 / (1 + g / l)); }
  const last = r.slice(-14), ma = last.reduce((a, b) => a + b, 0) / last.length;
  return RSIC[sym] = {v: r[r.length - 1], ma};
}
const CHIPS = [
  ["Trend", [
    ["st2", "Stage 2", "In a rising trend (Stage 2)", p => p.stage2],
    ["ema", "EMAs aligned", "Price above 10 > 21 > 50 > 200-day lines", p => { const e = ema(p); return e.e10 > 0 && e.e10 < e.e21 && e.e21 < e.e50 && e.e50 < e.e200; }],
    ["sqz", "EMAs squeezing", "10, 21 and 50-day lines within 3% of each other, price above them", p => { const e = ema(p); const a = [e.e10, e.e21, e.e50]; return a.every(x => x != null && x > -1) && Math.max(...a) - Math.min(...a) <= 3; }],
    ["a200", "Above 200 EMA", "Price above the 200-day line", p => ema(p).e200 > 0],
    ["nx", "Not stretched", "No more than 7% above the 21-day line", p => ema(p).e21 != null && ema(p).e21 <= 7],
  ]],
  ["Strength", [
    ["rs70", "RS 70+", "Stronger than 70% of stocks", p => (p.rs ?? 0) >= 70],
    ["rs80", "RS 80+", "Stronger than 80% of stocks", p => (p.rs ?? 0) >= 80],
    ["rsup", "RS rising", "RS went up this week", p => (p.rsd ?? 0) > 0],
    ["rsima", "RSI > its MA", "Daily RSI 14 above its 14-day average: momentum turning up", (p, s) => { const x = rsiOf(s); return !!x && x.v > x.ma; }],
    ["rsi60", "RSI 60+", "Daily RSI 14 at 60 or more: strong momentum", (p, s) => { const x = rsiOf(s); return !!x && x.v >= 60; }],
    ["hi10", "Near 52-week high", "Within 10% of the 52-week high", p => (p.from_high ?? -99) >= -10],
    ["hot", "Hot group", "Its industry is among the leaders", p => p.grp && p.grp.hot],
  ]],
  ["Tightness & volume", [
    ["tight", "Tight 10 days", "Last 10 days moved 8% or less", p => p.rng10 != null && p.rng10 <= 8],
    ["dry", "Volume drying up", "Recent volume 0.7× normal or less", p => p.vdry != null && p.vdry <= 0.7],
    ["vol", "Volume today 1.5×+", "Today's volume at least 1.5× normal", p => (p.vtoday ?? 0) >= 1.5],
    ["dlv", "Delivery above normal", "More shares taken home than usual", p => p.deliv != null && p.deliv_avg != null && p.deliv > p.deliv_avg],
    ["liq", "₹5 Cr+ a day", "Trades at least ₹5 Cr a day", p => (p.turn ?? 0) >= 5],
  ]],
  ["Pivot & segment", [
    ["xpiv", "Crossed daily pivot", "Closed above today's pivot point after closing below it yesterday", (p, s) => { const x = pivOf(s); return !!x && x.cross; }],
    ["wpiv", "Above weekly pivot", "Closed above this week's pivot point (from last week's high, low and close)", (p, s) => { const x = pivOf(s); return !!x && x.wabove; }],
    ["bo", "Breakout stocks", "In any breakout list today: breakout, top 10 breakouts, Darvas, fractal or multi-year", (p, s) => (IX[s] && IX[s][9] || []).some(id => ["breakout", "top10", "darvas_bo", "fractal_bo", "multiyear", "pat_launch_rest"].includes(id))],
    ["ipo", "Recent IPO", "Listed on NSE in the last 12 months", p => p.ipo != null],
    ["fno", "F&O stocks", "Has futures and options (large, liquid names)", p => p.fno === true],
    ["nofno", "Not in F&O", "No futures and options", p => p.fno === false],
    ["nobe", "Exclude BE series", "Leave out trade-to-trade (BE) stocks, where every trade must be delivered", p => p.ser !== "BE"],
  ]],
  ["News", [
    ["gnews", "Good news this week", "Positive company news in the Fundamentals tab", (p, s) => (NW[s] || {}).pos > 0],
    ["nobad", "No bad news", "No negative company news this week", (p, s) => !((NW[s] || {}).neg > 0)],
  ]],
];
// one-tap row of the most used filters (same chips as below)
const REC = [["ema", "EMAs aligned"], ["sqz", "EMAs converge"], ["rsima", "RSI > MA"], ["rs80", "RS leaders"], ["bo", "Breakout stocks"], ["xpiv", "Crossed pivot"],
  ["ipo", "IPO stocks"], ["seg", "Segment"], ["sc:fractal_bo", "Fractal breakout"], ["sc:patti3", "3 Patti"], ["sc:darvas_bo", "Darvas"]];
function drawRec() {
  $("recrow").innerHTML = REC.map(([k, lab]) => {
    if (k === "seg") { const on = ON.has("fno") ? "F&O" : ON.has("nofno") ? "Cash only" : null;
      return `<button type="button" class="chipf rec${on ? " on" : ""}" data-seg="1" title="Tap to switch: F&O stocks → not in F&O → all">${on ? "✓ " : ""}Segment${on ? ": " + on : " ▾"}</button>`; }
    const c = chipOf(k); if (!c) return "";
    return `<button type="button" class="chipf rec${ON.has(k) ? " on" : ""}" data-k="${esc(k)}" aria-pressed="${ON.has(k)}" title="${esc(c.tip)}">${ON.has(k) ? "✓ " : ""}${esc(lab)}</button>`; }).join("") +
    `<button type="button" class="chipf rec clr" data-clr="1">Clear all</button>`;
}
const PRESETS = [
  ["Staircase: tight after a run", ["st2", "rs70", "hi10", "tight", "dry", "liq"], "Big move up → rest → tightness. The coiled spring."],
  ["Leaders near highs", ["st2", "rs80", "hi10", "ema", "liq"], "The strongest stocks, closest to new highs."],
  ["Breaking out on volume", ["st2", "rs70", "vol", "liq", "sc:breakout"], "Today's breakouts with real volume."],
  ["IPOs acting strong", ["ipo", "rs70", "hi10", "liq"], "Listed in the last year, strong and near the high since listing."],
  ["Good news + strong chart", ["gnews", "nobad", "st2", "rs70", "liq"], "A business change, and the chart agrees."],
  ["EMAs squeezing in Stage 2", ["st2", "sqz", "rs70", "liq"], "10/21/50 lines bunched together: a move is coming."],
];
const CHIPF = {}; CHIPS.forEach(([, xs]) => xs.forEach(([k, lab, tip, f]) => CHIPF[k] = {lab, tip, f}));
function scanChip(id) { const x = SCN.find(s => s.id === id); return x ? {lab: x.name, tip: "In the " + x.name + " scan today", f: (p, s) => (IX[s] && IX[s][9] || []).includes(id)} : null; }
const chipOf = k => k.startsWith("sc:") ? scanChip(k.slice(3)) : CHIPF[k];

function passes(s, keys) {
  const p = P[s]; if (!p) return false;
  if ($("fsec").value && p.sector !== $("fsec").value) return false;
  if ($("fgrp").value && p.group !== $("fgrp").value) return false;
  if ($("fsize").value && p.size !== $("fsize").value) return false;
  return keys.every(k => { const c = chipOf(k); return !c || c.f(p, s); });
}

function drawChips() {
  const groups = CHIPS.map(([g, xs]) => [g, xs.map(([k]) => k)]);
  const setups = SCN.filter(x => x.id !== "most").map(x => "sc:" + x.id);   // every scan, including the ones folded into the core lists
  groups.push(["In today's scans", setups]);
  // scan chips with nothing in them today are folded away (one tap shows them), so the wall of filters stays short
  $("chipgroups").innerHTML = groups.map(([g, ks]) => { let hid = 0; const html = ks.map(k => {
    const c = chipOf(k); if (!c) return ""; const n = ALL.filter(s => passes(s, [...ON].filter(x => x !== k).concat(k))).length;
    if (!SHOWZERO && k.startsWith("sc:") && !n && !ON.has(k)) { hid++; return ""; }
    return `<button type="button" class="chipf${ON.has(k) ? " on" : ""}${!ON.has(k) && !n ? " zero" : ""}" data-k="${esc(k)}" aria-pressed="${ON.has(k)}" title="${esc(c.tip)}">${ON.has(k) ? "✓ " : ""}${esc(c.lab)} <small>${n}</small></button>`; }).join("");
    const zt = hid ? `<button type="button" class="chipf ztog" data-zt="1" title="Show the scans that have no stock today">+ ${hid} with 0 today</button>`
      : SHOWZERO && ks.some(k => k.startsWith("sc:")) ? `<button type="button" class="chipf ztog" data-zt="1">Hide the 0-count scans</button>` : "";
    return `<div class="sg-row"><span class="sg-l">${esc(g)}</span><div class="sg-c">${html}${zt}</div></div>`; }).join("");
  $("presets").innerHTML = PRESETS.map(([n, ks, d], i) => `<button type="button" class="chipf pre" data-pre="${i}" title="${esc(d)}">${esc(n)}</button>`).join("");
  const sv = savedList();
  $("savedrow").hidden = !sv.length;
  $("saved").innerHTML = sv.map((x, i) => `<span class="svd"><button type="button" class="chipf pre" data-sv="${i}">${esc(x.n)}</button><button type="button" class="svx" data-del="${i}" aria-label="Delete ${esc(x.n)}">✕</button></span>`).join("");
}

function results() {
  const keys = [...ON];
  let R = ALL.filter(s => passes(s, keys));
  const so = $("ssort").value, k = {rs: s => -(P[s].rs ?? -1), fh: s => -(P[s].from_high ?? -999), r21: s => -(P[s].r21 ?? -999), chg: s => -(P[s].chg ?? -999),
    vt: s => -(P[s].vtoday ?? 0), rsi: s => -((rsiOf(s) || {}).v ?? -1), nsc: s => -((IX[s] && IX[s][9] || []).length * 100 + (P[s].rs ?? 0))}[so];
  R.sort((a, b) => k(a) - k(b));
  return R;
}
function drawFunnel(n) {
  const steps = [["All stocks", ALL.length]];
  const pre = ["fsec", "fgrp", "fsize"].filter(id => $(id).value);
  let cur = [];
  const base = s => (!$("fsec").value || P[s].sector === $("fsec").value) && (!$("fgrp").value || P[s].group === $("fgrp").value) && (!$("fsize").value || P[s].size === $("fsize").value);
  if (pre.length) steps.push([pre.map(id => $(id).value).join(" · "), ALL.filter(base).length]);
  ORDERED.filter(k => ON.has(k)).forEach(k => { cur.push(k); const c = chipOf(k); steps.push([c ? c.lab : k, ALL.filter(s => passes(s, cur)).length]); });
  $("sfun").innerHTML = steps.map(([l, v], i) => `<div class="${i === steps.length - 1 ? "best" : ""}"><b>${v}</b><span>${esc(l)}</span></div>`).join("<i>›</i>");
}

function weekly(sym) {
  if (CSRC.w[sym] || !BR || !BR.s[sym]) return;
  const [o, h, l, c, v] = BR.s[sym], d = BR.d, W = {o: [], h: [], l: [], c: [], v: []};
  let wk = null;
  d.forEach((ds, i) => {
    if (c[i] == null) return;
    const t = new Date(ds.replace(/(\d+) (\w+) (\d+)/, "$1 $2 20$3")); const key = Math.floor((t.getTime() / 864e5 + 3) / 7);
    if (key !== wk) { wk = key; W.o.push(o[i]); W.h.push(h[i]); W.l.push(l[i]); W.c.push(c[i]); W.v.push(v[i] || 0); }
    else { const j = W.c.length - 1; W.h[j] = Math.max(W.h[j], h[i]); W.l[j] = Math.min(W.l[j], l[i]); W.c[j] = c[i]; W.v[j] += v[i] || 0; }
  });
  CSRC.w[sym] = {...W, e10: emaS(W.c, 10), e21: emaS(W.c, 21), e50: emaS(W.c, 50), pv: null, dl: [d[0], d[d.length - 1]]};
}
function emaS(arr, n, seed) { const k = 2 / (n + 1); let e = seed ?? null; return arr.map(x => { if (x == null) return e; e = e == null ? x : x * k + e * (1 - k); return e; }); }
function daily(sym) {
  if (CH[sym] || !BR || !BR.s[sym]) return;
  const [o, h, l, c, v, s21, s50] = BR.s[sym], d = BR.d;
  CH[sym] = {o, h, l, c, v, e10: emaS(c, 10), e21: emaS(c, 21, s21), e50: emaS(c, 50, s50), pv: null, dl: [d[0], d[d.length - 1]]};
}

function drawOut() {
  const R = results();
  $("scount").textContent = R.length; $("rcount").textContent = R.length;
  drawFunnel(R.length);
  const show = R.slice(0, SHOW);
  if (!R.length) { $("out").innerHTML = '<p class="empty">No stock passes all these filters. Switch one off: the small number on each chip shows how many would pass with it.</p>'; $("smore").hidden = true; return; }
  if (VIEW === "table") {
    $("out").innerHTML = `<div class="scroll"><table class="mini"><thead><tr><th>#</th><th>Stock</th><th>Industry</th><th class="r">Price</th><th class="r">Today</th><th class="r">1 month</th><th class="r">RS</th><th class="r">RSI · MA</th><th>Stage</th><th class="r">From high</th><th class="r">Vol today</th><th class="r">Scans</th></tr></thead><tbody>${show.map((s, i) => { const p = P[s], sc = (IX[s] && IX[s][9] || []).length;
      return `<tr><td class="mut">${i + 1}</td><td><a href="${stockUrl(s)}"><b>${esc(s)}</b></a></td><td class="mut sm">${esc(p.group || "")}</td><td class="r">₹${n2(p.close)}</td><td class="r ${cls(p.chg)}">${pct(p.chg)}</td><td class="r ${cls(p.r21)}">${pct(p.r21)}</td><td class="r">${rsb(p.rs)}</td><td class="r">${(x => x ? `<span class="${x.v > x.ma ? "up" : "dn"}">${x.v.toFixed(0)} ${x.v > x.ma ? "▲" : "▼"}</span> <span class="mut">${x.ma.toFixed(0)}</span>` : "–")(rsiOf(s))}</td><td>${p.stage2 ? '<span class="tag k-ready">Stage 2</span>' : esc((p.stage || "").replace(/ \(.*\)/, ""))}</td><td class="r ${cls(p.from_high)}">${pct(p.from_high)}</td><td class="r">${p.vtoday != null ? p.vtoday.toFixed(1) + "×" : "–"}</td><td class="r">${sc || ""}</td></tr>`; }).join("")}</tbody></table></div>`;
  } else {
    BARSX = BARSX || BR;
    $("out").innerHTML = chartBar() + `<div class="cgrid">${show.map(s => { const p = P[s], pl = p.plan || p.ap, sc = (IX[s] && IX[s][9] || []).length;
      return `<article class="cg">
        <div class="cgh"><a href="${stockUrl(s)}"><b>${esc(s)}</b></a><span class="cgp">₹${n2(p.close)} <span class="${cls(p.chg)}">${pct(p.chg)}</span></span>${watchBtn(s)}</div>
        <div class="cgt">${rsb(p.rs)}${p.stage2 ? '<span class="tag k-ready">Stage 2</span>' : ""}<span class="tag">${pct(p.from_high)} from high</span>${(x => x ? `<span class="tag ${x.v > x.ma ? "ngood" : ""}" title="Daily RSI 14 and its 14-day average">RSI ${x.v.toFixed(0)} ${x.v > x.ma ? "▲" : "▼"} MA</span>` : "")(rsiOf(s))}${sc ? `<span class="tag">In ${sc} scan${sc > 1 ? "s" : ""}</span>` : ""}${(NW[s] || {}).neg ? '<span class="tag nbad">Bad news</span>' : (NW[s] || {}).pos ? '<span class="tag ngood">Good news</span>' : ""}</div>
        <div class="fig cgf" data-pro="1" data-sym="${esc(s)}"${pl && pl.entry ? ` data-pv="${pl.entry}"` : ""}></div>
        <div class="cgf2"><span class="mut sm">${esc(p.group || "")}</span><a class="sm" href="${tvUrl(s)}" target="_blank" rel="noopener">TradingView ↗</a></div>
      </article>`; }).join("")}</div>`;
    wireChartBar($("out"), () => redrawPro($("out")));
    (CHOPT.span > 125 ? loadBarsLong() : Promise.resolve()).then(() => watchCharts($("out")));
  }
  $("smore").hidden = R.length <= SHOW;
  $("smore").textContent = `Show more (${R.length - SHOW} left)`;
}
function redraw() { drawChips(); drawRec(); drawOut(); saveState(); const n = ON.size + ["fsec", "fgrp", "fsize"].filter(id => $(id).value).length; $("fon").textContent = n ? `(${n} on)` : ""; }

// state in the address bar, so a screen can be bookmarked or shared
function saveState() {
  const q = new URLSearchParams(); if (ON.size) q.set("f", ORDERED.filter(k => ON.has(k)).join(","));
  ["fsec", "fgrp", "fsize"].forEach(id => { if ($(id).value) q.set(id, $(id).value); });
  if (VIEW !== "charts") q.set("v", VIEW); if (TF !== "d") q.set("tf", TF);
  history.replaceState(null, "", q.toString() ? "#" + q.toString() : location.pathname);
}
function loadState() {
  const q = new URLSearchParams(location.hash.slice(1));
  (q.get("f") || "").split(",").filter(Boolean).forEach(k => { ON.add(k); ORDERED.push(k); });
  ["fsec", "fgrp", "fsize"].forEach(id => { if (q.get(id)) $(id).value = q.get(id); });
  VIEW = q.get("v") || "charts"; TF = q.get("tf") || "d";
}
const savedList = () => { try { return JSON.parse(store("msd-screens") || "[]"); } catch (e) { return []; } };
function applyKeys(keys, sel) { ON.clear(); ORDERED.length = 0; keys.forEach(k => { ON.add(k); ORDERED.push(k); }); ["fsec", "fgrp", "fsize"].forEach(id => $(id).value = (sel || {})[id] || ""); SHOW = 30; redraw(); }

// sector and industry lists: numbered by today's rank, or A-Z
let ORD = (() => { try { return store("msd-ord") || "rank"; } catch (e) { return "rank"; } })();
function fillLists() {
  const cnt = k => { const m = {}; ALL.forEach(s => { const v = P[s][k]; if (v) m[v] = (m[v] || 0) + 1; }); return m; };
  const SR = {}; (D.secrank || []).forEach(([n, r, w]) => SR[n] = {r, w});
  // industry ranks only (some small groups fall back to a sector-level rank, which would not compare)
  const GR = {}, ofMax = Math.max(0, ...ALL.map(s => (P[s].grp || {}).of || 0));
  ALL.forEach(s => { const g = P[s].grp; if (g && g.name && g.rank && g.of === ofMax) GR[g.name] = {r: g.rank, of: g.of}; });
  const mv = x => x && x.w && x.r ? (x.w > x.r ? ` ▲${x.w - x.r}` : x.w < x.r ? ` ▼${x.r - x.w}` : "") : "";
  const build = (id, counts, R, allLab) => {
    const keep = $(id).value;
    const names = Object.keys(counts).sort((a, b) => ORD === "az" ? a.localeCompare(b) : ((R[a] || {}).r ?? 999) - ((R[b] || {}).r ?? 999) || a.localeCompare(b));
    $(id).innerHTML = `<option value="">${allLab}</option>` + names.map(n => { const x = R[n];
      const lab = ORD === "az" ? `${n}${x ? `  · #${x.r}` : ""}` : `${x ? `#${x.r}  ` : "–  "}${n}`;
      return `<option value="${esc(n)}">${esc(lab)} (${counts[n]})${mv(x)}</option>`; }).join("");
    $(id).value = keep;
  };
  build("fsec", cnt("sector"), SR, "All sectors");
  build("fgrp", cnt("group"), GR, "All industries");
  document.querySelectorAll("[data-ord]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.ord === ORD)));
}
async function sBoot() {
  $("out").innerHTML = '<p class="empty">Loading all stocks…</p>';
  try {
    const g = u => fetch(u, {cache: "no-cache"}).then(r => r.json());
    const [p, i, b] = await Promise.all([g("data/stocks.json"), loadIndex(), g("data/bars.json")]);
    P = p; BR = b; (i.stocks || []).forEach(r => IX[r[0]] = r); SCN = i.scans || [];
    try { const n = await g("data/news.json"); Object.entries(n.tally || {}).forEach(([s, t]) => NW[s] = t); } catch (e) {}
  } catch (e) { $("out").innerHTML = '<p class="empty">Could not load the data. Try again in a minute.</p>'; return; }
  ALL = Object.keys(P);
  fillLists();
  if (matchMedia("(max-width:760px)").matches) $("fmore").open = false;   // on the phone, the charts come first
  loadState();
  if (!ON.size && !location.hash) applyKeys(["st2", "rs70", "liq"]);
  document.querySelectorAll("[data-v]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.v === VIEW)));
  document.querySelectorAll("[data-tf]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.tf === TF)));

  redraw();
}
$("recrow").addEventListener("click", e => {
  if (e.target.closest("[data-clr]")) { $("sreset").click(); return; }
  if (e.target.closest("[data-seg]")) { const del = k => { if (ON.has(k)) { ON.delete(k); ORDERED.splice(ORDERED.indexOf(k), 1); } };
    if (ON.has("fno")) { del("fno"); ON.add("nofno"); ORDERED.push("nofno"); } else if (ON.has("nofno")) del("nofno"); else { ON.add("fno"); ORDERED.push("fno"); }
    SHOW = 30; redraw(); return; }
  const b = e.target.closest("[data-k]"); if (!b) return; const k = b.dataset.k;
  if (ON.has(k)) { ON.delete(k); ORDERED.splice(ORDERED.indexOf(k), 1); } else { ON.add(k); ORDERED.push(k); } SHOW = 30; redraw(); });
$("chipgroups").addEventListener("click", e => { if (e.target.closest("[data-zt]")) { SHOWZERO = !SHOWZERO; store("msd-scr0", SHOWZERO ? "1" : ""); drawChips(); return; } });
$("chipgroups").addEventListener("click", e => { const b = e.target.closest("[data-k]"); if (!b) return; const k = b.dataset.k;
  if (ON.has(k)) { ON.delete(k); ORDERED.splice(ORDERED.indexOf(k), 1); } else { ON.add(k); ORDERED.push(k); } SHOW = 30; redraw(); });
$("presets").addEventListener("click", e => { const b = e.target.closest("[data-pre]"); if (b) applyKeys(PRESETS[+b.dataset.pre][1]); });
$("saved").addEventListener("click", e => {
  const d = e.target.closest("[data-del]"), b = e.target.closest("[data-sv]"), L = savedList();
  if (d) { L.splice(+d.dataset.del, 1); store("msd-screens", JSON.stringify(L)); drawChips(); return; }
  if (b) { const x = L[+b.dataset.sv]; applyKeys(x.k, x.sel); }
});
$("ssave").addEventListener("click", () => {
  if (!ON.size && !$("fsec").value && !$("fgrp").value && !$("fsize").value) { toast("Switch on a filter first"); return; }
  const n = prompt("Name this screen (for example: Pharma breakouts)"); if (!n) return;
  const L = savedList(); L.push({n: n.slice(0, 40), k: ORDERED.filter(k => ON.has(k)), sel: {fsec: $("fsec").value, fgrp: $("fgrp").value, fsize: $("fsize").value}});
  store("msd-screens", JSON.stringify(L)); drawChips(); toast("Saved on this device");
});
$("sreset").addEventListener("click", () => applyKeys([]));
["fsec", "fgrp", "fsize"].forEach(id => $(id).addEventListener("change", () => { SHOW = 30; redraw(); }));
$("ssort").addEventListener("change", drawOut);
$("smore").addEventListener("click", () => { SHOW += 30; drawOut(); });
document.querySelectorAll("[data-v]").forEach(b => b.addEventListener("click", () => { VIEW = b.dataset.v; document.querySelectorAll("[data-v]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawOut(); saveState(); }));
document.querySelectorAll("[data-tf]").forEach(b => b.addEventListener("click", () => { TF = b.dataset.tf; document.querySelectorAll("[data-tf]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawOut(); saveState(); }));
document.querySelectorAll("[data-ord]").forEach(b => b.addEventListener("click", () => { ORD = b.dataset.ord; store("msd-ord", ORD); fillLists(); }));
sBoot();
