const SC = D.scans || [], MINI = D.mini || {};
const CATS = ["All", ...[...new Set(SC.map(s => s.cat))]];
let cat = "All";
$("nsc").textContent = SC.length;
function drawHub() {
  const q = $("scq").value.trim().toLowerCase();
  $("cats").innerHTML = CATS.map(c => `<button class="pill sm" type="button" data-c="${esc(c)}" aria-pressed="${c === cat}">${esc(c)}</button>`).join("");
  const L = SC.filter(s => (cat === "All" || s.cat === cat) && (!q || (s.name + " " + s.desc + " " + s.cat).toLowerCase().includes(q)));
  const byCat = {};
  L.forEach(s => (byCat[s.cat] = byCat[s.cat] || []).push(s));
  $("grid").innerHTML = Object.entries(byCat).map(([c, xs]) => `<h3 class="h3 cath">${esc(c)}</h3>` + xs.map(s => `
    <a class="scard${s.rows.length ? "" : " zero"}" href="#${esc(s.id)}">
      <span class="sic">${esc(s.icon)}</span><b>${esc(s.name)}</b><small>${esc(s.desc)}</small>
      <em>${s.rows.length} stock${s.rows.length === 1 ? "" : "s"} today</em></a>`).join("")).join("") || '<p class="empty">No scan matches.</p>';
}
$("cats").addEventListener("click", e => { const b = e.target.closest("[data-c]"); if (b) { cat = b.dataset.c; drawHub(); } });
$("scq").addEventListener("input", drawHub);

let cur = null, BARS = null;
async function loadBars() {
  if (BARS) return BARS;
  try { const r = await fetch("data/bars.json", {cache: "no-cache"}); BARS = await r.json(); } catch (e) { BARS = {d: [], s: {}}; }
  return BARS;
}
function emaS(arr, n, seed) { const k = 2 / (n + 1); let e = seed ?? null; return arr.map(x => { if (x == null) return e; e = e == null ? x : x * k + e * (1 - k); return e; }); }
function miniChart(sym, n) {           // put the last n days of a stock into CH so drawChart can draw it
  if (CH[sym] || !BARS || !BARS.s[sym]) return !!CH[sym];
  const [o, h, l, c, v, s21, s50] = BARS.s[sym], cut = a => a.slice(-n), d = BARS.d;
  CH[sym] = {o: cut(o), h: cut(h), l: cut(l), c: cut(c), v: cut(v), e10: cut(emaS(c, 10)), e21: cut(emaS(c, 21, s21)), e50: cut(emaS(c, 50, s50)),
    pv: null, dl: [d[Math.max(0, d.length - n)], d[d.length - 1]]};
  return true;
}
function rowsOf(id) {
  if (id.startsWith("grp=")) {
    const g = decodeURIComponent(id.slice(4));
    return {name: g, desc: "All liquid stocks in this industry group, strongest first.", rows: [], grp: g};
  }
  return SC.find(s => s.id === id);
}
let drawList = function () {
  const s = cur; if (!s) return;
  let R = s.rows.slice();
  const key = $("sort").value, m = r => MINI[r.s] || [];
  const k = {rs: r => -(m(r)[3] ?? -1), fh: r => -(m(r)[5] ?? -999), chg: r => -(m(r)[2] ?? -999), rsd: r => -(m(r)[4] ?? -999)}[key];
  if (k) R.sort((a, b) => k(a) - k(b));
  $("lname").textContent = s.name; $("lcnt").textContent = R.length; $("ldesc").textContent = s.desc || "";
  $("rows").innerHTML = R.length ? R.map((r, i) => { const x = m(r); const hasC = miniChart(r.s, 66);
    return `<div class="srow" data-go="${stockUrl(r.s)}">
      <div class="srl">
      <div class="sr1"><a href="${stockUrl(r.s)}"><b>${esc(r.s)}</b></a><span class="fine" style="margin:0">${esc(x[0] || "")}</span><span class="rk2">${i + 1}</span></div>
      <div class="sr2">${(r.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join("")}${x[7] ? '<span class="tag st2">Stage 2</span>' : ""}<span class="tag">${esc(x[6] || "")}</span></div>
      ${r.note ? `<div class="sr3">${esc(r.note)}</div>` : ""}
      <div class="sr4"><div><span>From high</span><b class="${cls(x[5])}">${pct(x[5])}</b></div><div><span>RS</span><b>${x[3] != null ? `<i class="rsb ${x[3] >= 80 ? "hi" : x[3] >= 50 ? "mid" : "lo"}">${x[3]}</i>` : "–"}</b></div>
        <div><span>RS Δ week</span><b class="${cls(x[4])}">${x[4] == null ? "–" : (x[4] > 0 ? "+" : "") + x[4]}</b></div>
        <div><span>Price</span><b>₹${n2(x[1])} <small class="${cls(x[2])}">${pct(x[2])}</small></b></div>
        ${r.plan && r.plan.entry ? `<div class="w2"><span>Buy above / SL</span><b>₹${n2(r.plan.entry)} / ₹${n2(r.plan.stop)}</b></div>` : ""}</div>
      <div class="sr5"><a class="pill sm" href="${stockUrl(r.s)}">Full info</a>${watchBtn(r.s)}<a class="pill sm" href="${tvUrl(r.s)}" target="_blank" rel="noopener">TradingView ↗</a></div>
      </div>
      ${hasC ? `<div class="fig mini" data-sym="${esc(r.s)}" data-nopv="1"${r.plan && r.plan.entry ? ` data-entry="${r.plan.entry}" data-stop="${r.plan.stop}"` : ""}></div>` : `<div class="fig mini nochart"><span>loading chart…</span></div>`}
      </div>`; }).join("")
    : '<p class="empty">No stock in this scan today. That is information too: nothing qualifies, so nothing to do here.</p>';
}
async function route() {
  const id = decodeURIComponent(location.hash.slice(1));
  if (!id) { cur = null; $("list").hidden = true; $("hub").hidden = false; drawHub(); return; }
  cur = rowsOf(id);
  if (cur && cur.grp) {                                  // an industry group from the search box
    const I = await loadIndex();
    const S_ = I.stocks.filter(r => r[2] === cur.grp).sort((a, b) => (b[4] ?? -1) - (a[4] ?? -1));
    S_.forEach(r => { if (!MINI[r[0]]) MINI[r[0]] = [r[1], null, null, r[4], null, null, r[2], r[3]]; });
    cur.rows = S_.map(r => ({s: r[0], note: "", tags: []}));
  }
  if (!cur) { location.hash = ""; return; }
  $("hub").hidden = true; $("list").hidden = false; drawList(); window.scrollTo(0, 0);
  if (!BARS) { await loadBars(); if (cur) { drawList(); } }
}
$("sort").addEventListener("change", () => drawList());
const _dl = drawList;
drawList = function () { _dl(); watchCharts($("rows")); };
$("rows").addEventListener("click", e => {
  if (e.target.closest("a")) return;
  const row = e.target.closest("[data-go]"); if (row) location.href = row.dataset.go;
});
$("back").addEventListener("click", e => { e.preventDefault(); location.hash = ""; });
$("copy").addEventListener("click", () => cur && copyText(cur.rows.map(r => "NSE:" + r.s).join(","), "Copied. Paste into a TradingView watchlist."));
window.addEventListener("hashchange", route);
route();
