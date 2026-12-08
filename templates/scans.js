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

let cur = null;
function rowsOf(id) {
  if (id.startsWith("grp=")) {
    const g = decodeURIComponent(id.slice(4));
    return {name: g, desc: "All liquid stocks in this industry group, strongest first.", rows: [], grp: g};
  }
  return SC.find(s => s.id === id);
}
function drawList() {
  const s = cur; if (!s) return;
  let R = s.rows.slice();
  const key = $("sort").value, m = r => MINI[r.s] || [];
  const k = {rs: r => -(m(r)[3] ?? -1), fh: r => -(m(r)[5] ?? -999), chg: r => -(m(r)[2] ?? -999), rsd: r => -(m(r)[4] ?? -999)}[key];
  if (k) R.sort((a, b) => k(a) - k(b));
  $("lname").textContent = s.name; $("lcnt").textContent = R.length; $("ldesc").textContent = s.desc || "";
  $("rows").innerHTML = R.length ? R.map((r, i) => { const x = m(r);
    return `<a class="srow" href="${stockUrl(r.s)}">
      <div class="sr1"><b>${esc(r.s)}</b><span class="fine" style="margin:0">${esc(x[0] || "")}</span><span class="rk2">${i + 1}</span></div>
      <div class="sr2">${(r.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join("")}${x[7] ? '<span class="tag st2">Stage 2</span>' : ""}<span class="tag">${esc(x[6] || "")}</span></div>
      ${r.note ? `<div class="sr3">${esc(r.note)}</div>` : ""}
      <div class="sr4"><div><span>From high</span><b class="${cls(x[5])}">${pct(x[5])}</b></div><div><span>RS</span><b>${x[3] != null ? `<i class="rsb ${x[3] >= 80 ? "hi" : x[3] >= 50 ? "mid" : "lo"}">${x[3]}</i>` : "–"}</b></div>
        <div><span>RS Δ week</span><b class="${cls(x[4])}">${x[4] == null ? "–" : (x[4] > 0 ? "+" : "") + x[4]}</b></div>
        <div><span>Price</span><b>₹${n2(x[1])} <small class="${cls(x[2])}">${pct(x[2])}</small></b></div>
        ${r.plan && r.plan.entry ? `<div class="w2"><span>Buy above / SL</span><b>₹${n2(r.plan.entry)} / ₹${n2(r.plan.stop)}</b></div>` : ""}</div></a>`; }).join("")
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
}
$("sort").addEventListener("change", drawList);
$("back").addEventListener("click", e => { e.preventDefault(); location.hash = ""; });
$("copy").addEventListener("click", () => cur && copyText(cur.rows.map(r => "NSE:" + r.s).join(","), "Copied. Paste into a TradingView watchlist."));
window.addEventListener("hashchange", route);
route();
