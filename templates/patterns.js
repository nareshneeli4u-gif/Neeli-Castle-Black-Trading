const PN = {
  launch_rest: ["Launch · Rest · Release", "A strong run on heavy volume (launch), then a long quiet sideways rest that holds the 10/21-day line with shrinking candles and drying volume (rest), then a close above the rest as volume returns (release). Buy above the rest, stop below the rest."],
  launch_coil: ["Launch + coil (PARAS type)", "A quiet base, a launch out of it on big volume, then 2–4 tiny days holding near the high, often just under an old high. Buy above the coil high, stop under the coil low. Target: the pole height added on top."],
  falling_channel: ["Falling channel breakout", "Price drifts down between two parallel falling lines (purple). A close above the upper line on volume ends the decline in the short term. Best when the stock is above its 200-day EMA, which makes the channel a pullback in an uptrend."],
  retest: ["Breakout + retest", "A flat resistance (solid line) touched at least twice is broken; price comes back to it, the old ceiling acts as a floor, and a strong green day shows buyers are back. Stop under the retest low."],
  retest_ema: ["Breakout + retest at 50 EMA", "The same retest, but the old resistance and the 50-day EMA meet at the same price, two supports in one place. This tends to be the most reliable retest."],
  rectangle: ["Rectangle / horizontal channel breakout", "Price boxed between a flat top (solid) and a flat bottom (dashed), touching each at least twice. A close above the top on 1.4× volume or more is the breakout. Target: the box height added on top."],
};
const PS = D.patterns || [];
const F = {p: "all", st: "all", up200: false, q: ""};
const cnt = {all: PS.length}; PS.forEach(d => cnt[d.p] = (cnt[d.p] || 0) + 1);
$("ptabs").innerHTML = [["all", "All patterns"], ...Object.entries(PN).map(([k, v]) => [k, v[0]])]
  .map(([k, t]) => `<button class="pill sm" type="button" data-p2="${k}" aria-pressed="${k === "all"}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
$("pguide").innerHTML = Object.values(PN).map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("");
$("ptabs").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.p = b.dataset.p2; $("ptabs").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
document.querySelectorAll("[data-st]").forEach(b => b.addEventListener("click", () => { F.st = b.dataset.st; document.querySelectorAll("[data-st]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); }));
$("up200").addEventListener("click", e => { F.up200 = !F.up200; e.currentTarget.setAttribute("aria-pressed", String(F.up200)); draw(); });
$("q").addEventListener("input", e => { F.q = e.target.value.trim().toLowerCase(); draw(); });
function card(d, i) {
  const p = d.plan, q = qtyFor(p);
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(d.sym)}" target="_blank" rel="noopener">${esc(d.sym)}</a> ${rsb(d.rs)}</h3>
      <div class="sub">${esc(d.name || "")}${d.name ? " · " : ""}${esc(d.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px"><span class="tag ${d.early ? "" : "k-breakout"}">${d.early ? "Early" : "Confirmed today"}</span><span class="tag">${esc(PN[d.p] ? PN[d.p][0] : d.p)}</span>${d.stage2 ? '<span class="tag st2">Stage 2</span>' : ""}${d.top ? '<span class="tag top">Top 7 sector</span>' : ""}${d.above200 ? "" : '<span class="tag">below 200 EMA</span>'}</div></div>
      <div class="score" title="Strength score out of 100">${d.score}<small>score</small></div></div>
    <p class="why">${esc(d.note)}</p>
    <div class="fig" data-sym="${esc(d.sym)}" data-nopv="1" data-entry="${p.entry}" data-stop="${p.stop}" data-lines='${esc(JSON.stringify(d.lines))}'></div>${chartLegend.replace('<span><i style="background:var(--ink);height:1px"></i>pivot</span>', '<span><i style="background:#7c5cd6"></i>pattern lines</span>')}
    <div class="plan">
      <div><span>${d.early ? "Trigger above" : "Buy above"}</span><b>₹${n2(p.entry)}</b></div><div><span>Stop loss</span><b>₹${n2(p.stop)}</b></div><div><span>Risk</span><b>${p.risk}%</b></div>
      <div><span>Quantity</span><b>${q == null ? "–" : q.toLocaleString("en-IN")}</b></div><div><span>Target 2R</span><b>₹${n2(p.t2)}</b></div><div><span>Pattern target</span><b>₹${n2(p.target)}</b></div>
    </div>
    ${p.wide ? `<span class="warn">Wide stop (${p.risk}%). Use a smaller size.</span>` : ""}
    ${facts(d)}
    <div class="acts" style="margin:0"><a class="pill sm" href="${tvUrl(d.sym)}" target="_blank" rel="noopener">Open chart</a><a class="pill sm" href="swing.html#size" data-size="${i}">Size this trade</a></div>
  </article>`;
}
let shown = [];
function draw() {
  shown = PS.filter(d => (F.p === "all" || d.p === F.p) && (F.st === "all" || (F.st === "early") === d.early) && (!F.up200 || d.above200)
    && (!F.q || d.sym.toLowerCase().includes(F.q) || d.sector.toLowerCase().includes(F.q) || (d.name || "").toLowerCase().includes(F.q)));
  $("cnt").textContent = shown.length === PS.length ? PS.length : `${shown.length} of ${PS.length}`;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : '<p class="empty">No stock shows this pattern today.</p>';
  watchCharts($("cards"));
}
$("cards").addEventListener("click", e => {
  const z = e.target.closest("[data-size]"); if (!z) return;
  const d = shown[+z.dataset.size]; try { sessionStorage.setItem("msd-size", JSON.stringify({sym: d.sym, entry: d.plan.entry, stop: d.plan.stop})); } catch (x) {}
});
$("copyall").addEventListener("click", () => copyText(shown.map(d => "NSE:" + d.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
draw();
