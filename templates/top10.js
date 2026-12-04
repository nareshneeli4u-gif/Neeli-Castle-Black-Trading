const TP = D.top10 || [];
const KN = {breakout: "Broke out today", ready: "Ready at pivot"};
$("cnt").textContent = TP.length;
$("intro").textContent = TP.length
  ? `Picked from ${D.top10_pool} Stage 2 stocks at or near their pivot, checked against your six rules, best first. A plan is a plan only: act only if price triggers it in the next session.`
  : "No stock passes the entry rules today. On weak days that is a signal too: stay patient.";
function card(s, i) {
  const p = s.plan, q = qtyFor(p);
  return `<article class="card">
    <div class="ch"><div style="display:flex;gap:12px;align-items:flex-start">
      <span class="rk" style="flex:none;${i === 0 ? "background:var(--y);color:#18181b" : ""}">${i + 1}</span>
      <div><h3><a href="${tvUrl(s.sym)}" target="_blank" rel="noopener">${esc(s.sym)}</a> ${rsb(s.rs)}</h3>
      <div class="sub">${esc(s.name || "")}${s.name ? " · " : ""}${esc(s.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px"><span class="tag ${s.kind === "breakout" ? "k-breakout" : "k-ready"}">${KN[s.kind]}</span><span class="tag st2">${s.met} of 6 checks</span>${s.top ? '<span class="tag top">Top 7 sector</span>' : ""}</div></div></div>
      <div class="score" title="Setup score out of 100">${s.beauty}<small>score</small></div></div>
    <ul class="chk">${s.checks.map(c => `<li class="${c[1] ? "y" : "n"}"><b>${c[1] ? "✓" : "✗"} ${esc(c[0])}</b><span>${esc(c[2])}</span></li>`).join("")}</ul>
    <div class="fig" data-sym="${esc(s.sym)}" data-entry="${p.entry}" data-stop="${p.stop}"></div>${chartLegend}
    <div class="plan">
      <div><span>Buy above</span><b>₹${n2(p.entry)}</b></div><div><span>Stop loss</span><b>₹${n2(p.stop)}</b></div><div><span>Risk</span><b>${p.risk}%</b></div>
      <div><span>Quantity</span><b>${q == null ? "–" : q.toLocaleString("en-IN")}</b></div><div><span>Target 2R</span><b>₹${n2(p.t2)}</b></div><div><span>Target 3R</span><b>₹${n2(p.t3)}</b></div>
    </div>
    ${p.wide ? `<span class="warn">Wide stop (${p.risk}%). Use a smaller size.</span>` : ""}
    <div class="acts" style="margin:0"><a class="pill sm" href="${tvUrl(s.sym)}" target="_blank" rel="noopener">Open chart</a><a class="pill sm" href="swing.html#size" data-size="${i}">Size this trade</a><button class="pill sm" type="button" data-plan="${i}">Copy plan</button></div>
  </article>`;
}
$("cards").innerHTML = TP.map(card).join("");
watchCharts($("cards"));
$("cards").addEventListener("click", e => {
  const z = e.target.closest("[data-size]");
  if (z) { const s = TP[+z.dataset.size]; try { sessionStorage.setItem("msd-size", JSON.stringify({sym: s.sym, entry: s.plan.entry, stop: s.plan.stop})); } catch (x) {} return; }
  const b = e.target.closest("[data-plan]"); if (!b) return;
  const s = TP[+b.dataset.plan], p = s.plan, q = qtyFor(p);
  copyText(`${s.sym} · ${KN[s.kind]}\nBUY above ₹${n2(p.entry)}${q ? " · Qty " + q : ""}\nSL ₹${n2(p.stop)} (${p.risk}%)\nTargets 2R ₹${n2(p.t2)} · 3R ₹${n2(p.t3)}`, "Plan copied");
});
$("copyall").addEventListener("click", () => copyText(TP.map(s => "NSE:" + s.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
if (location.hash === "#how") $("how").open = true;
document.querySelector('a[href="#how"]').addEventListener("click", () => { $("how").open = true; });
