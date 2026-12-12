const IT = {ipo_break: "New high since listing", ipo_try: "Breakout attempt (closed below)", ipo_base: "Tight near listing high", ipo_first: "Building first base", ipo_above: "Above listing price"};
const IP = D.ipos || [];
const setupsOnly = IP.filter(d => d.tags.length);
const F = {tag: "all"};
const cnt = {all: setupsOnly.length}; setupsOnly.forEach(d => d.tags.forEach(t => cnt[t] = (cnt[t] || 0) + 1));
$("tags").innerHTML = [["all", "All"], ...Object.entries(IT)].filter(([k]) => k === "all" || cnt[k])
  .map(([k, t]) => `<button class="pill sm" type="button" data-t="${k}" aria-pressed="${k === "all"}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
$("tags").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.tag = b.dataset.t; $("tags").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
function card(d) {
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(d.sym)}" target="_blank" rel="noopener">${esc(d.sym)}</a> ${rsb(d.rs)}</h3>
      <div class="sub">${esc(d.name || "")}${d.name ? " · " : ""}${esc(d.sector)} · listed ${esc(d.listed)} (${d.days} days)</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${d.tags.map(t => `<span class="tag ${t === "ipo_break" ? "k-breakout" : t === "ipo_base" ? "k-ready" : ""}">${IT[t]}</span>`).join("")}${d.top ? '<span class="tag top">Top 7 sector</span>' : ""}</div></div>
      <div class="score" title="Score out of 100">${d.score}<small>score</small></div></div>
    <ul class="notes">${d.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
    <div class="fig" data-sym="${esc(d.sym)}"></div>${chartLegend}
    <p class="watch">Breakout level: ₹${n2(d.hi_since)} (high since listing)${d.below_hi > 0 ? ` · ${d.below_hi.toFixed(1)}% away` : ""}</p>
    <dl class="facts">
      <div><dt>Close · today</dt><dd>${n2(d.close)} <span class="${cls(d.chg)}">${pct(d.chg)}</span></dd></div>
      <div><dt>Listing price</dt><dd>${n2(d.list_px)}</dd></div>
      <div><dt>Since listing</dt><dd class="${cls(d.since)}">${pct(d.since)}</dd></div>
      <div><dt>Last 10 days range</dt><dd>${d.rng10 == null ? "–" : d.rng10.toFixed(1) + "%"}</dd></div>
      <div><dt>Deepest fall after listing</dt><dd>${d.depth}%</dd></div>
      <div><dt>Volume today vs usual</dt><dd>${d.vtoday == null ? "–" : d.vtoday.toFixed(1) + "×"}</dd></div>
      <div><dt>Above EMAs</dt><dd>${d.above.length ? d.above.join(" · ") : "none"}</dd></div>
      <div><dt>₹ Cr a day</dt><dd>${d.turn ?? "–"}</dd></div>
      <div><dt>Sector</dt><dd style="font-size:13px">${esc(d.sector)}</dd></div>
    </dl>
  </article>`;
}
let shown = [];
function draw() {
  shown = setupsOnly.filter(d => F.tag === "all" || d.tags.includes(F.tag));
  $("cnt").textContent = setupsOnly.length;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : '<p class="empty">No recent listing is in a setup today.</p>';
  watchCharts($("cards"));
}
$("copyall").addEventListener("click", () => copyText(shown.map(d => "NSE:" + d.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
draw();
$("alln").textContent = IP.length;
const pc = (k, t) => ({k, t, r: 1, f: r => pct(r[k]), cl: r => cls(r[k])});
if (IP.length) table($("ipotab"), [
  {k: "sym", t: "Stock", f: r => `<a href="${tvUrl(r.sym)}" target="_blank" rel="noopener"><b>${esc(r.sym)}</b></a>`},
  {k: "days", t: "Days listed", r: 1}, {k: "list_px", t: "Listing ₹", r: 1, f: r => n2(r.list_px)}, {k: "close", t: "Close ₹", r: 1, f: r => n2(r.close)},
  pc("since", "Since listing"), pc("chg", "1D"),
  {k: "below_hi", t: "Under high", r: 1, f: r => r.below_hi <= 0 ? "at high" : r.below_hi.toFixed(1) + "%"},
  {k: "rng10", t: "10d range", r: 1, f: r => r.rng10.toFixed(1) + "%"}, {k: "score", t: "Score", r: 1},
  {k: "tags", t: "Sign", f: r => r.tags.map(t => IT[t]).join(", ") || "–"}, {k: "sector", t: "Sector"}
], IP, "score"); else $("ipotab").outerHTML = '<p class="empty">No main-board listings in the history window yet.</p>';
if (location.hash === "#iposigns") $("iposigns").open = true;
document.querySelector('a[href="#iposigns"]').addEventListener("click", () => { $("iposigns").open = true; });
