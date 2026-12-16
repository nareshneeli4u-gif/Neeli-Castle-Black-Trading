const PT = {
  wbreak: ["Weekly breakout", "The week closed above its 26-week high on strong weekly volume. Buy above this week's high; stop under the last 3 weeks' low or the 10-week line."],
  wtight: ["Tight weekly base", "Within 8% of the 26-week high, the last 3 weeks in a narrow range on quieter volume: a weekly coil before a possible breakout."],
  w3t: ["3 weeks tight", "Three weekly closes within 1.5% of each other near the high. Big holders are not selling. Buy above the tight area's high."],
  wib: ["Weekly inside bar", "The whole week stayed inside the previous week's high and low: a pause on the weekly chart, which matters more than a daily one. Buy above the inside week's high; stop under its low. Strongest when it forms near the high after a big up week."],
  w10: ["Pullback to 10-week line", "A strong stock (up 25%+ in 6 months) came back to its rising 10-week line and held it. A classic add or entry point in a weekly uptrend."],
};
const LS = D.positional || [];
const F = {t: "all", top: false, q: "", z: ""};
const cnt = {all: LS.length}; LS.forEach(d => d.tags.forEach(t => cnt[t] = (cnt[t] || 0) + 1));
$("tags").innerHTML = [["all", "All"], ...Object.entries(PT).map(([k, v]) => [k, v[0]])].map(([k, t]) => `<button class="pill sm" type="button" data-t="${k}" aria-pressed="${k === "all"}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
$("pguide").innerHTML = Object.values(PT).map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("");
$("tags").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.t = b.dataset.t; $("tags").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
$("toponly").addEventListener("click", e => { F.top = !F.top; e.currentTarget.setAttribute("aria-pressed", String(F.top)); draw(); });
$("q").addEventListener("input", e => { F.q = e.target.value.trim().toLowerCase(); draw(); });
// company size sub-sections (Large / Mid / Small / Micro), counted within the chosen setup
const SIZES = [["", "All sizes"], ["Large", "Largecap"], ["Mid", "Midcap"], ["Small", "Smallcap"], ["Micro", "Microcap"]];
function drawSizes() {
  const base = LS.filter(d => F.t === "all" || d.tags.includes(F.t));
  $("sizes").innerHTML = SIZES.map(([k, t]) => { const n = k ? base.filter(d => d.size === k).length : base.length;
    return `<button class="pill sm${!n && k ? " zero" : ""}" type="button" data-z="${k}" aria-pressed="${(F.z || "") === k}">${t} <small>${n}</small></button>`; }).join("");
}
$("sizes").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.z = b.dataset.z; draw(); });
function card(d, i) {
  const p = d.plan, q = qtyFor(p);
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(d.sym)}" target="_blank" rel="noopener">${esc(d.sym)}</a> ${rsb(d.rs)}</h3>
      <div class="sub">${esc(d.name || "")}${d.name ? " · " : ""}${esc(d.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${d.tags.map(t => `<span class="tag ${t === "wbreak" ? "k-breakout" : ""}">${PT[t][0]}</span>`).join("")}${d.top ? '<span class="tag top">Top 7 sector</span>' : ""}</div></div>
      <div class="score" title="Score out of 100">${d.score}<small>score</small></div></div>
    <ul class="notes">${d.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
    <div class="fig" data-src="w" data-sym="${esc(d.sym)}" data-entry="${p.entry}" data-stop="${p.stop}"></div>${legendFor("10-week MA", "30-week MA", "26-week high")}
    <div class="plan">
      <div><span>Buy above</span><b>₹${n2(p.entry)}</b></div><div><span>Don't buy above</span><b>₹${n2(maxBuy(p))}</b></div><div><span>Stop loss</span><b>₹${n2(p.stop)}</b></div><div><span>Risk</span><b>${p.risk}%</b></div>
      <div><span>Quantity</span><b>${q == null ? "–" : q.toLocaleString("en-IN")}</b></div><div><span>Target 2R</span><b>₹${n2(p.t2)}</b></div><div><span>Target 3R</span><b>₹${n2(p.t3)}</b></div>
    </div>
    ${d.ext > 15 ? `<span class="warn">Stretched: ${d.ext.toFixed(0)}% above its 10-week line. Chasing here is risky; a pullback or a new tight base is a better entry.</span>` : ""}
    ${p.wide ? `<span class="warn">Wide stop (${p.risk}%). Use a smaller size.</span>` : ""}
    <dl class="facts">
      <div><dt>Weekly close</dt><dd>${n2(d.close)}</dd></div><div><dt>6-month return</dt><dd class="${cls(d.w26)}">${pct(d.w26)}</dd></div><div><dt>From 52W high</dt><dd>${pct(d.w52hi)}</dd></div>
      <div><dt>Last 3 weeks range</dt><dd>${d.rng3}%</dd></div><div><dt>Week's volume vs avg</dt><dd>${d.vnow}×</dd></div><div><dt>Trend straightness</dt><dd>${d.r2}</dd></div>
      <div><dt>10-week MA</dt><dd>${n2(d.ma10)}</dd></div><div><dt>30-week MA</dt><dd>${n2(d.ma30)}</dd></div><div><dt>Sector</dt><dd style="font-size:13px">${esc(d.sector)}</dd></div>
    </dl>
    <div class="acts" style="margin:0"><a class="pill sm" href="${tvUrl(d.sym)}" target="_blank" rel="noopener">Open chart</a><a class="pill sm" href="#size" data-size="${i}">Size this trade</a></div>
  </article>`;
}
let shown = [];
function draw() {
  drawSizes();
  shown = LS.filter(d => (F.t === "all" || d.tags.includes(F.t)) && (!F.z || d.size === F.z) && (!F.top || d.top) && (!F.q || d.sym.toLowerCase().includes(F.q) || d.sector.toLowerCase().includes(F.q) || (d.name || "").toLowerCase().includes(F.q)));
  $("cnt").textContent = shown.length === LS.length ? LS.length : `${shown.length} of ${LS.length}`;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : '<p class="empty">No positional setup matches today. Weekly setups need about a year of data, which builds up over the first runs.</p>';
  watchCharts($("cards"));
}
$("cards").addEventListener("click", e => { const z = e.target.closest("[data-size]"); if (!z) return; const d = shown[+z.dataset.size]; try { sessionStorage.setItem("msd-size", JSON.stringify({sym: d.sym, entry: d.plan.entry, stop: d.plan.stop})); } catch (x) {} });
$("copyall").addEventListener("click", () => copyText(shown.map(d => "NSE:" + d.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
draw();
