const D = JSON.parse(document.getElementById("data").textContent || "{}");
const $ = id => document.getElementById(id);
const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; };
const n2 = x => x == null ? "–" : Number(x).toLocaleString("en-IN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const pct = (x, d = 1) => { if (x == null) return "–"; const t = Number(x).toFixed(d); return (+t === 0 ? Number(0).toFixed(d) : (x > 0 ? "+" : "") + t) + "%"; };
const cls = x => x == null ? "" : x > 0 ? "up" : x < 0 ? "dn" : "";
const inr = x => x == null ? "–" : "₹" + Math.round(x).toLocaleString("en-IN");
const rsb = v => v == null ? "" : `<span class="rsb ${v >= 80 ? "hi" : v >= 50 ? "mid" : "lo"}" title="RS rating, 1 to 99">RS ${v}</span>`;
const tvSym = s => "NSE:" + String(s).trim().replace(/[-&]/g, "_");
// one clean TradingView watchlist line: NSE:AAA,NSE:BBB (no spaces, no duplicates, same symbol mapping as the chart links)
const tvList = syms => [...new Set((syms || []).filter(Boolean).map(tvSym))].join(",");
const tvUrl = s => "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(tvSym(s));

// header bits
$("asof").textContent = D.asof_txt || "";
$("built").textContent = D.built_txt || "";
if (D.note) $("note").innerHTML = `<span class="note">${esc(D.note)}</span>`;
$("pills").innerHTML = `<span class="spill">${(D.n || 0).toLocaleString("en-IN")} stocks scanned</span>` +
  (D.counts ? `<span class="spill w">${D.counts.stage2} in Stage 2</span>` : "");
const page = document.documentElement.dataset.page;
const markNav = () => {
  const cur = page === "scans" && location.hash.startsWith("#most") ? "most" : page;
  document.querySelectorAll("[data-p]").forEach(a => { if (a.dataset.p === cur) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  if (document.querySelector("#morel [aria-current=page]")) $("morel").open = true;
};
markNav(); window.addEventListener("hashchange", markNav);

// theme
const root = document.documentElement, tb = $("theme");
const setT = t => { if (t) root.dataset.theme = t; tb.textContent = (root.dataset.theme === "dark" || (!root.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches)) ? "☀ Light" : "☾ Dark"; };
setT(root.dataset.theme);
tb.addEventListener("click", () => {
  const dark = root.dataset.theme === "dark" || (!root.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
  const t = dark ? "light" : "dark"; setT(t); store("msd-theme", t); redrawAll();
});

// toast + copy
let toastT;
function toast(msg) { const t = $("toast"); t.textContent = msg; t.style.display = "block"; clearTimeout(toastT); toastT = setTimeout(() => t.style.display = "none", 2600); }
async function copyText(t, okMsg) {
  let ok = false;
  try { await navigator.clipboard.writeText(t); ok = true; } catch (e) {
    try { const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;top:0;opacity:0"; document.body.appendChild(ta); ta.select(); ok = document.execCommand("copy"); ta.remove(); } catch (e2) {}
  }
  toast(ok ? (okMsg || "Copied") : "Copy was blocked here");
}

// account settings for quantity
const ACC = (() => { try { return Object.assign({cap: 500000, risk: 1}, JSON.parse(store("msd-acct") || "{}")); } catch (e) { return {cap: 500000, risk: 1}; } })();
// exposure link: the final mode (smaller of market condition and tested odds) caps the risk used for every quantity
const XMODE = (typeof D !== "undefined" && D && (D.xmode || D.mode || ((D.ap || {}).cycle || {}).mode)) || "half";
const capRisk = r => XMODE === "cash" ? 0 : XMODE === "half" ? Math.min(r, 0.5) : r;
// gap-chase guard: never pay more than entry + half of the planned risk (real risk then stays under 1.5x plan)
const maxBuy = p => p && p.entry > p.stop ? Math.round((p.entry + 0.5 * (p.entry - p.stop)) * 100) / 100 : null;
function qtyFor(p) {
  if (!p || !(p.entry > p.stop)) return null;
  const per = p.entry - p.stop;
  let q = Math.floor(ACC.cap * capRisk(ACC.risk) / 100 / per);
  q = Math.min(q, Math.floor(ACC.cap * 0.25 / p.entry));   // rule 2: at most 25% of capital in one stock
  return q > 0 ? q : 0;
}

// mini candlestick chart
const CH = D.charts || {}, CD = D.chart_dates || [];
const CSRC = {d: CH, w: D.charts_w || {}, m: D.charts_m || {}};
const drawn = new Set();
function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
function drawChart(el) {
  if (el.dataset.pro) return proChart(el);
  const sym = el.dataset.sym, ch = (CSRC[el.dataset.src || "d"] || CH)[sym]; if (!ch) { el.innerHTML = '<p class="empty" style="padding:10px">No chart data</p>'; return; }
  const W = el.clientWidth, H = el.clientHeight; if (!W || !H) return;
  const n = ch.c.length, padR = 52, padT = 8, volH = Math.round(H * 0.18), priceH = H - volH - padT - 14;
  let PL = []; try { PL = JSON.parse(el.dataset.lines || "[]"); } catch (e) {}
  const lines = [el.dataset.nopv ? null : ch.pv, +el.dataset.entry || null, +el.dataset.stop || null, ...PL.flatMap(q => [q[1], q[3]])].filter(x => x);
  const lo = Math.min(...ch.l.filter(x => x != null), ...lines), hi = Math.max(...ch.h.filter(x => x != null), ...lines);
  const y = p => padT + (hi - p) / (hi - lo || 1) * priceH;
  const bw = (W - padR) / n, cw = Math.max(1, bw * 0.62);
  const x = i => i * bw + bw / 2;
  const vmax = Math.max(...ch.v, 1);
  const up = css("--cu"), dn = css("--cd"), mut = css("--mut"), ink = css("--ink");
  let s = "";
  for (let i = 0; i < n; i++) {
    if (ch.c[i] == null) continue;
    const isUp = ch.c[i] >= (ch.o[i] ?? ch.c[i]), col = isUp ? up : dn;
    const top = y(Math.max(ch.o[i], ch.c[i])), bot = y(Math.min(ch.o[i], ch.c[i]));
    s += `<line x1="${x(i)}" x2="${x(i)}" y1="${y(ch.h[i])}" y2="${y(ch.l[i])}" stroke="${col}" stroke-width="1"/>`;
    s += `<rect x="${x(i) - cw / 2}" y="${top}" width="${cw}" height="${Math.max(1, bot - top)}" fill="${col}"/>`;
    const vh = ch.v[i] / vmax * volH;
    s += `<rect x="${x(i) - cw / 2}" y="${H - vh - 2}" width="${cw}" height="${vh}" fill="${col}" opacity=".45"/>`;
  }
  const path = arr => arr.map((p, i) => p == null ? "" : `${x(i)},${y(p)}`).filter(Boolean).join(" ");
  if (ch.ma) ch.ma.forEach(([lab, c, arr]) => { s += `<polyline points="${path(arr)}" fill="none" stroke="${css(c)}" stroke-width="1.6"/>`; });
  else [["e10", "--e10"], ["e21", "--e21"], ["e50", "--e50"]].forEach(([k, c]) => { s += `<polyline points="${path(ch[k])}" fill="none" stroke="${css(c)}" stroke-width="1.4"/>`; });
  const hline = (p, col, lab, dash) => { const yy = y(p); s += `<line x1="0" x2="${W - padR}" y1="${yy}" y2="${yy}" stroke="${col}" stroke-width="1.2" ${dash ? 'stroke-dasharray="4 3"' : ""}/>` +
    `<text x="${W - padR + 4}" y="${yy + 4}" font-size="10.5" font-family="JetBrains Mono,monospace" fill="${col}">${lab}</text>`; };
  const LC = {ch: "#7c5cd6", res: ink, sup: mut, old: dn};
  PL.forEach(([i0, y0, i1, y1, k]) => { s += `<line x1="${x(i0)}" x2="${x(i1)}" y1="${y(y0)}" y2="${y(y1)}" stroke="${LC[k] || ink}" stroke-width="1.6" ${k === "old" ? 'stroke-dasharray="2 3"' : k === "sup" ? 'stroke-dasharray="5 3"' : ""}/>`;
    if (k === "old") s += `<text x="${x(i0) + 2}" y="${y(y0) - 3}" font-size="10" font-family="JetBrains Mono,monospace" fill="${dn}">old high</text>`; });
  if (ch.pv && !el.dataset.nopv) hline(ch.pv, ink, ch.pv.toFixed(ch.pv < 100 ? 1 : 0), true);
  if (el.dataset.stop) hline(+el.dataset.stop, dn, "SL", false);
  if (el.dataset.entry && Math.abs(+el.dataset.entry - ch.pv) / ch.pv > 0.004) hline(+el.dataset.entry, up, "BUY", true);
  const last = ch.c[n - 1];
  const f0 = Math.max(0, ch.c.findIndex(v => v != null));
  s += `<text x="${x(f0) - bw / 2 + 4}" y="${H - volH - 6}" font-size="10" font-family="JetBrains Mono,monospace" fill="${mut}">${esc(ch.dl ? ch.dl[0] : (CD[Math.max(0, CD.length - n + f0)] || ""))}</text>`;
  s += `<text x="${W - padR - 4}" y="${H - volH - 6}" text-anchor="end" font-size="10" font-family="JetBrains Mono,monospace" fill="${mut}">${esc(ch.dl ? ch.dl[1] : (CD[CD.length - 1] || ""))} · ${last}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Price chart of ${esc(sym)}, last ${n} ${el.dataset.src === "w" ? "weeks" : el.dataset.src === "m" ? "months" : "days"}">${s}</svg>`;
}
const io = "IntersectionObserver" in window ? new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { drawChart(e.target); drawn.add(e.target); io.unobserve(e.target); } }), {rootMargin: "300px"}) : null;
function watchCharts(scope) { (scope || document).querySelectorAll(".fig[data-sym]").forEach(el => io ? io.observe(el) : drawChart(el)); }
function redrawAll() { drawn.forEach(el => { if (el.isConnected) drawChart(el); else drawn.delete(el); }); }
// Printing / saving as PDF: charts are drawn only when scrolled into view, so the ones never scrolled to came out blank.
// Draw every chart on the page before the print snapshot is taken.
function drawAllForPrint() { document.querySelectorAll(".fig[data-sym]").forEach(el => { if (el.querySelector("svg") || !el.clientWidth) return; try { drawChart(el); drawn.add(el); if (io) io.unobserve(el); } catch (e) {} }); }
window.addEventListener("beforeprint", drawAllForPrint);
try { matchMedia("print").addEventListener("change", e => { if (e.matches) drawAllForPrint(); }); } catch (e) {}
let rT; window.addEventListener("resize", () => { clearTimeout(rT); rT = setTimeout(redrawAll, 200); });
const legendFor = (a, b, extra) => `<div class="legend"><span><i style="background:var(--e10)"></i>${a}</span><span><i style="background:var(--e50)"></i>${b}</span>${extra ? `<span><i style="background:var(--ink);height:1px"></i>${extra}</span>` : ""}</div>`;
const chartLegend = '<div class="legend"><span><i style="background:var(--e10)"></i>10 EMA</span><span><i style="background:var(--e21)"></i>21 EMA</span><span><i style="background:var(--e50)"></i>50 EMA</span><span><i style="background:var(--ink);height:1px"></i>pivot</span></div>';

// small facts block shared by the cards
function facts(s) {
  const tight = s.rng10 == null ? "–" : s.rng10.toFixed(1) + "%";
  const vol = s.vdry == null ? "–" : s.vdry.toFixed(2) + "×";
  const del = s.deliv == null ? "–" : s.deliv + "%" + (s.deliv_avg ? ` <small style="color:var(--mut);font-weight:500">avg ${s.deliv_avg}</small>` : "");
  return `<dl class="facts">
    <div><dt>Close · today</dt><dd>${n2(s.close)} <span class="${cls(s.chg)}">${pct(s.chg)}</span></dd></div>
    <div><dt>From 52W high</dt><dd>${pct(s.from_high)}</dd></div>
    <div><dt>Last 10 days range</dt><dd>${tight}</dd></div>
    <div><dt>Volume (10d vs avg)</dt><dd>${vol}</dd></div>
    <div><dt>Trend straightness</dt><dd>${s.r2 == null ? "–" : s.r2.toFixed(2)}</dd></div>
    <div><dt>Delivery today</dt><dd>${del}</dd></div>
    <div><dt>1W · 1M</dt><dd><span class="${cls(s.r5)}">${pct(s.r5, 0)}</span> · <span class="${cls(s.r21)}">${pct(s.r21, 0)}</span></dd></div>
    <div><dt>Above EMAs</dt><dd>${s.above.length ? s.above.join(" · ") : "none"}</dd></div>
    <div><dt>Stage</dt><dd>${esc(s.stage.split(" (")[0])}</dd></div>
  </dl>`;
}

// sortable table helper
function table(el, cols, data, sortKey) {
  let key = sortKey, dir = -1;
  function draw() {
    const d = data.slice().sort((a, b) => ((a[key] ?? -1e9) > (b[key] ?? -1e9) ? 1 : (a[key] ?? -1e9) < (b[key] ?? -1e9) ? -1 : 0) * dir);
    el.innerHTML = `<thead><tr>${cols.map(c => `<th class="s ${c.r ? "r" : ""}" data-k="${c.k}">${c.t}${c.k === key ? (dir < 0 ? " ↓" : " ↑") : ""}</th>`).join("")}</tr></thead>` +
      `<tbody>${d.map(r => `<tr>${cols.map(c => `<td class="${c.r ? "r" : ""} ${c.cl ? c.cl(r) : ""}">${c.f ? c.f(r) : esc(r[c.k])}</td>`).join("")}</tr>`).join("")}</tbody>`;
  }
  el.addEventListener("click", ev => { const th = ev.target.closest("th[data-k]"); if (!th) return; const k = th.dataset.k; if (k === key) dir = -dir; else { key = k; dir = -1; } draw(); });
  draw();
}

// "Should you be trading?" verdict
const VD = {cash: ["■", "Cash", "Weak market. Most breakouts fail in this weather. Stay mostly in cash, protect capital and keep building your watchlist."],
  half: ["◆", "Half size", "Mixed market. Trade half size, only the cleanest setups in the top sectors, and book profits quicker."],
  full: ["▲", "Full size", "Strong market. Normal size on the best setups, add to winners and let them run."]};
function verdictHTML(v) {
  if (!v) return "";
  const run = (() => { let n = 0; for (let i = v.last.length - 1; i >= 0 && v.last[i] === v.now; i--) n++; return n; })();
  return `<div class="vd">${["cash", "half", "full"].map(k => `<div class="${k}${k === v.now ? " on" : ""}">${VD[k][0]} ${VD[k][1]}</div>`).join("")}</div>
    <p class="desc" style="margin:10px 0 0">${VD[v.now][2]}</p>
    <div class="vlast">Last ${v.last.length} days: ${v.last.map(k => `<i class="${k || "none"}" title="${k ? VD[k][1] : "no data"}"></i>`).join("")}<span>${VD[v.now][1]} for ${run} day${run === 1 ? "" : "s"} in a row</span></div>`;
}
// sector click-through: remember the sector, open the swing page filtered to it
document.addEventListener("click", e => { const a = e.target.closest("a[data-sector]"); if (a) { try { sessionStorage.setItem("msd-q", a.dataset.sector); } catch (x) {} } });


// ---------- search (any page): stocks, industries, scans, pages
const stockUrl = s => "stock.html#" + encodeURIComponent(s);
let SIDX = null;
async function loadIndex() {
  if (SIDX) return SIDX;
  try { const r = await fetch("data/index.json", {cache: "no-cache"}); SIDX = await r.json(); } catch (e) { SIDX = {stocks: [], scans: []}; }
  return SIDX;
}
const PAGES_ = [["A+ Today", "index.html"], ["Frozen System (forward test)", "forward.html"], ["Scans", "scans.html"], ["Screener", "screener.html"], ["Confluence map", "confluence.html"], ["Chart study", "study.html"], ["Momentum tracker", "momentum.html"], ["Market & sectors", "market.html"], ["Pattern guide", "scans.html#guide"],
  ["Positional (weekly)", "positional.html"], ["Investment (monthly)", "invest.html"],
  ["New IPOs", "ipos.html"], ["Fundamentals & news", "fundamentals.html"], ["Journal", "journal.html"]];

// ================= pro chart: one chart with a toolbar (D/W, 3M/6M/12M, Pivot, Darvas box, Fractal, EMAs, RSI)
// used by Chart study, the Screener chart grid and search. Settings are remembered on this device.
const CHOPT = (() => { const d = {tf: "d", span: 125, piv: false, dbox: false, frac: false, e10: true, e21: true, e50: true, e200: false, rsi: false};
  try { return Object.assign(d, JSON.parse(store("msd-chopt") || "{}")); } catch (e) { return d; } })();
let BARSL = null, BARSL_P = null;
function loadBarsLong() {
  if (BARSL) return Promise.resolve(BARSL);
  if (!BARSL_P) BARSL_P = fetch("data/bars_long.json", {cache: "no-cache"}).then(r => r.json()).then(j => BARSL = j).catch(() => BARSL = {d: [], s: {}});
  return BARSL_P;
}
function chartBar() {
  const b = (k, lab, cls_) => `<label class="cbx ${cls_ || ""}"><input type="checkbox" data-ck="${k}"${CHOPT[k] ? " checked" : ""}> ${lab}</label>`;
  const seg = (k, v, lab) => `<button type="button" class="${CHOPT[k] === v ? "on" : ""}" data-seg="${k}" data-v="${v}">${lab}</button>`;
  return `<div class="cbar"><span class="segb">${seg("tf", "d", "D")}${seg("tf", "w", "W")}</span><span class="segb">${seg("span", 63, "3M")}${seg("span", 125, "6M")}${seg("span", 250, "12M")}</span>` +
    b("piv", "Pivot") + b("dbox", "Darvas box") + b("frac", "Fractal") + b("e10", "10", "c10") + b("e21", "21", "c21") + b("e50", "50", "c50") + b("e200", "200", "c200") + b("rsi", "RSI") + `</div>`;
}
function wireChartBar(scope, redraw) {
  scope.querySelectorAll(".cbar").forEach(bar => {
    bar.addEventListener("change", e => { const k = e.target.dataset.ck; if (!k) return; CHOPT[k] = e.target.checked; store("msd-chopt", JSON.stringify(CHOPT)); syncBars(); redraw(); });
    bar.addEventListener("click", e => { const bt = e.target.closest("[data-seg]"); if (!bt) return; const k = bt.dataset.seg; CHOPT[k] = k === "span" ? +bt.dataset.v : bt.dataset.v;
      store("msd-chopt", JSON.stringify(CHOPT)); syncBars(); (CHOPT.span > 125 ? loadBarsLong() : Promise.resolve()).then(redraw); });
  });
}
function syncBars() { document.querySelectorAll(".cbar").forEach(bar => {
  bar.querySelectorAll("[data-ck]").forEach(i => i.checked = !!CHOPT[i.dataset.ck]);
  bar.querySelectorAll("[data-seg]").forEach(bt => bt.classList.toggle("on", String(CHOPT[bt.dataset.seg]) === bt.dataset.v)); }); }
function redrawPro(scope) { (scope || document).querySelectorAll(".fig[data-pro]").forEach(el => { if (el.dataset.drawn) proChart(el); }); }
const MON_ = {Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5, Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11};
const pdate = s => { const [d, m, y] = s.split(" "); return new Date(2000 + +y, MON_[m], +d); };
function emaArr(a, n, seed) { const k = 2 / (n + 1); let x = seed ?? null; return a.map(y => { if (y == null) return x; x = x == null ? y : y * k + x * (1 - k); return x; }); }
function rsiArr(c) { const r = c.map(() => null); let g = 0, l = 0, k = 0, prev = null, st = -1;
  for (let i = 0; i < c.length; i++) { if (c[i] == null) continue; if (prev == null) { prev = c[i]; st = i; continue; }
    const d = c[i] - prev; prev = c[i]; k++;
    if (k <= 14) { g += Math.max(d, 0); l += Math.max(-d, 0); if (k === 14) { g /= 14; l /= 14; r[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l); } }
    else { g = (g * 13 + Math.max(d, 0)) / 14; l = (l * 13 + Math.max(-d, 0)) / 14; r[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l); } }
  return r; }
function seriesFor(sym) {
  const src = CHOPT.span > 125 && BARSL && BARSL.s[sym] ? BARSL : BARSX;
  if (!src || !src.s || !src.s[sym]) return null;
  let [o, h, l, c, v, s21, s50, s200] = src.s[sym], d = src.d;
  let e10 = emaArr(c, 10), e21 = emaArr(c, 21, s21), e50 = emaArr(c, 50, s50), e200 = emaArr(c, 200, s200);
  if (CHOPT.tf === "w") {                          // weekly candles built from the daily ones
    const W = []; let cur = null;
    d.forEach((ds, i) => { if (c[i] == null) return; const dt = pdate(ds), wk = Math.floor((dt - new Date(2000, 0, 3)) / 6048e5);
      if (!cur || cur.wk !== wk) { cur = {wk, d: ds, o: o[i], h: h[i], l: l[i], c: c[i], v: v[i]}; W.push(cur); }
      else { cur.h = Math.max(cur.h, h[i]); cur.l = Math.min(cur.l, l[i]); cur.c = c[i]; cur.v += v[i]; cur.d = ds; } });
    o = W.map(x => x.o); h = W.map(x => x.h); l = W.map(x => x.l); c = W.map(x => x.c); v = W.map(x => x.v); d = W.map(x => x.d);
    e10 = emaArr(c, 10); e21 = emaArr(c, 21); e50 = emaArr(c, 50); e200 = c.map(() => null);
  }
  const rsi = rsiArr(c);
  const n = CHOPT.tf === "w" ? Math.round(CHOPT.span / 5) : CHOPT.span, a = Math.max(0, c.length - n);
  const cut = x => x.slice(a);
  return {o: cut(o), h: cut(h), l: cut(l), c: cut(c), v: cut(v), d: cut(d), e10: cut(e10), e21: cut(e21), e50: cut(e50), e200: cut(e200), rsi: cut(rsi), full: {h, l, c}, a};
}
function darvasBoxes(h, l) {          // a new high not beaten for 3 bars = box top; lowest low that then holds 3 bars = bottom
  const out = []; let i = 3;
  while (i < h.length - 3) {
    const look = h.slice(Math.max(0, i - 20), i);
    if (h[i] != null && h[i] >= Math.max(...look.filter(x => x != null)) && h[i + 1] <= h[i] && h[i + 2] <= h[i] && h[i + 3] <= h[i]) {
      const top = h[i]; let bot = Math.min(l[i + 1], l[i + 2], l[i + 3]), j = i + 4, end = null;
      while (j < h.length) { if (h[j] > top || l[j] < bot) { end = j; break; } j++; }
      out.push([i, end == null ? h.length - 1 : end, top, bot, end != null && h[end] > top ? "up" : end != null ? "dn" : "live"]);
      i = end == null ? h.length : end;
    } else i++;
  }
  return out;
}
function proChart(el) {
  const sym = el.dataset.sym, S = seriesFor(sym);
  if (!S) { el.innerHTML = '<p class="empty" style="padding:10px">No chart data</p>'; return; }
  el.dataset.drawn = "1";
  const W = el.clientWidth, H = el.clientHeight; if (!W || !H) return;
  const n = S.c.length, padR = 54, padT = 8, rsiH = CHOPT.rsi ? Math.round(H * 0.2) : 0, volH = Math.round(H * 0.14), priceH = H - volH - rsiH - padT - 16;
  const extra = [+el.dataset.pv || null, +el.dataset.lo || null];
  let pv = null;
  if (CHOPT.piv) { const i = n - 2; if (i >= 0) { const P = (S.h[i] + S.l[i] + S.c[i]) / 3; pv = {P, R1: 2 * P - S.l[i], S1: 2 * P - S.h[i]}; } }
  const vals = [...S.h, ...S.l].filter(x => x != null).concat(extra.filter(x => x));
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const y = p => padT + (hi - p) / (hi - lo || 1) * priceH;
  const bw = (W - padR) / n, cw = Math.max(1, bw * 0.62), x = i => i * bw + bw / 2;
  const vmax = Math.max(...S.v, 1), up = css("--cu"), dn = css("--cd"), mut = css("--mut"), ink = css("--ink");
  const fy = v => v.toFixed(v < 100 ? 1 : 0);
  let s = "";
  if (CHOPT.dbox) darvasBoxes(S.h, S.l).forEach(([i0, i1, t, b, k]) => { s += `<rect x="${x(i0) - bw / 2}" y="${y(t)}" width="${(i1 - i0 + 1) * bw}" height="${Math.max(1, y(b) - y(t))}" fill="${k === "up" ? up : k === "dn" ? dn : "#7c5cd6"}" opacity=".10" stroke="${k === "up" ? up : k === "dn" ? dn : "#7c5cd6"}" stroke-opacity=".55"/>`; });
  for (let i = 0; i < n; i++) {
    if (S.c[i] == null) continue;
    const col = S.c[i] >= (S.o[i] ?? S.c[i]) ? up : dn, top = y(Math.max(S.o[i], S.c[i])), bot = y(Math.min(S.o[i], S.c[i]));
    s += `<line x1="${x(i)}" x2="${x(i)}" y1="${y(S.h[i])}" y2="${y(S.l[i])}" stroke="${col}"/><rect x="${x(i) - cw / 2}" y="${top}" width="${cw}" height="${Math.max(1, bot - top)}" fill="${col}"/>`;
    const vh = S.v[i] / vmax * volH; s += `<rect x="${x(i) - cw / 2}" y="${padT + priceH + 14 + (volH - vh)}" width="${cw}" height="${vh}" fill="${col}" opacity=".4"/>`;
  }
  const path = arr => arr.map((p, i) => p == null ? "" : `${x(i)},${y(p)}`).filter(Boolean).join(" ");
  [["e10", "--e10"], ["e21", "--e21"], ["e50", "--e50"], ["e200", "--e200"]].forEach(([k, c]) => { if (CHOPT[k] && S[k].some(z => z != null)) s += `<polyline points="${path(S[k].map(z => z == null || z < lo || z > hi ? null : z))}" fill="none" stroke="${css(c) || "#9b6bd6"}" stroke-width="1.4"/>`; });
  if (CHOPT.frac) {                                 // 5-bar fractals; the last unbroken up-fractal is the breakout level
    let lvl = null;
    for (let i = 2; i < n - 2; i++) {
      const hh = S.h[i], ll = S.l[i]; if (hh == null) continue;
      if (hh > S.h[i - 1] && hh > S.h[i - 2] && hh >= S.h[i + 1] && hh >= S.h[i + 2]) { s += `<path d="M${x(i) - 3} ${y(hh) - 4}l3 -5l3 5z" fill="${up}"/>`; lvl = [i, hh]; }
      if (ll < S.l[i - 1] && ll < S.l[i - 2] && ll <= S.l[i + 1] && ll <= S.l[i + 2]) s += `<path d="M${x(i) - 3} ${y(ll) + 4}l3 5l3 -5z" fill="${dn}"/>`;
      if (lvl && S.c[i] > lvl[1] && i > lvl[0]) lvl = null;
    }
    if (lvl && S.c[n - 1] <= lvl[1]) s += `<line x1="${x(lvl[0])}" x2="${W - padR}" y1="${y(lvl[1])}" y2="${y(lvl[1])}" stroke="${up}" stroke-dasharray="2 3"/><text x="${W - padR + 4}" y="${y(lvl[1]) + 4}" font-size="10" fill="${up}">F ${fy(lvl[1])}</text>`;
  }
  const hline = (p, col, lab, dash, from) => { if (p == null || p < lo * 0.97 || p > hi * 1.03) return; const yy = y(p); s += `<line x1="${from == null ? 0 : x(from)}" x2="${W - padR}" y1="${yy}" y2="${yy}" stroke="${col}" stroke-width="1.1" ${dash ? 'stroke-dasharray="4 3"' : ""}/><text x="${W - padR + 4}" y="${yy + 4}" font-size="10" font-family="JetBrains Mono,monospace" fill="${col}">${lab}</text>`; };
  if (pv) { hline(pv.P, "#c08a1e", "P " + fy(pv.P), true, n - 10); hline(pv.R1, up, "R1", true, n - 10); hline(pv.S1, dn, "S1", true, n - 10); }
  if (+el.dataset.pv) hline(+el.dataset.pv, ink, "▲ " + fy(+el.dataset.pv), true);
  if (+el.dataset.lo) hline(+el.dataset.lo, mut, "base", true, Math.max(0, n - 40));
  if (CHOPT.rsi) {
    const top = H - rsiH, ry = r => top + 4 + (100 - r) / 100 * (rsiH - 8);
    const ma = S.rsi.map((r, i) => { const w = S.rsi.slice(Math.max(0, i - 13), i + 1).filter(z => z != null); return w.length === 14 ? w.reduce((a, b) => a + b, 0) / 14 : null; });
    const rp = a => a.map((r, i) => r == null ? "" : `${x(i)},${ry(r)}`).filter(Boolean).join(" ");
    s += `<line x1="0" x2="${W - padR}" y1="${top}" y2="${top}" stroke="${mut}" stroke-opacity=".3"/>` + [30, 70].map(k => `<line x1="0" x2="${W - padR}" y1="${ry(k)}" y2="${ry(k)}" stroke="${mut}" stroke-dasharray="2 4" stroke-opacity=".6"/>`).join("") +
      `<polyline points="${rp(S.rsi)}" fill="none" stroke="#7c5cd6" stroke-width="1.3"/><polyline points="${rp(ma)}" fill="none" stroke="#c08a1e" stroke-width="1.1"/>` +
      `<text x="${W - padR + 4}" y="${top + 12}" font-size="10" fill="#7c5cd6">RSI ${S.rsi[n - 1] != null ? S.rsi[n - 1].toFixed(0) : "–"}</text>`;
  }
  s += `<text x="4" y="${padT + priceH + 11}" font-size="10" font-family="JetBrains Mono,monospace" fill="${mut}">${esc(S.d[0] || "")}</text><text x="${W - padR - 4}" y="${padT + priceH + 11}" text-anchor="end" font-size="10" font-family="JetBrains Mono,monospace" fill="${mut}">${esc(S.d[n - 1] || "")} · ${S.c[n - 1]}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${CHOPT.tf === "w" ? "Weekly" : "Daily"} chart of ${esc(sym)}">${s}</svg>`;
}

// ================= "Reason to look": anything unusual happening in a stock (used by search and the stock page)
let PROFX = null, CONFX = null, BARSX = null, ACCX = null;
async function loadLook(withBars) {
  const g = u => fetch(u, {cache: "no-cache"}).then(r => r.ok ? r.json() : null).catch(() => null);
  if (!PROFX) PROFX = typeof PROF !== "undefined" && PROF ? PROF : await g("data/stocks.json");
  if (!CONFX) { CONFX = await g("data/confluence.json"); if (!CONFX || CONFX.failed) CONFX = {stocks: {}}; }
  if (!ACCX) { ACCX = await g("data/accum.json"); if (!ACCX || ACCX.failed) ACCX = {rows: [], flags: []}; }
  await loadNewsX();
  if (withBars && !BARSX) BARSX = typeof BARS !== "undefined" && BARS ? BARS : await g("data/bars.json");
}
function lookReasons(sym) {
  const P = (PROFX || {})[sym], out = [];
  if (!P) return out;
  const add = (k, ic, t) => out.push({k, ic, t});
  const e = P.ema || {}, cf = ((CONFX || {}).stocks || {})[sym];
  // big investors (last 30 days)
  const cut = new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10);
  ((NEWSX || {}).moves || []).filter(m => (m.syms || []).includes(sym) && m.w.slice(0, 10) >= cut).slice(0, 3).forEach(m =>
    add(m.act.startsWith("Sold") ? "warn" : m.act.startsWith("Bought") ? "good" : "info", "◈",
      `${m.inv} ${m.act.startsWith("Sold") ? "sold" : m.act.startsWith("Bought") ? "bought" : "in the news"}${m.val ? ` ₹${m.val.toLocaleString("en-IN")} Cr` : ""} on ${new Date(m.w.replace(" ", "T")).toLocaleDateString("en-IN", {day: "numeric", month: "short"})}${m.kind && m.kind !== "News" ? ` (${m.kind.toLowerCase()})` : ""}`));
  // news this week
  const t = ((NEWSX || {}).tally || {})[sym];
  if (t && t.neg) add("bad", "!", `Bad news this week: ${t.types.filter(x => x).slice(0, 2).join(", ") || "check the Fundamentals tab"}`);
  else if (t && t.pos) add("good", "✦", `Good news this week: ${t.types.slice(0, 2).join(", ")}`);
  // price and volume today
  if (P.vtoday >= 2) add("good", "▮", `Volume today ${P.vtoday.toFixed(1)}× normal`);
  if (P.deliv != null && P.deliv_avg && P.deliv >= P.deliv_avg * 1.5 && P.deliv >= 30) add("good", "▣", `Delivery ${P.deliv.toFixed(0)}% today vs usual ${P.deliv_avg.toFixed(0)}%: buyers taking shares home`);
  if (P.chg >= 4) add("info", "▲", `Up ${P.chg.toFixed(1)}% today`);
  if (P.chg <= -4) add("bad", "▼", `Down ${Math.abs(P.chg).toFixed(1)}% today`);
  // trend and strength
  if (P.from_high >= -1) add("good", "⤒", "At a 52-week high");
  else if (P.from_high >= -5) add("info", "⤒", `Within ${Math.abs(P.from_high).toFixed(1)}% of its 52-week high`);
  if (P.rsd >= 8) add("good", "↗", `RS rising fast: up ${P.rsd} points this week (now ${P.rs})`);
  else if (P.rs >= 80) add("info", "★", `RS ${P.rs}: one of the market's leaders`);
  if (P.rng10 != null && P.rng10 <= 8 && P.vdry != null && P.vdry <= 0.7) add("good", "⇔", `Coiling: last 10 days moved only ${P.rng10.toFixed(1)}%, volume ${P.vdry.toFixed(2)}× normal`);
  if (P.stage2 && e.e50 != null && e.e50 >= -1 && e.e50 <= 2) add("info", "⌇", "Testing its rising 50-day line");
  if (e.e50 != null && e.e50 < 0 && P.stage2) add("bad", "⌇", "Closed under its 50-day line");
  if (e.e200 != null && e.e200 >= 0 && e.e200 <= 3 && !P.stage2) add("info", "⌇", "Just above its 200-day line: possible turn from a long base");
  // what our lists say
  const ac = ((ACCX || {}).rows || []).find(r => r.s === sym), op = ((ACCX || {}).flags || []).find(r => r.s === sym);
  if (ac && ac.conf) add("good", "▲", `Accumulation confirmed: up-day volume ${ac.updn}× down-day, delivery ${ac.d20}% (was ${ac.d60}%), setup: ${ac.setup}`);
  else if (ac && ac.score >= 6) add("info", "▲", `Accumulation score ${ac.score}/7 (not confirmed yet)`);
  if (op) add("bad", "!", "Operator warning: " + op.why[0]);
  if (cf && cf.o === "conf") add("good", "◎", `Confirmed in ${cf.L.length} of 8 Confluence lists`);
  else if (cf && cf.o === "near") add("info", "◎", "One list away from Confluence confirmed");
  if (cf && cf.w && cf.w.length) cf.w.forEach(w => add("bad", "!", w));
  if (P.ap) add(P.ap[0] === "A+" ? "good" : "info", "A+", P.ap[0] === "A+" ? "On today's A+ list" : "A+ near miss today");
  // NSE price band (circuit limit)
  if (P.locked) add("bad", "🔒", `Locked at its ${P.locked.band}% ${P.locked.side === "up" ? "upper" : "lower"} circuit today (${P.locked.chg > 0 ? "+" : ""}${P.locked.chg}%): left out of the buy lists`);
  if (P.band != null && P.band <= 5) add(P.band <= 2 ? "bad" : "warn", "⚠", `Price band only ${P.band}% a day: stops may not fill and exits can be trapped. Size small or skip.`);
  else if (P.band != null) add("info", "⇳", `NSE price band ${P.band}% a day`);
  else if (P.fno) add("info", "⇳", "F&O stock: no fixed price band");
  if (P.brem) add("bad", "!", `NSE surveillance: ${P.brem}`);
  return out;
}
function lookBox(sym, full) {
  const R = lookReasons(sym);
  const order = {bad: 0, good: 1, warn: 2, info: 3};
  R.sort((a, b) => order[a.k] - order[b.k]);
  return `<div class="look"><div class="lookh"><b>Reason to look</b> <small>${R.length ? R.length + " thing" + (R.length > 1 ? "s" : "") + " happening" : "nothing unusual today"}</small></div>
    ${R.length ? `<ul>${R.slice(0, full ? 20 : 6).map(r => `<li class="lk ${r.k}"><i>${esc(r.ic)}</i>${esc(r.t)}</li>`).join("")}</ul>` : ""}
    <p class="fine">A reason to study the chart, not a reason to buy. Your rules decide.</p></div>`;
}
function lookChart(sym) {
  if (!BARSX || !BARSX.s || !BARSX.s[sym]) return "";
  if (typeof CH !== "undefined" && !CH[sym]) {
    const [o, h, l, c, v, s21, s50] = BARSX.s[sym], d = BARSX.d;
    const em = (a, n, seed) => { const k = 2 / (n + 1); let x = seed ?? null; return a.map(y => { if (y == null) return x; x = x == null ? y : y * k + x * (1 - k); return x; }); };
    CH[sym] = {o, h, l, c, v, e10: em(c, 10), e21: em(c, 21, s21), e50: em(c, 50, s50), pv: null, dl: [d[0], d[d.length - 1]]};
  }
  return chartBar() + `<div class="fig look-fig" data-pro="1" data-sym="${esc(sym)}"></div>`;
}
// fundamental news for the search box (data/news.json, loaded on first search)
let NEWSX = null;
async function loadNewsX() {
  if (NEWSX) return NEWSX;
  try { const r = await fetch("data/news.json", {cache: "no-cache"}); NEWSX = await r.json(); if (NEWSX.failed) NEWSX = {items: []}; } catch (e) { NEWSX = {items: []}; }
  return NEWSX;
}
const NLAB = {pos: "Positive", neg: "Negative", sec: "Sector news", neu: "Neutral", rev: "Read yourself"};
function newsVerdict(xs) {
  const c = {pos: 0, neg: 0, rev: 0}; xs.forEach(x => { if (c[x.l] != null) c[x.l]++; });
  if (c.neg && c.pos) return ["warn", "Mixed news: be careful", `${c.pos} good, ${c.neg} bad this week`];
  if (c.neg) return ["bad", "Careful: bad news this week", `${c.neg} negative item${c.neg > 1 ? "s" : ""}`];
  if (c.pos) return ["good", "Good news this week", `${c.pos} positive item${c.pos > 1 ? "s" : ""}`];
  if (c.rev) return ["warn", "News to read yourself", "the rules could not judge it"];
  if (xs.length) return ["neu", "Only neutral news", "nothing that changes the business"];
  return ["neu", "No business news this week", "nothing found in filings or news"];
}
function newsLines(xs, n) {
  const order = {neg: 0, pos: 1, rev: 2, sec: 3, neu: 4};
  return xs.slice().sort((a, b) => order[a.l] - order[b.l] || (b.w > a.w ? 1 : -1)).slice(0, n).map(x =>
    `<div class="nbl"><span class="fl ${x.l}">${NLAB[x.l]}</span>${x.ty ? `<b>${esc(x.ty)}</b>` : ""}${x.y && x.y.length ? ` <small>${esc(x.y.slice(0, 2).join(", "))}</small>` : ""}
     ${x.u ? `<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>` : `<span>${esc(x.t)}</span>`}
     ${x.c && (x.l === "pos" || x.l === "neg") ? `<small class="nck">Check: ${esc(x.c)}</small>` : ""}</div>`).join("");
}
function newsBoxStock(sym) {
  if (!NEWSX) return `<div class="nbox neu"><p>Loading fundamental news…</p></div>`;
  const xs = (NEWSX.items || []).filter(x => (x.y || []).includes(sym));
  const [k, head, sub] = newsVerdict(xs);
  return `<div class="nbox ${k}"><div class="sbh"><b>Fundamentals</b> ${esc(head)} <small>· ${esc(sub)}</small></div>
    ${newsLines(xs, 3)}<div class="sbc"><a class="sbchip" href="fundamentals.html#q=${encodeURIComponent(sym)}">All news for ${esc(sym)} →</a></div></div>`;
}
function newsBoxGroup(g, I) {
  if (!NEWSX) return "";
  const syms = new Set(I.stocks.filter(r => r[2] === g).map(r => r[0]));
  const xs = (NEWSX.items || []).filter(x => (x.y || []).some(s => syms.has(s)) && x.l !== "neu");
  const good = new Set(), bad = new Set();
  xs.forEach(x => x.y.forEach(s => { if (syms.has(s)) { if (x.l === "pos") good.add(s); if (x.l === "neg") bad.add(s); } }));
  const k = bad.size > good.size ? "bad" : good.size ? "good" : "neu";
  return `<div class="nbox ${k}"><div class="sbh"><b>${esc(g)}</b> news this week <small>· ${good.size} stock${good.size === 1 ? "" : "s"} with good news, ${bad.size} with bad news</small></div>
    ${xs.length ? newsLines(xs, 4) : "<p>No business news this week for stocks in this group.</p>"}</div>`;
}
function openSearch() {
  $("sov").hidden = false; $("sq").value = ""; $("sq").focus(); runSearch(""); loadIndex().then(() => runSearch($("sq").value)); loadNewsX().then(() => runSearch($("sq").value)); loadLook(true).then(() => runSearch($("sq").value));
}
function closeSearch() { $("sov").hidden = true; }
// which of today's scans a stock is in (core scans first), shown as a box at the top of the results
function scanBox(r, I) {
  const byId = Object.fromEntries((I.scans || []).map(x => [x.id, x]));
  const ids = (r[9] || []).filter(id => byId[id] && !byId[id].m).sort((a, b) => (byId[b].core ? 1 : 0) - (byId[a].core ? 1 : 0));
  const chips = ids.map(id => { const x = byId[id], st = x.st && x.st[r[0]], stn = st && x.stn ? x.stn[st] : "";
    return `<a class="sbchip${x.core ? " core" : ""}" href="scans.html#${esc(id)}${st ? "/" + st : ""}">${esc(x.name)}${stn ? ` · <b>${esc(stn)}</b>` : ""}</a>`; }).join("");
  return `<div class="sbox2 ${ids.length ? (ids.length > 1 ? "multi" : "one") : "none"}"><div class="sbh"><b>${esc(r[0])}</b>
    ${ids.length ? `is in <b>${ids.length}</b> of today's scan${ids.length > 1 ? "s" : ""}${ids.length > 1 ? " (more lists = stronger confirmation)" : ""}` : "is <b>not in any scan</b> today"}
    <span class="sbp">${r[5] != null ? "₹" + n2(r[5]) : ""} <i class="${cls(r[6])}">${pct(r[6])}</i></span></div>
    ${ids.length ? `<div class="sbc">${chips}</div>` : `<p>It didn't pass the checks of any list (uptrend, RS 70+, healthy group, stop within 8%, not stretched). Open its full info page to see which checks it fails.</p>`}
    <div class="sbc"><a class="sbchip go" href="${stockUrl(r[0])}">Full info →</a></div></div>`;
}
// forgiving search: ignores spaces, dots and "Ltd", and allows a small spelling slip
// ("gravescotton" finds GREAVESCOT, Greaves Cotton Ltd.)
const sq_ = s => (s || "").toLowerCase().replace(/\b(ltd|limited|the|india|co|corp|corporation|company)\b/g, "").replace(/[^a-z0-9]/g, "");
function editDist(a, b) {
  const m = a.length, n = b.length; if (!m) return n; if (!n) return m;
  let pp = null, prev = Array.from({length: n + 1}, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (pp && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) cur[j] = Math.min(cur[j], pp[j - 2] + 1);  // swapped letters
    }
    pp = prev; prev = cur;
  }
  return prev[n];
}
function fuzzyStocks(q, rows) {
  const k = sq_(q), allow = Math.max(1, Math.floor(k.length / 5)), sc = [];
  for (const r of rows) {
    const sym = r[0].toLowerCase(), nm = sq_(r[1]);
    let d = Math.min(editDist(k, sym), nm ? editDist(k, nm.slice(0, k.length)) : 99, nm ? editDist(k, nm.slice(0, k.length + 1)) : 99,
                     nm ? editDist(k, nm.slice(0, Math.max(1, k.length - 1))) : 99);
    if (nm && nm.includes(k)) d = 0;
    if (d <= allow) sc.push([d, r]);
  }
  return sc.sort((a, b) => a[0] - b[0]).slice(0, 8).map(x => x[1]);
}
function runSearch(q) {
  q = q.trim().toLowerCase();
  const I = SIDX || {stocks: [], scans: []}, out = [];
  const hit = t => (t || "").toLowerCase().includes(q);
  if (!q) {
    out.push(`<h4>Scans</h4>` + I.scans.filter(x => x.n).slice(0, 8).map(x => `<a href="scans.html#${esc(x.id)}"><b>${esc(x.name)}</b><small>${esc(x.cat)}</small><span>${x.n} stocks</span></a>`).join(""));
    out.push(`<h4>Pages</h4>` + PAGES_.map(p => `<a href="${p[1]}"><b>${esc(p[0])}</b></a>`).join(""));
  } else {
    let st = I.stocks.filter(r => r[0].toLowerCase().startsWith(q)).concat(I.stocks.filter(r => !r[0].toLowerCase().startsWith(q) && (hit(r[0]) || hit(r[1])))).slice(0, 25);
    let guess = false;
    if (!st.length && q.replace(/[^a-z0-9]/g, "").length >= 3) { st = fuzzyStocks(q, I.stocks); guess = st.length > 0; }
    if (guess) out.push(`<p class="fine" style="padding:8px 14px 0">No exact match for “${esc(q)}”. Did you mean:</p>`);
    if (st.length) {
      const exact = st.find(r => r[0].toLowerCase() === q) || (st.length === 1 || st[0][0].toLowerCase().startsWith(q) ? st[0] : null);
      if (exact) out.push(`<div class="sbox2 lookwrap">${PROFX ? lookBox(exact[0]) : '<p class="fine">Loading what is happening…</p>'}${BARSX ? lookChart(exact[0]) : ""}</div>` + scanBox(exact, I) + newsBoxStock(exact[0]));
      const live = new Set((I.scans || []).filter(x => !x.m).map(x => x.id));
      out.push(`<h4>Stocks</h4>` + st.map(r => { const k = (r[9] || []).filter(id => live.has(id)).length;
        return `<a href="${stockUrl(r[0])}"><b>${esc(r[0])}</b><small>${esc(r[1])} · ${esc(r[2])}</small><span>${r[3] ? "Stage 2 · " : ""}RS ${r[4] ?? "–"}${k ? ` · <i class="inscan">${k} scan${k > 1 ? "s" : ""}</i>` : ""}</span></a>`; }).join(""));
    }
    const grp = [...new Set(I.stocks.map(r => r[2]))].filter(g => hit(g)).slice(0, 6);
    if (grp.length && !st.length && NEWSX) {               // news for the matching groups: groups that have news first
      const has = g => (NEWSX.items || []).some(x => x.l !== "neu" && (x.y || []).some(s => (I.stocks.find(r => r[0] === s) || [])[2] === g));
      const withNews = grp.filter(has);
      out.push(withNews.length ? withNews.slice(0, 2).map(g => newsBoxGroup(g, I)).join("") : `<div class="nbox neu"><p>No business news this week for stocks in these groups.</p></div>`);
    }
    if (grp.length) out.push(`<h4>Industries</h4>` + grp.map(g => { const n = I.stocks.filter(r => r[2] === g).length; return `<a href="scans.html#grp=${encodeURIComponent(g)}"><b>${esc(g)}</b><small>all its stocks</small><span>${n} stocks</span></a>`; }).join(""));
    const sc = I.scans.filter(x => hit(x.name) || hit(x.cat));
    if (sc.length) out.push(`<h4>Scans</h4>` + sc.map(x => `<a href="scans.html#${esc(x.id)}"><b>${esc(x.name)}</b><small>${esc(x.cat)}</small><span>${x.n} stocks</span></a>`).join(""));
    const pg = PAGES_.filter(p => hit(p[0]));
    if (pg.length) out.push(`<h4>Pages</h4>` + pg.map(p => `<a href="${p[1]}"><b>${esc(p[0])}</b></a>`).join(""));
    if (!out.length) out.push(`<p class="empty" style="padding:14px">Nothing found for “${esc(q)}”.${SIDX && !SIDX.stocks.length ? " The search list could not be loaded." : ""}</p>`);
  }
  $("sres").innerHTML = out.join("");
  wireChartBar($("sres"), () => redrawPro($("sres")));
  (CHOPT.span > 125 ? loadBarsLong() : Promise.resolve()).then(() => watchCharts($("sres")));
}
$("srchbtn").addEventListener("click", openSearch);
document.querySelectorAll("[data-search]").forEach(a => a.addEventListener("click", e => { e.preventDefault(); openSearch(); }));
$("sclose").addEventListener("click", closeSearch);
$("sov").addEventListener("click", e => { if (e.target === $("sov")) closeSearch(); });
$("sq").addEventListener("input", e => runSearch(e.target.value));
$("sq").addEventListener("keydown", e => {
  if (e.key === "Escape") closeSearch();
  if (e.key === "Enter") { const a = $("sres").querySelector("a"); if (a) { location.href = a.getAttribute("href"); closeSearch(); } }
});
$("sres").addEventListener("click", e => { if (e.target.closest("a")) setTimeout(closeSearch, 50); });
document.addEventListener("keydown", e => { if ((e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); openSearch(); } });


// ================= layout v2: menu, "on this page", hide sections, tools =================
const side = $("side"), scrim = $("scrim");
function openMenu() { side.classList.add("open"); scrim.hidden = false; }
function closeMenu() { side.classList.remove("open"); scrim.hidden = true; }
$("menubtn").addEventListener("click", openMenu);
$("sidex").addEventListener("click", closeMenu);
scrim.addEventListener("click", closeMenu);
document.querySelectorAll("[data-menu]").forEach(a => a.addEventListener("click", e => { e.preventDefault(); openMenu(); }));
side.addEventListener("click", e => { if (e.target.closest("a[href^='#'], .sub button") && innerWidth < 1000) closeMenu(); });

// hidden sections, remembered per page
const HID = (() => { try { return JSON.parse(store("msd-hide") || "{}"); } catch (e) { return {}; } })();
const hidSet = new Set(HID[page] || []);
function saveHid() { HID[page] = [...hidSet]; store("msd-hide", JSON.stringify(HID)); $("unhide").hidden = !hidSet.size;
  $("unhide").textContent = hidSet.size ? `Unhide all sections (${hidSet.size})` : "Unhide all sections";
  document.querySelectorAll("#onpage a").forEach(a => a.classList.toggle("off", hidSet.has(a.getAttribute("href").slice(1)))); }
function setHidden(sec, on) {
  sec.classList.toggle("hid", on);
  const b = sec.querySelector(".sh > .hide"); if (b) { b.textContent = on ? "Show" : "Hide"; b.setAttribute("aria-expanded", String(!on)); }
  if (on) hidSet.add(sec.id); else hidSet.delete(sec.id);
}
function addHideButtons() {
  document.querySelectorAll(".page section.sec[id]").forEach(sec => {
    const sh = sec.querySelector(":scope > .sh"); if (!sh || sh.querySelector(":scope > .hide")) return;
    const b = document.createElement("button"); b.type = "button"; b.className = "hide"; b.textContent = "Hide"; b.setAttribute("aria-expanded", "true");
    b.setAttribute("aria-label", "Hide or show this section"); sh.appendChild(b);
    if (hidSet.has(sec.id)) setHidden(sec, true);
  });
  saveHid();
}
document.addEventListener("click", e => {
  const b = e.target.closest(".sh > .hide"); if (!b) return;
  const sec = b.closest("section"); setHidden(sec, !sec.classList.contains("hid")); saveHid();
});
$("unhide").addEventListener("click", () => { document.querySelectorAll("section.sec.hid").forEach(s => setHidden(s, false)); hidSet.clear(); saveHid(); toast("All sections are showing again"); });

// "On this page": from the page's own jump links if it has them, otherwise from the section headings
function buildOnPage() {
  const nav = $("onpage"), J = document.querySelector(".page nav.jump");
  let items = [];
  if (J) items = [...J.querySelectorAll("a")].filter(a => a.getAttribute("href").startsWith("#") && document.getElementById(a.getAttribute("href").slice(1)))
    .map(a => [a.getAttribute("href").slice(1), a.textContent.replace(/^\d+ · /, "")]);
  else items = [...document.querySelectorAll(".page section.sec[id]")].filter(s => !s.hidden).map(s => {
    const h = s.querySelector("h2"); if (!h) return null;
    const t = [...h.childNodes].filter(n => n.nodeType === 3 || !n.classList || !n.classList.contains("cnt")).map(n => n.textContent).join("").trim();
    return [s.id, t.length > 34 ? t.slice(0, 32) + "…" : t]; }).filter(x => x && x[1]);
  if (!items.length) { nav.remove(); $("onh").remove(); return; }
  nav.innerHTML = items.map(([id, t]) => `<a href="#${esc(id)}">${esc(t)}</a>`).join("");
  if ("IntersectionObserver" in window) {
    const vis = new Map();
    const spy = new IntersectionObserver(es => { es.forEach(e => vis.set(e.target.id, e.isIntersecting ? e.boundingClientRect.top : null));
      const cur = items.map(i => i[0]).find(id => vis.get(id) != null);
      nav.querySelectorAll("a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + cur)); }, {rootMargin: "-10% 0px -60% 0px"});
    items.forEach(([id]) => spy.observe(document.getElementById(id)));
  }
}
setTimeout(() => { addHideButtons(); buildOnPage(); }, 0);

// ---------- chart links: TradingView, Dhan, Zerodha Kite
let BKIDS = null, bkLoading = null;
function loadIds() { if (BKIDS) return Promise.resolve(BKIDS); if (!bkLoading) bkLoading = fetch("data/ids.json").then(r => r.ok ? r.json() : {}).catch(() => ({})).then(x => (BKIDS = x)); return bkLoading; }
const bkUrl = (kind, sym, ids) => {
  const id = (ids || {})[sym] || [];
  if (kind === "kite") return id[0] ? `https://kite.zerodha.com/chart/ext/tvc/NSE/${encodeURIComponent(sym)}/${id[0]}` : null;
  return "https://charts.dhan.co/?symbol=" + encodeURIComponent(id[1] ? `NSEE${id[1]}:${sym}` : `NSE:${sym}`);
};
const chartLinks = (sym, cl = "pill sm") => `<a class="${cl}" href="${tvUrl(sym)}" target="_blank" rel="noopener" data-bkd="1">TradingView</a><a class="${cl} bk" href="${tvUrl(sym)}" data-bkd="1" data-bk="dhan" data-sym="${esc(sym)}" target="_blank" rel="noopener">Dhan</a><a class="${cl} bk" href="${tvUrl(sym)}" data-bkd="1" data-bk="kite" data-sym="${esc(sym)}" target="_blank" rel="noopener">Zerodha</a>`;
// every TradingView button on any page gets Dhan and Zerodha buttons beside it
function addBrokerButtons(scope) {
  (scope || document).querySelectorAll("a.pill[href*='tradingview.com/chart']:not([data-bkd])").forEach(a => {
    a.dataset.bkd = "1";
    const m = decodeURIComponent(a.href).match(/NSE:([^&]+)/); if (!m) return;
    const sym = m[1].replace(/_/g, "-");
    a.insertAdjacentHTML("afterend", `<a class="${a.className} bk" href="${a.href}" data-bkd="1" data-bk="dhan" data-sym="${esc(sym)}" target="_blank" rel="noopener">Dhan</a><a class="${a.className} bk" href="${a.href}" data-bkd="1" data-bk="kite" data-sym="${esc(sym)}" target="_blank" rel="noopener">Zerodha</a>`);
  });
}
new MutationObserver(() => addBrokerButtons()).observe(document.querySelector(".page"), {childList: true, subtree: true});
setTimeout(addBrokerButtons, 0);
document.addEventListener("pointerover", e => { if (e.target.closest && e.target.closest("[data-bk]")) loadIds(); }, {passive: true});
document.addEventListener("click", e => {
  const a = e.target.closest("[data-bk]"); if (!a) return;
  e.preventDefault();
  const sym = a.dataset.sym, kind = a.dataset.bk;
  const go = ids => { const u = bkUrl(kind, sym, ids);
    if (!u) { toast(`No Zerodha chart id for ${sym}. Opening TradingView instead.`); return a.href; }
    if (kind === "dhan" && !(ids[sym] || [])[1]) toast(`${sym}: opening Dhan by symbol`);
    return u; };
  if (BKIDS) { window.open(go(BKIDS), "_blank", "noopener"); return; }
  const w = window.open("about:blank", "_blank");
  loadIds().then(ids => { const u = go(ids); if (w) { w.opener = null; w.location.href = u; } else location.href = u; });
});

// ---------- watchlist (kept on this phone or computer)
let WL = (() => { try { return JSON.parse(store("msd-watch") || "[]"); } catch (e) { return []; } })();
const inWL = s => WL.includes(s);
function saveWL() { store("msd-watch", JSON.stringify(WL)); $("wcount").textContent = WL.length || "";
  document.querySelectorAll("[data-watch]").forEach(b => { const on = inWL(b.dataset.watch); b.setAttribute("aria-pressed", String(on)); b.textContent = on ? "★ Watching" : "☆ Watch"; });
  if (!$("tpanel").hidden && $("tpanel").dataset.tool === "watch") drawWatch(); }
const watchBtn = s => `<button type="button" class="wbtn" data-watch="${esc(s)}" aria-pressed="${inWL(s)}">${inWL(s) ? "★ Watching" : "☆ Watch"}</button>`;
function toggleWL(s) { s = s.toUpperCase().trim(); if (!s) return; WL = inWL(s) ? WL.filter(x => x !== s) : [...WL, s]; saveWL(); toast(inWL(s) ? `${s} added to your watchlist` : `${s} removed from your watchlist`); }
document.addEventListener("click", e => { const b = e.target.closest("[data-watch]"); if (b) { e.preventDefault(); e.stopPropagation(); toggleWL(b.dataset.watch); } }, true);
new MutationObserver(() => document.querySelectorAll("[data-watch]").forEach(b => { const on = inWL(b.dataset.watch); if (b.getAttribute("aria-pressed") !== String(on)) b.setAttribute("aria-pressed", String(on)); }))
  .observe(document.body, {childList: true, subtree: true});
$("wcount").textContent = WL.length || "";

// ---------- tool panel
function openTool(k) {
  if (k === "find") { closeMenu(); openSearch(); return; }
  const P = $("tpanel"); P.hidden = false; P.dataset.tool = k; closeMenu();
  $("ttitle").textContent = k === "watch" ? "My watchlist" : "Position size";
  if (k === "watch") drawWatch(); else drawSize();
}
function closeTool() { $("tpanel").hidden = true; }
document.querySelectorAll("[data-tool]").forEach(b => b.addEventListener("click", () => openTool(b.dataset.tool)));
// "Size this trade" buttons: open the size tool here, filled with that stock's buy price and stop
document.addEventListener("click", e => {
  const a = e.target.closest('a[href="#size"]'); if (!a) return;
  e.preventDefault();
  setTimeout(() => {
    openTool("size");
    try { const z = JSON.parse(sessionStorage.getItem("msd-size") || "null"); sessionStorage.removeItem("msd-size");
      if (z && $("pe")) { $("pe").value = z.entry; $("ps").value = z.stop; $("pe").dispatchEvent(new Event("input")); } } catch (x) {}
  }, 0);
});
$("tclose").addEventListener("click", closeTool);
$("tpanel").addEventListener("click", e => { if (e.target === $("tpanel")) closeTool(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") { closeTool(); closeMenu(); } });

async function drawWatch() {
  const B = $("tbody");
  B.innerHTML = `<form class="wadd" id="wform"><input id="win" list="wdl" placeholder="Add a stock, e.g. BEL" autocomplete="off" spellcheck="false"><button class="pill" type="submit">Add</button></form><datalist id="wdl"></datalist><div class="wl" id="wl"><p class="empty">Loading prices…</p></div>
    <p class="fine">Saved on this phone or computer only. Tap ☆ Watch on any stock page or scan to add it.</p>`;
  $("wform").addEventListener("submit", e => { e.preventDefault(); const v = $("win").value.trim().toUpperCase(); if (v && !inWL(v)) toggleWL(v); $("win").value = ""; });
  const I = await loadIndex(), M = Object.fromEntries((I.stocks || []).map(r => [r[0], r]));
  $("wdl").innerHTML = (I.stocks || []).slice(0, 3000).map(r => `<option value="${esc(r[0])}">${esc(r[1])}</option>`).join("");
  $("wl").innerHTML = WL.length ? WL.map(s => { const r = M[s];
    return `<div class="wr"><a class="ws" href="${stockUrl(s)}">${esc(s)}</a><small>${r ? `${esc(r[2])} · ${r[3] ? "Stage 2 · " : ""}RS ${r[4] ?? "–"}${r[8] != null ? ` · ${pct(r[8])} from high` : ""}` : "not in today's liquid list"}</small>
      <span class="wp">${r && r[5] != null ? "₹" + n2(r[5]) : "–"}<i class="${cls(r && r[6])}">${r ? pct(r[6]) + " today" : ""}</i><i class="${cls(r && r[7])}">${r && r[7] != null ? pct(r[7]) + " 1W" : ""}</i></span>
      <button type="button" class="wx" data-wx="${esc(s)}" aria-label="Remove ${esc(s)}">✕</button></div>`; }).join("")
    + `<div class="acts"><button class="pill sm" type="button" id="wcopy">Copy for TradingView</button></div>`
    : '<p class="empty">Your watchlist is empty. Add a stock above.</p>';
  $("wl").onclick = e => { const x = e.target.closest("[data-wx]"); if (x) toggleWL(x.dataset.wx); if (e.target.id === "wcopy") copyText(tvList(WL), "Watchlist copied"); };
}
const MAXPOS = 0.25;      // largest position, as a share of capital (rule 2)
// money at risk in open journal trades (a stop at or above the buy price counts as zero)
function openRisk() {
  let J = []; try { J = JSON.parse(store("msd-journal") || "[]"); } catch (e) {}
  const O = J.filter(t => t.exit == null || t.exit === "");
  const rk = O.reduce((a, t) => a + Math.max(0, (+t.entry - +t.stop) * +t.qty || 0), 0);
  return {n: O.length, rk, pct: ACC.cap > 0 ? rk / ACC.cap * 100 : 0};
}
function drawSize() {
  const B = $("tbody");
  B.innerHTML = `<div class="tf">
    <label>My capital (₹)<input id="pc" type="number" inputmode="numeric" min="0" step="any" value="${ACC.cap}"></label>
    <label>Risk per trade<select id="pr"><option value="0.25">0.25%</option><option value="0.5">0.5%</option><option value="0.75">0.75%</option><option value="1">1%</option></select></label>
    <label>Planned buy price (₹)<input id="pe" type="number" inputmode="decimal" min="0" step="any" placeholder="e.g. 412.5"></label>
    <label>Stop loss (₹)<input id="ps" type="number" inputmode="decimal" min="0" step="any" placeholder="e.g. 389"></label>
    <label>Actual fill price (₹, optional)<input id="pf" type="number" inputmode="decimal" min="0" step="any" placeholder="if it opened higher"></label></div>
    <div class="tout" id="pout"></div>
    <p class="fine">Your rules: risk 0.5–1% of capital on a trade, keep each position between 10% and 25% of capital, and never more than 5% at risk across all open trades. Today's exposure caps the risk: Full = your setting, Half = 0.5% at most, Quarter or Cash = no new trades.</p>`;
  $("pr").value = [0.25, 0.5, 0.75, 1].includes(+ACC.risk) ? String(+ACC.risk) : "1";
  const calc = () => {
    const cap = +$("pc").value || 0, r = +$("pr").value, e = +$("pe").value, st = +$("ps").value, fill = +$("pf").value || 0;
    ACC.cap = cap; ACC.risk = r; store("msd-acct", JSON.stringify({cap, risk: r}));
    const notes = [];
    const rr = capRisk(r), planning = rr === 0;
    if (planning) notes.push(["warn", `Today's exposure is ${XMODE === "cash" ? "Cash / Quarter" : XMODE}: no new trades. The numbers below use 0.5% risk for planning only.`]);
    else if (rr < r) notes.push(["warn", `Today's exposure is Half: risk capped at ${rr}% (your setting is ${r}%).`]);
    if (!(e > 0 && st > 0)) { $("pout").innerHTML = notes.map(([c, x]) => `<p class="${c}" style="grid-column:1/-1;margin:0">${esc(x)}</p>`).join("") + '<p class="empty" style="grid-column:1/-1">Type a buy price and a stop loss.</p>'; return; }
    if (st >= e) { $("pout").innerHTML = '<p class="warn" style="grid-column:1/-1">The stop must be below the buy price.</p>'; return; }
    if (!(cap > 0)) { $("pout").innerHTML = '<p class="warn" style="grid-column:1/-1">Type your capital first.</p>'; return; }
    const useR = planning ? 0.5 : rr, per = e - st, sp = per / e * 100, mb = maxBuy({entry: e, stop: st});
    let q = Math.floor(cap * useR / 100 / per);
    if (q * e > cap * MAXPOS) { q = Math.floor(cap * MAXPOS / e); notes.push(["fine", "Capped at 25% of capital (your largest position)."]); }
    if (q <= 0) notes.push(["warn", `0 shares: one share (₹${n2(e)}) already risks more than ${useR}% of ₹${Math.round(cap).toLocaleString("en-IN")}, or is over 25% of capital. Skip it or use a tighter stop.`]);
    const pos = q * e / cap * 100;
    if (q > 0 && pos < 10) notes.push(["warn", `Only ${pos.toFixed(0)}% of capital: the stop (${sp.toFixed(1)}%) is wide for your 10% minimum position.`]);
    if (sp < 1.5) notes.push(["warn", "A stop under 1.5% is likely to be hit by normal noise."]);
    let fillBox = "";
    if (fill > 0) {
      if (fill <= st) notes.push(["warn", `Fill ₹${n2(fill)} is at or below the stop: the setup has already failed. Don't buy.`]);
      else {
        const per2 = fill - st, risk2 = q * per2, q2 = Math.min(Math.floor(cap * useR / 100 / per2), Math.floor(cap * MAXPOS / fill));
        const over = fill > mb;
        fillBox = `<div class="${over ? "fillbad" : ""}" style="grid-column:1/-1"><span>At your fill of ₹${n2(fill)}</span><b>${over ? "Above the max buy price: skip or wait for a pullback" : "Inside the plan"}</b>
          <span>With ${q.toLocaleString("en-IN")} shares the risk becomes ${inr(risk2)} = ${(risk2 / cap * 100).toFixed(2)}% of capital (planned ${useR}%). To keep the planned risk, buy <b>${Math.max(0, q2).toLocaleString("en-IN")}</b> shares.</span></div>`;
        if (over) notes.push(["warn", `Fill is ${((fill / e - 1) * 100).toFixed(1)}% above the planned price, past the max buy price ₹${n2(mb)}: the risk grew ${(per2 / per).toFixed(1)}×.`]);
      }
    }
    $("pout").innerHTML = `<div class="big"><span>Buy this many shares${planning ? " (planning only)" : ""}</span><b>${q.toLocaleString("en-IN")}</b></div>
      <div><span>Position</span><b>${inr(q * e)}</b><span>${pos.toFixed(1)}% of capital</span></div>
      <div><span>Money at risk</span><b>${inr(q * per)}</b><span>${(q * per / cap * 100).toFixed(2)}% of capital</span></div>
      <div><span>Stop distance</span><b>${sp.toFixed(1)}%</b><span>₹${n2(per)} a share</span></div>
      <div><span>Don't buy above</span><b>₹${n2(mb)}</b><span>entry + half the risk</span></div>
      <div><span>Targets 2R · 3R</span><b style="font-size:16px">₹${n2(e + 2 * per)}</b><span>₹${n2(e + 3 * per)}</span></div>
      ${fillBox}
      ${(() => { const o = openRisk(), after = o.pct + q * per / cap * 100;
        return `<p class="${after > 5.05 ? "warn" : "fine"}" style="grid-column:1/-1;margin:0">Open trades in your journal already risk <b>${o.pct.toFixed(2)}%</b> (${o.n} trade${o.n === 1 ? "" : "s"}). With this one: <b>${after.toFixed(2)}%</b> of capital${after > 5.05 ? " — over your 5% total limit. Wait until a trade closes or its stop reaches the buy price." : " — within your 5% limit ✓"}</p>`; })()}
      ${notes.map(([c, x]) => `<p class="${c}" style="grid-column:1/-1;margin:0">${esc(x)}</p>`).join("")}`;
  };
  B.querySelectorAll("input,select").forEach(x => x.addEventListener("input", calc)); calc();
}

// ================= rotating trading quotes (a new one every 90 seconds) =================
const QUOTES = [
  ["The first principle is that you must not fool yourself, and you are the easiest person to fool.", "Richard Feynman"],
  ["The investor's chief problem, and even his worst enemy, is likely to be himself.", "Benjamin Graham"],
  ["Win or lose, everybody gets what they want out of the market.", "Ed Seykota"],
  ["We suffer more often in imagination than in reality.", "Seneca"],
  ["Men are disturbed not by things, but by the views which they take of things.", "Epictetus"],
  ["Nothing in life is as important as you think it is when you are thinking about it.", "Daniel Kahneman"],
  ["Ignorance more frequently begets confidence than does knowledge.", "Charles Darwin"],
  ["Anything can happen.", "Mark Douglas"],
  ["Every moment in the market is unique.", "Mark Douglas"],
  ["When you genuinely accept the risks, you will be at peace with any outcome.", "Mark Douglas"],
  ["In the stock market, the most important organ is the stomach.", "Peter Lynch"],
  ["Being too far ahead of your time is indistinguishable from being wrong.", "Howard Marks"],
  ["Confidence is not 'I will profit on this trade.' Confidence is 'I will be fine if I don't profit from this trade.'", "Yvan Byeajee"],
  ["In investing, what is comfortable is rarely profitable.", "Robert Arnott"],
  ["The desire for constant action irrespective of underlying conditions is responsible for many losses in Wall Street.", "Edwin Lefèvre, Reminiscences of a Stock Operator"],
  ["The stock market is a device for transferring money from the impatient to the patient.", "Warren Buffett"],
  ["The key to trading success is emotional discipline. If intelligence were the key, a lot more people would be making money trading.", "Victor Sperandeo"],
  ["Detach your self-worth from your P&L.", "Unknown"],
  ["Revenge trading is the fastest way to turn a bad day into a blown account.", "Unknown"],
  ["Losers average losers.", "Paul Tudor Jones"],
  ["Don't focus on making money; focus on protecting what you have.", "Paul Tudor Jones"],
  ["Every day I assume every position I have is wrong.", "Paul Tudor Jones"],
  ["I know where I'm getting out before I get in.", "Bruce Kovner"],
  ["Undertrade, undertrade, undertrade.", "Bruce Kovner"],
  ["If you don't bet, you can't win. If you lose all your chips, you can't bet.", "Larry Hite"],
  ["If you do not manage the risk, eventually they will carry you out.", "Larry Hite"],
  ["Never risk more than 1% of your total equity in any one trade. By risking 1%, I am indifferent to any individual trade.", "Larry Hite"],
  ["The elements of good trading are: cutting losses, cutting losses, and cutting losses.", "Ed Seykota"],
  ["If you can't take a small loss, sooner or later you will take the mother of all losses.", "Ed Seykota"],
  ["The whole secret to winning in the stock market is to lose the least amount possible when you're not right.", "William O'Neil"],
  ["Letting losses run is the most serious mistake made by most investors.", "William O'Neil"],
  ["What seems too high and risky to the majority generally goes higher, and what seems low and cheap generally goes lower.", "William O'Neil"],
  ["Money cannot consistently be made trading every day or every week during the year.", "Jesse Livermore"],
  ["There is a time to go long, a time to go short, and a time to go fishing.", "Jesse Livermore"],
  ["Do not anticipate and move without market confirmation. Being a little late in your trade is your insurance that you are right or wrong.", "Jesse Livermore"],
  ["It never was my thinking that made the big money for me. It always was my sitting.", "Edwin Lefèvre, Reminiscences of a Stock Operator"],
  ["Keep records of your trading results.", "Linda Bradford Raschke"],
  ["You can't predict. You can prepare.", "Howard Marks"],
  ["It's not whether you're right or wrong, but how much you make when you're right and how much you lose when you're wrong.", "George Soros"],
  ["The goal of a successful trader is to make the best trades. Money is secondary.", "Alexander Elder"],
  ["Do more of what works and less of what doesn't.", "Steve Clark"],
  ["Respect the market. Have an open mind. Know what to stake. Know when to take a loss. Be responsible.", "Rakesh Jhunjhunwala"],
  ["Plan your trade, and trade your plan.", "Unknown"],
  ["Your first loss is your best loss.", "Unknown"],
  ["Cut your losses short and let your profits run.", "Unknown (old market saying)"],
  ["Trade what you see, not what you think.", "Unknown"],
  ["Cash is a position.", "Unknown"],
  ["Never catch a falling knife.", "Unknown"],
  ["Never let a winner turn into a loser.", "Unknown"],
  ["When in doubt, stay out.", "Unknown"],
  ["Amateurs think about how much they can make. Professionals think about how much they could lose.", "Unknown"],
  ["Sizing your position properly is more important than your entry signal.", "Unknown"],
  ["Survive first, thrive second.", "Unknown"],
  ["A stop-loss is not an admission of defeat; it is an insurance policy.", "Unknown"],
  ["You don't need to trade every day; you need to trade the right setups.", "Unknown"],
  ["Rule No. 1: Never lose money. Rule No. 2: Never forget rule No. 1.", "Warren Buffett"],
  ["Price is what you pay. Value is what you get.", "Benjamin Graham, as quoted by Warren Buffett"],
  ["It's far better to buy a wonderful company at a fair price than a fair company at a wonderful price.", "Warren Buffett"],
  ["Our favorite holding period is forever.", "Warren Buffett"],
  ["Time is the friend of the wonderful business.", "Warren Buffett"],
  ["Risk comes from not knowing what you're doing.", "Warren Buffett"],
  ["The size of your circle of competence is not very important; knowing its boundaries, however, is vital.", "Warren Buffett"],
  ["Wide diversification is only required when investors do not understand what they are doing.", "Warren Buffett"],
  ["Investment is most intelligent when it is most businesslike.", "Benjamin Graham"],
  ["The intelligent investor is a realist who sells to optimists and buys from pessimists.", "Benjamin Graham"],
  ["Know what you own, and know why you own it.", "Peter Lynch"],
  ["Behind every stock there's a company. Find out what it's doing.", "Peter Lynch"],
  ["Never invest in any idea you can't illustrate with a crayon.", "Peter Lynch"],
  ["Far more money has been lost by investors preparing for corrections than has been lost in the corrections themselves.", "Peter Lynch"],
  ["Wealth is what you don't see.", "Morgan Housel"],
  ["Saving money is the gap between your ego and your income.", "Morgan Housel"],
  ["Value investing is risk aversion.", "Seth Klarman"],
  ["Don't just do something, stand there.", "John C. Bogle"],
  ["Beware of little expenses; a small leak will sink a great ship.", "Benjamin Franklin"],
  ["An investment in knowledge pays the best interest.", "Benjamin Franklin"],
  ["Investing should be more like watching paint dry or watching grass grow. If you want excitement, take $800 and go to Las Vegas.", "Paul Samuelson"],
  ["The big money is not in the buying and selling, but in the waiting.", "Charlie Munger"],
  ["Compound interest is the eighth wonder of the world. He who understands it, earns it; he who doesn't, pays it.", "Unknown (often credited to Albert Einstein)"],
  ["Only price pays.", "Brian Shannon"],
  ["The trend is your friend, except at the end when it bends.", "Ed Seykota"],
  ["Market action discounts everything.", "John J. Murphy"],
  ["Determine the trend and follow it.", "John J. Murphy"],
  ["Buy dips if the trend is up. Sell rallies if the trend is down.", "John J. Murphy"],
  ["Volume precedes price.", "Joseph Granville"],
  ["Volume must confirm the trend.", "Dow Theory principle"],
  ["There are no good or bad stocks. There are only rising and falling stocks.", "Nicolas Darvas"],
  ["The bigger the base, the higher in space.", "Unknown"],
  ["From failed moves come fast moves.", "Unknown"],
  ["Price has memory: old resistance becomes new support, and old support becomes new resistance.", "Unknown"],
  ["Higher time frames show the tide; lower time frames only show the waves.", "Unknown"],
  ["Breakouts without volume are traps waiting to spring.", "Unknown"],
  ["Be fearful when others are greedy, and greedy when others are fearful.", "Warren Buffett"],
  ["You only learn who has been swimming naked when the tide goes out.", "Warren Buffett"],
  ["Forecasts may tell you a great deal about the forecaster; they tell you nothing about the future.", "Warren Buffett"],
  ["The four most dangerous words in investing are: 'This time it's different.'", "Sir John Templeton"],
  ["Bull markets are born on pessimism, grow on skepticism, mature on optimism and die on euphoria.", "Sir John Templeton"],
  ["In the short run, the market is a voting machine, but in the long run it is a weighing machine.", "Benjamin Graham"],
  ["The market can stay irrational longer than you can stay solvent.", "Attributed to John Maynard Keynes"],
  ["The market is never wrong; opinions often are.", "Jesse Livermore"],
  ["There is nothing new in Wall Street. Whatever happens in the stock market today has happened before and will happen again.", "Edwin Lefèvre, Reminiscences of a Stock Operator"],
  ["Don't try to buy at the bottom and sell at the top. It can't be done, except by liars.", "Bernard Baruch"],
  ["Stocks are bought on expectations, not facts.", "Gerald M. Loeb"],
  ["The stock doesn't know you own it.", "Adam Smith (George Goodman)"],
  ["The stock market takes the stairs up and the elevator down.", "Unknown"],
  ["Bulls make money, bears make money, pigs get slaughtered.", "Unknown (old market saying)"],
  ["Bull markets climb a wall of worry; bear markets slide down a slope of hope.", "Unknown"],
  ["Nobody rings a bell at the top.", "Unknown"],
  ["History doesn't repeat itself, but it often rhymes.", "Unknown (often credited to Mark Twain)"],
];
(function quoteBar() {
  const head = document.querySelector("header.mast");
  if (!head) return;
  const box = document.createElement("div");
  box.className = "qbar"; box.setAttribute("role", "note"); box.setAttribute("aria-live", "polite");
  head.after(box);
  let i = Math.floor(Math.random() * QUOTES.length), timer = null;
  const off = () => store("msd-quotes") === "off";
  function show() {
    if (off()) { box.innerHTML = `<button type="button" class="qon" id="qon">❝ Show trading quotes</button>`; return; }
    const [t, a] = QUOTES[i % QUOTES.length];
    box.innerHTML = `<span class="qm" aria-hidden="true">❝</span><blockquote class="qt"><p>${esc(t)}</p><cite>— ${esc(a)}</cite></blockquote>
      <span class="qbtns"><button type="button" class="qb" data-q="prev" aria-label="Previous quote">‹</button><button type="button" class="qb" data-q="next" aria-label="Next quote">›</button><button type="button" class="qb" data-q="off" aria-label="Hide quotes" title="Hide quotes">✕</button></span>`;
    box.classList.remove("qin"); void box.offsetWidth; box.classList.add("qin");
  }
  function restart() { clearInterval(timer); if (!off()) timer = setInterval(() => { if (!document.hidden) { i++; show(); } }, 90000); }
  box.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.id === "qon") { store("msd-quotes", "on"); show(); restart(); return; }
    const q = b.dataset.q;
    if (q === "next") i++; else if (q === "prev") i = (i - 1 + QUOTES.length) % QUOTES.length;
    else if (q === "off") { store("msd-quotes", "off"); clearInterval(timer); }
    show(); if (q !== "off") restart();
  });
  show(); restart();
})();

// exposure pill in the page header (data/regime.json)
fetch("data/regime.json", {cache: "no-cache"}).then(r => r.json()).then(R => {
  const p = document.getElementById("pills"); if (!p || isFail(R) || R.level == null) return;
  const L = R.final ?? R.level, lab = R.final_label || R.label, c = L === 100 ? "up" : L === 50 ? "" : "dn";
  p.insertAdjacentHTML("afterbegin", `<a class="pill rgpill ${c}" href="market.html#trade" title="Unproven: this exposure ladder did not hold up in honest testing. For study only, not for sizing. ${esc(R.final_why || R.why)}">Exposure: <b>${esc(lab)}</b> (${L}%) <small>· unproven</small></a>`);
}).catch(() => {});

// ================= data health: a failed part says so; stale or partial data shows a banner on every page
const failNote = j => `<p class="warn" style="margin:6px 0">This part failed in the last update (${esc((j && j.error) || "unknown error")}). It is not showing old numbers; it comes back after the next good run.</p>`;
const isFail = j => !!(j && j.failed);
fetch("data/status.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).then(S => {
  if (!S) return;
  const probs = S.problems || [];
  if (!probs.length) return;
  const mast = document.querySelector(".mast");
  const sev = S.stale || probs.some(p => /failed|refused/.test(p)) ? "bad" : "warn";
  const html = `<div class="dbanner ${sev}" role="status"><b>${S.stale ? "⚠ Data may be out of date" : "⚠ Data check"}</b>
    <ul>${probs.map(p => `<li>${esc(p)}</li>`).join("")}</ul><span class="mut">Checked ${esc((S.built || "").replace("T", " "))} IST · latest data ${esc(S.asof)}</span></div>`;
  if (mast) mast.insertAdjacentHTML("afterend", html); else document.body.insertAdjacentHTML("afterbegin", html);
}).catch(() => {});


