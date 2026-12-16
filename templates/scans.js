const SC = D.scans || [], MINI = D.mini || {}, MK = D.mkt || {};
const CORE = SC.filter(s => s.core), MORE = SC.filter(s => !s.core && !s.merged), SRC = SC.filter(s => !s.core && s.merged);
const CK = {trend: "Uptrend", rs: "RS 70+", group: "Healthy group", risk: "Stop within 8%", ext: "Not stretched", sell: "No heavy selling", high: "Near the high", dow: "Higher highs & lows"};

// ---------- hub
const MODE = {full: ["Full size", "up"], half: ["Half size", "warn"], cash: ["Stay in cash", "dn"]}[MK.mode] || ["", ""];
$("mktsay").innerHTML = MK.mode
  ? `<span class="mpill ${MODE[1]}">${MODE[0]}</span> Market is <b>${esc(MK.read || "")}</b>, ${MK.p50 ?? "–"}% of stocks above their 50-day average. ${MK.mode === "cash" ? "These lists are for study only today." : MK.mode === "half" ? "Take only the cleanest names, at half size." : "Good conditions to act on the best names."}`
  : "";
$("howck").innerHTML = `<span class="hk">Every stock is checked:</span>` + ["trend", "rs", "group", "risk", "ext"].map(k => `<span class="ckc ok">✓ ${CK[k]}</span>`).join("") +
  `<span class="ckc warn">! ${CK.sell}</span><span class="ckc warn">! ${CK.high}</span><span class="ckc warn">! ${CK.dow}</span>`;
const top3 = s => s.rows.slice().sort((a, b) => (b.q ?? 0) - (a.q ?? 0)).slice(0, 3).map(r => `<span class="sym">${esc(r.s)}</span>`).join("");
const stageCount = (s, k) => s.rows.filter(r => r.st === k).length;
function card(s) {
  const n = s.rows.length;
  return `<div class="ccard${n ? "" : " zero"}">
    <a class="cch" href="#${esc(s.id)}"><span class="sic">${esc(s.icon)}</span><span class="cct"><b>${esc(s.name)}</b><small>${esc(s.desc)}</small></span>
      <span class="ccn"><b>${n}</b><small>${n === 1 ? "stock" : "stocks"}</small></span></a>
    ${s.stages ? `<div class="ccs">${s.stages.map(g => { const k = stageCount(s, g.k);
      return `<a href="#${esc(s.id)}/${g.k}" class="${k ? "" : "z"}"><span><u>${esc(g.name)}</u><small>${esc(g.desc)}</small></span><b>${k}</b></a>`; }).join("")}</div>` : ""}
    <div class="ccf">${n ? top3(s) : '<span class="fine" style="margin:0">Nothing passed today. That is an answer too.</span>'}<span class="ccq">${s.found ?? n} found · ${s.passed ?? n} passed</span></div>
  </div>`;
}
function line(s) {
  return `<a class="mline" href="#${esc(s.id)}"><span><u>${esc(s.name)}</u><small>${esc(s.desc)}</small></span><b>${s.rows.length}<small>${s.rows.length === 1 ? "stock" : "stocks"}</small></b></a>`;
}
function drawHub() {
  const q = $("scq").value.trim().toLowerCase(), hit = s => !q || (s.name + " " + s.desc + " " + s.cat).toLowerCase().includes(q);
  const C = CORE.filter(hit);
  $("core").innerHTML = C.map(card).join("") || '<p class="empty">No core scan matches.</p>';
  const byCat = {};
  MORE.concat(q ? SRC : []).filter(hit).forEach(s => (byCat[s.cat] = byCat[s.cat] || []).push(s));
  $("more").innerHTML = Object.entries(byCat).map(([c, xs]) => `<h4 class="mcat">${esc(c)}</h4>` + xs.map(line).join("")).join("") ||
    '<p class="empty">No other scan matches.</p>';
  $("moren").textContent = `${MORE.length} lists`;
  if (q) $("morewrap").open = true;
}
$("scq").addEventListener("input", drawHub);

