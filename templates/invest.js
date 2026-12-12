const IT2 = {
  mbreak: ["Multi-year breakout", "Spent 6+ months capped under an old high, then broke above it in the last 3 months on at least average volume. Long bases like this can start multi-year moves."],
  mbase: ["Long base near the high", "Within 10% of its ~4-year high after a long sideways base; the last 6 months are narrowing. Watch for a monthly close above the high."],
  mcomp: ["Steady compounder", "Above its 10-month line in 80%+ of the last 24 months with a straight, steady trend: the kind of stock you add to on dips."],
  m10: ["Resting on 10-month line", "A steady riser that has come back to its rising 10-month line: historically a good place to add in a long uptrend."],
};
const LS = D.invest || [];
const F = {t: "all", q: "", z: ""};
const cnt = {all: LS.length}; LS.forEach(d => d.tags.forEach(t => cnt[t] = (cnt[t] || 0) + 1));
$("tags").innerHTML = [["all", "All"], ...Object.entries(IT2).map(([k, v]) => [k, v[0]])].map(([k, t]) => `<button class="pill sm" type="button" data-t="${k}" aria-pressed="${k === "all"}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
$("pguide").innerHTML = Object.values(IT2).map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("");
$("tags").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.t = b.dataset.t; $("tags").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
$("q").addEventListener("input", e => { F.q = e.target.value.trim().toLowerCase(); draw(); });
// company size sub-sections (Large / Mid / Small / Micro), counted within the chosen setup
const SIZES = [["", "All sizes"], ["Large", "Largecap"], ["Mid", "Midcap"], ["Small", "Smallcap"], ["Micro", "Microcap"]];
function drawSizes() {
  const base = LS.filter(d => F.t === "all" || d.tags.includes(F.t));
  $("sizes").innerHTML = SIZES.map(([k, t]) => { const n = k ? base.filter(d => d.size === k).length : base.length;
    return `<button class="pill sm${!n && k ? " zero" : ""}" type="button" data-z="${k}" aria-pressed="${(F.z || "") === k}">${t} <small>${n}</small></button>`; }).join("");
}
$("sizes").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.z = b.dataset.z; draw(); });
function card(d) {
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(d.sym)}" target="_blank" rel="noopener">${esc(d.sym)}</a> ${rsb(d.rs)}</h3>
      <div class="sub">${esc(d.name || "")}${d.name ? " · " : ""}${esc(d.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${d.tags.map(t => `<span class="tag ${t === "mbreak" ? "k-breakout" : t === "mcomp" ? "st2" : ""}">${IT2[t][0]}</span>`).join("")}${d.top ? '<span class="tag top">Top 7 sector</span>' : ""}</div></div>
      <div class="score" title="Score out of 100">${d.score}<small>score</small></div></div>
    <ul class="notes">${d.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
    <div class="fig" data-src="m" data-sym="${esc(d.sym)}"></div>${legendFor("10-month MA", "20-month MA", "~4-year high")}
    <div class="plan">
      <div style="grid-column:span 2"><span>Buy zone</span><b>₹${n2(d.zone[0])} – ₹${n2(d.zone[1])}</b></div><div><span>Review if month closes below</span><b>₹${n2(d.exit)}</b></div>
      <div><span>Yearly growth (${d.years}y)</span><b>${d.cagr == null ? "–" : pct(d.cagr, 0)}</b></div><div><span>Last 12 months</span><b>${pct(d.r12, 0)}</b></div><div><span>Worst drop (2 yrs)</span><b>${pct(d.mdd, 0)}</b></div>
    </div>
    ${d.ext > 25 ? `<span class="warn">Stretched: ${d.ext.toFixed(0)}% above its 10-month line. Better entries usually come on pullbacks toward the line.</span>` : ""}
    <dl class="facts">
      <div><dt>Close</dt><dd>${n2(d.close)}</dd></div><div><dt>From ~4-year high</dt><dd>${pct(d.from_hi)}</dd></div><div><dt>Months above 10-month line</dt><dd>${d.above}% of 24</dd></div>
      <div><dt>Trend straightness</dt><dd>${d.r2}</dd></div><div><dt>10-month MA</dt><dd>${n2(d.ma10)}</dd></div><div><dt>20-month MA</dt><dd>${n2(d.ma20)}</dd></div>
    </dl>
    <div class="acts" style="margin:0"><a class="pill sm" href="${tvUrl(d.sym)}" target="_blank" rel="noopener">Open chart</a></div>
  </article>`;
}
let shown = [];
function draw() {
  drawSizes();
  shown = LS.filter(d => (F.t === "all" || d.tags.includes(F.t)) && (!F.z || d.size === F.z) && (!F.q || d.sym.toLowerCase().includes(F.q) || d.sector.toLowerCase().includes(F.q) || (d.name || "").toLowerCase().includes(F.q)));
  $("cnt").textContent = shown.length === LS.length ? LS.length : `${shown.length} of ${LS.length}`;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : '<p class="empty">No investment idea matches today. Monthly analysis needs about 2 years of data, which builds up over the first runs.</p>';
  watchCharts($("cards"));
}
$("copyall").addEventListener("click", () => copyText(shown.map(d => "NSE:" + d.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
draw();