// ================= price bands (circuit limits): a badge next to every stock link (data/bands.json)
let BANDX = null;
const bandBadge = s => {
  if (!BANDX) return "";
  const lk = (BANDX.lock || {})[s], b = (BANDX.b || {})[s];
  let h = "";
  if (lk) h += `<span class="bandb bad" title="Locked at its ${lk[1]}% ${lk[0] === "up" ? "upper" : "lower"} circuit today (${lk[2] > 0 ? "+" : ""}${lk[2]}%). It cannot be ${lk[0] === "up" ? "bought" : "sold"} normally next morning, so it is left out of the buy lists.">${lk[0] === "up" ? "🔒 Upper circuit" : "🔒 Lower circuit"}</span>`;
  if (b && b[0] != null && b[0] <= 5) h += `<span class="bandb ${b[0] <= 2 ? "bad" : "warn"}" title="NSE price band ${b[0]}%: the price can move only ${b[0]}% a day. Stops may not fill and exits can be trapped for days. Size small or skip.">⚠ ${b[0]}% band</span>`;
  else if (b && b[0] === 10) h += `<span class="bandb" title="NSE price band 10% a day">10% band</span>`;
  if (b && b[1]) h += `<span class="bandb bad" title="NSE surveillance: ${esc(b[1])}. Extra margins / trade-for-trade rules may apply.">${esc(b[1].replace(/STAGE/i, "").trim())}</span>`;
  return h;
};
function decorateBands(scope) {
  if (!BANDX) return;
  (scope || document).querySelectorAll('a[href^="stock.html#"]:not([data-bd])').forEach(a => {
    a.dataset.bd = "1";
    const s = decodeURIComponent(a.getAttribute("href").split("#")[1] || "");
    const h = bandBadge(s);
    if (h) a.insertAdjacentHTML("afterend", h);
  });
}
fetch("data/bands.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).then(B => {
  if (!B) return;
  BANDX = B;
  decorateBands();
  if ("MutationObserver" in window) {
    let q = null;
    new MutationObserver(() => { clearTimeout(q); q = setTimeout(() => decorateBands(), 60); }).observe(document.body, {childList: true, subtree: true});
  }
}).catch(() => {});
