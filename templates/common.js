const D = JSON.parse(document.getElementById("data").textContent || "{}");
const $ = id => document.getElementById(id);
const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; };
const n2 = x => x == null ? "–" : Number(x).toLocaleString("en-IN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const pct = (x, d = 1) => { if (x == null) return "–"; const t = Number(x).toFixed(d); return (+t === 0 ? Number(0).toFixed(d) : (x > 0 ? "+" : "") + t) + "%"; };
const cls = x => x == null ? "" : x > 0 ? "up" : x < 0 ? "dn" : "";
const inr = x => x == null ? "–" : "₹" + Math.round(x).toLocaleString("en-IN");
const rsb = v => v == null ? "" : `<span class="rsb ${v >= 80 ? "hi" : v >= 50 ? "mid" : "lo"}" title="RS rating, 1 to 99">RS ${v}</span>`;
const tvUrl = s => "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent("NSE:" + s.replace(/[-&]/g, "_"));

// header bits
$("asof").textContent = D.asof_txt || "";
$("built").textContent = D.built_txt || "";
if (D.note) $("note").innerHTML = `<span class="note">${esc(D.note)}</span>`;
$("pills").innerHTML = `<span class="spill">${(D.n || 0).toLocaleString("en-IN")} stocks scanned</span>` +
  (D.counts ? `<span class="spill w">${D.counts.stage2} in Stage 2</span>` : "");
const page = document.documentElement.dataset.page;
const markNav = () => { const sz = page === "swing" && location.hash === "#size";
  document.querySelectorAll("[data-p]").forEach(a => { const on = sz ? a.dataset.p === "size" : a.dataset.p === page; if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }); };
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
function qtyFor(p) {
  if (!p || !(p.entry > p.stop)) return null;
  const per = p.entry - p.stop;
  let q = Math.floor(ACC.cap * ACC.risk / 100 / per);
  q = Math.min(q, Math.floor(ACC.cap / p.entry));
  return q > 0 ? q : 0;
}

// mini candlestick chart
const CH = D.charts || {}, CD = D.chart_dates || [];
const CSRC = {d: CH, w: D.charts_w || {}, m: D.charts_m || {}};
const drawn = new Set();
function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
function drawChart(el) {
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
const PAGES_ = [["A+ Today", "index.html"], ["Scans", "scans.html"], ["Market", "market.html"], ["Top 10", "top10.html"], ["Swing setups", "swing.html"],
  ["Patterns", "patterns.html"], ["Positional (weekly)", "positional.html"], ["Investment (monthly)", "invest.html"], ["Cooking", "cooking.html"],
  ["New IPOs", "ipos.html"], ["Position size", "swing.html#size"], ["Journal", "journal.html"], ["Backtest", "backtest.html"]];
function openSearch() {
  $("sov").hidden = false; $("sq").value = ""; $("sq").focus(); runSearch(""); loadIndex().then(() => runSearch($("sq").value));
}
function closeSearch() { $("sov").hidden = true; }
function runSearch(q) {
  q = q.trim().toLowerCase();
  const I = SIDX || {stocks: [], scans: []}, out = [];
  const hit = t => (t || "").toLowerCase().includes(q);
  if (!q) {
    out.push(`<h4>Scans</h4>` + I.scans.filter(x => x.n).slice(0, 8).map(x => `<a href="scans.html#${esc(x.id)}"><b>${esc(x.name)}</b><small>${esc(x.cat)}</small><span>${x.n} stocks</span></a>`).join(""));
    out.push(`<h4>Pages</h4>` + PAGES_.map(p => `<a href="${p[1]}"><b>${esc(p[0])}</b></a>`).join(""));
  } else {
    const st = I.stocks.filter(r => r[0].toLowerCase().startsWith(q)).concat(I.stocks.filter(r => !r[0].toLowerCase().startsWith(q) && (hit(r[0]) || hit(r[1])))).slice(0, 25);
    if (st.length) out.push(`<h4>Stocks</h4>` + st.map(r => `<a href="${stockUrl(r[0])}"><b>${esc(r[0])}</b><small>${esc(r[1])} · ${esc(r[2])}</small><span>${r[3] ? "Stage 2 · " : ""}RS ${r[4] ?? "–"}</span></a>`).join(""));
    const grp = [...new Set(I.stocks.map(r => r[2]))].filter(g => hit(g)).slice(0, 6);
    if (grp.length) out.push(`<h4>Industries</h4>` + grp.map(g => { const n = I.stocks.filter(r => r[2] === g).length; return `<a href="scans.html#grp=${encodeURIComponent(g)}"><b>${esc(g)}</b><small>all its stocks</small><span>${n} stocks</span></a>`; }).join(""));
    const sc = I.scans.filter(x => hit(x.name) || hit(x.cat));
    if (sc.length) out.push(`<h4>Scans</h4>` + sc.map(x => `<a href="scans.html#${esc(x.id)}"><b>${esc(x.name)}</b><small>${esc(x.cat)}</small><span>${x.n} stocks</span></a>`).join(""));
    const pg = PAGES_.filter(p => hit(p[0]));
    if (pg.length) out.push(`<h4>Pages</h4>` + pg.map(p => `<a href="${p[1]}"><b>${esc(p[0])}</b></a>`).join(""));
    if (!out.length) out.push(`<p class="empty" style="padding:14px">Nothing found for “${esc(q)}”.${SIDX && !SIDX.stocks.length ? " The search list could not be loaded." : ""}</p>`);
  }
  $("sres").innerHTML = out.join("");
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