// ---------- one scan
let cur = null, stage = null, BARS = null;
async function loadBars() {
  if (BARS) return BARS;
  try { const r = await fetch("data/bars.json", {cache: "no-cache"}); BARS = await r.json(); } catch (e) { BARS = {d: [], s: {}}; }
  return BARS;
}
function emaS(arr, n, seed) { const k = 2 / (n + 1); let e = seed ?? null; return arr.map(x => { if (x == null) return e; e = e == null ? x : x * k + e * (1 - k); return e; }); }
function miniChart(sym, n) {
  if (CH[sym] || !BARS || !BARS.s[sym]) return !!CH[sym];
  const [o, h, l, c, v, s21, s50] = BARS.s[sym], cut = a => a.slice(-n), d = BARS.d;
  CH[sym] = {o: cut(o), h: cut(h), l: cut(l), c: cut(c), v: cut(v), e10: cut(emaS(c, 10)), e21: cut(emaS(c, 21, s21)), e50: cut(emaS(c, 50, s50)),
    pv: null, dl: [d[Math.max(0, d.length - n)], d[d.length - 1]]};
  return true;
}
function rowsOf(id) {
  if (id.startsWith("sec=")) return {name: decodeURIComponent(id.slice(4)), desc: "Stocks in this sector that are in at least one of today's scans (Stage 2 stocks if none), strongest first.", rows: [], sec: decodeURIComponent(id.slice(4))};
  if (id.startsWith("grp=")) return {name: decodeURIComponent(id.slice(4)), desc: "All liquid stocks in this industry group, strongest first.", rows: [], grp: decodeURIComponent(id.slice(4))};
  return SC.find(s => s.id === id);
}
const ring = q => q == null ? "" : `<span class="qring ${q >= 75 ? "hi" : q >= 55 ? "mid" : "lo"}" style="--q:${q}" title="Quality score ${q} of 100"><b>${q}</b></span>`;
const chips = ck => (ck || []).map(([k, lab, st]) => `<span class="ckc ${st === 1 ? "ok" : st === 2 ? "warn" : "bad"}" title="${esc(CK[k] || k)}">${st === 1 ? "✓" : st === 2 ? "!" : "✗"} ${esc(lab)}</span>`).join("");
function drawFunnel(s) {
  const shown = s.rows.length;
  if (s.found == null) { $("funnel").innerHTML = ""; return; }
  if (s.id === "most") { $("funnel").innerHTML = `<div><b>${s.found}</b><span>stocks in 3+ setup scans</span></div><i>›</i><div class="best"><b>${shown}</b><span>most confirmed, shown below</span></div>`; return; }
  $("funnel").innerHTML = `<div><b>${s.found}</b><span>found by the scan</span></div><i>›</i><div><b>${s.passed}</b><span>passed every must-have check</span></div><i>›</i><div class="best"><b>${shown}</b><span>best, shown below</span></div>`;
}
let drawList = function () {
  const s = cur; if (!s) return;
  let R = s.rows.slice();
  if (s.stages && stage) R = R.filter(r => r.st === stage);
  else if (s.stages) R.sort((a, b) => (b.q ?? 0) - (a.q ?? 0));
  const key = $("sort").value, m = r => MINI[r.s] || [];
  const k = {rs: r => -(m(r)[3] ?? -1), fh: r => -(m(r)[5] ?? -999), chg: r => -(m(r)[2] ?? -999), rsd: r => -(m(r)[4] ?? -999)}[key];
  if (k) R.sort((a, b) => k(a) - k(b));
  $("lname").textContent = s.name; $("ldesc").textContent = s.desc || "";
  drawFunnel(s);
  if (s.stages) {
    $("stg").hidden = false;
    $("stg").innerHTML = `<button type="button" data-k="" class="${stage ? "" : "on"}">All ${s.rows.length}</button>` +
      s.stages.map(g => `<button type="button" data-k="${g.k}" class="${stage === g.k ? "on" : ""}">${esc(g.name)} ${s.rows.filter(r => r.st === g.k).length}</button>`).join("");
    const g = s.stages.find(g => g.k === stage); $("stgdesc").textContent = g ? g.desc : "";
  } else { $("stg").hidden = true; $("stgdesc").textContent = ""; }
  $("rows").innerHTML = R.length ? R.map((r, i) => { const x = m(r); const hasC = miniChart(r.s, 66);
    const sg = s.stages && r.st ? s.stages.find(g => g.k === r.st) : null;
    return `<div class="srow" data-go="${stockUrl(r.s)}">
      <div class="srl">
      <div class="sr1"><span class="rk2">${i + 1}</span><a href="${stockUrl(r.s)}"><b>${esc(r.s)}</b></a><span class="fine" style="margin:0">${esc(x[0] || "")}</span>${ring(r.q)}</div>
      <div class="sr2">${sg ? `<span class="tag stgt">${esc(sg.name)}</span>` : ""}${x[6] ? `<span class="tag">${esc(x[6])}</span>` : ""}${(r.tags || []).filter(t => !sg || t !== sg.name).map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>
      ${r.note ? `<div class="sr3">${esc(r.note)}</div>` : ""}
      ${r.ck ? `<div class="cks">${chips(r.ck)}</div>` : ""}
      <div class="sr4"><div><span>Price</span><b>₹${n2(x[1])} <small class="${cls(x[2])}">${pct(x[2])}</small></b></div><div><span>From high</span><b class="${cls(x[5])}">${pct(x[5])}</b></div>
        <div><span>RS</span><b>${x[3] != null ? `<i class="rsb ${x[3] >= 80 ? "hi" : x[3] >= 50 ? "mid" : "lo"}">${x[3]}</i>` : "–"}</b></div>
        ${r.plan && r.plan.entry ? `<div class="w2"><span>Buy above · Stop · Max buy</span><b>₹${n2(r.plan.entry)} · ₹${n2(r.plan.stop)} · ₹${n2(maxBuy(r.plan))}</b></div>` : `<div><span>RS Δ week</span><b class="${cls(x[4])}">${x[4] == null ? "–" : (x[4] > 0 ? "+" : "") + x[4]}</b></div>`}</div>
      <div class="sr5"><a class="pill sm" href="${stockUrl(r.s)}">Full info</a>${watchBtn(r.s)}<a class="pill sm" href="${tvUrl(r.s)}" target="_blank" rel="noopener">TradingView</a></div>
      </div>
      ${hasC ? `<div class="fig mini" data-sym="${esc(r.s)}" data-nopv="1"${r.plan && r.plan.entry ? ` data-entry="${r.plan.entry}" data-stop="${r.plan.stop}"` : ""}></div>` : `<div class="fig mini nochart"><span>loading chart…</span></div>`}
      </div>`; }).join("")
    : `<p class="empty">${s.found ? "Nothing here passed every check today. That is information too: nothing to do in this list." : "No stock in this scan today."}</p>`;
  const rest = (s.rest || []).filter(r => !s.stages || !stage || r.st === stage);
  $("restwrap").hidden = !rest.length; $("restn").textContent = rest.length;
  $("rest").innerHTML = rest.map(r => { const x = m(r);
    return `<a class="rrow" href="${stockUrl(r.s)}"><b>${esc(r.s)}</b><span class="fine" style="margin:0">${esc(x[6] || "")}</span>${ring(r.q)}<div class="cks">${chips((r.ck || []).filter(c => c[2] !== 1))}</div></a>`; }).join("");
};
async function route() {
  const raw = decodeURIComponent(location.hash.slice(1)), [id, st] = raw.startsWith("grp=") || raw.startsWith("sec=") ? [raw, null] : raw.split("/");
  if (id === "guide") { cur = null; $("list").hidden = true; $("hub").hidden = false; drawHub(); setTimeout(() => $("guide").scrollIntoView(), 50); return; }
  if (!id) { cur = null; $("list").hidden = true; $("hub").hidden = false; drawHub(); return; }
  cur = rowsOf(id); stage = st || null;
  if (cur && cur.grp) {
    const I = await loadIndex();
    const S_ = I.stocks.filter(r => r[2] === cur.grp).sort((a, b) => (b[4] ?? -1) - (a[4] ?? -1));
    S_.forEach(r => { if (!MINI[r[0]]) MINI[r[0]] = [r[1], r[5], r[6], r[4], null, r[8], r[2], r[3]]; });
    cur.rows = S_.map(r => ({s: r[0], note: "", tags: r[3] ? ["Stage 2"] : []}));
  }
  if (cur && cur.sec) {
    const I = await loadIndex();
    let P = {}; try { P = await (await fetch("data/stocks.json", {cache: "no-cache"})).json(); } catch (e) {}
    const live = new Set((I.scans || []).filter(x => !x.m && x.id !== "most").map(x => x.id));
    const inSec = I.stocks.filter(r => P[r[0]] && P[r[0]].sector === cur.sec);
    let S_ = inSec.filter(r => (r[9] || []).some(id => live.has(id)));
    if (!S_.length) S_ = inSec.filter(r => r[3]);
    S_.sort((a, b) => (b[4] ?? -1) - (a[4] ?? -1));
    S_.forEach(r => { if (!MINI[r[0]]) MINI[r[0]] = [r[1], r[5], r[6], r[4], null, r[8], r[2], r[3]]; });
    cur.rows = S_.map(r => { const k = (r[9] || []).filter(id => live.has(id)).length; return {s: r[0], note: k ? `In ${k} of today's scans` : "", tags: r[3] ? ["Stage 2"] : []}; });
  }
  if (!cur) { location.hash = ""; return; }
  $("hub").hidden = true; $("list").hidden = false; drawList(); window.scrollTo(0, 0);
  if (!BARS) { await loadBars(); if (cur) drawList(); }
}
$("sort").addEventListener("change", () => drawList());
$("stg").addEventListener("click", e => { const b = e.target.closest("button"); if (!b || !cur) return;
  stage = b.dataset.k || null; history.replaceState(null, "", "#" + cur.id + (stage ? "/" + stage : "")); drawList(); });
const _dl = drawList;
drawList = function () { _dl(); watchCharts($("rows")); };
$("rows").addEventListener("click", e => {
  if (e.target.closest("a,button")) return;
  const row = e.target.closest("[data-go]"); if (row) location.href = row.dataset.go;
});
$("back").addEventListener("click", e => { e.preventDefault(); location.hash = ""; });
$("copy").addEventListener("click", () => { if (!cur) return; const R = cur.rows.filter(r => !stage || r.st === stage);
  copyText(R.map(r => "NSE:" + r.s).join(","), "Copied. Paste into a TradingView watchlist."); });
window.addEventListener("hashchange", route);
route();
