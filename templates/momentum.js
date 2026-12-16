// Momentum tracker (data/momo.json)
let MO = null, MOL = "early", OPEN = null;
const MOLISTS = [["early", "Detected in the last 10 sessions", "New runs, the ones to research now: is the business behind the move?"],
  ["smooth", "Steady runners", "Worst pullback in the run 15% or less and 3+ fresh breakouts: momentum that holds."],
  ["strong", "Strong runs", "Peak return 20%+ and still within 20 points of the peak."], ["top", "Top performers", "Live runs, highest return since detection."]];
const tile = z => `<button type="button" class="motile" data-mo="${esc(z.s)}"><b>${esc(z.s)}</b> <span class="${cls(z.ret)}">${pct(z.ret)}</span>${z.give > 0.5 ? ` <span class="mut sm">· peak ${pct(z.peak)}</span>` : ""}</button>`;
function fundTags(z) {
  return (z.acc ? '<span class="tag ngood">Accumulation ✔</span>' : "") + (z.inv ? `<span class="tag ngood" title="Big investor buying in the last weeks">${esc(z.inv.split(" ").slice(0, 3).join(" "))} bought</span>` : "") +
    (z.good ? `<span class="tag ngood">${z.good} good news</span>` : "") + (z.bad ? `<span class="tag nbad">${z.bad} bad news</span>` : "");
}
function moTable(rows) {
  if (!rows.length) return '<p class="empty">Nothing in this list today.</p>';
  return `<div class="scroll"><table class="mini mot"><thead><tr><th>Stock</th><th>Detected</th><th class="r">Days</th><th class="r">Since detection</th><th class="r">Peak</th><th class="r" title="Points given back from the peak">Gave back</th><th class="r" title="Deepest fall from a high during the run">Worst pullback</th><th class="r" title="New 20-day highs on volume since detection">Fresh breakouts</th><th class="r">RS</th><th>Business side</th></tr></thead><tbody>
    ${rows.map(z => `<tr class="morow" data-mo="${esc(z.s)}"><td><a href="${stockUrl(z.s)}"><b>${esc(z.s)}</b></a><div class="sm mut">${esc(z.g)} · ${esc(z.size)}</div></td><td class="sm">${esc(z.d0)}<div class="mut">at ₹${n2(z.p0)}</div></td><td class="r">${z.days}</td><td class="r ${cls(z.ret)}"><b>${pct(z.ret)}</b></td><td class="r up">${pct(z.peak)}</td><td class="r ${z.give > 10 ? "dn" : ""}">${z.give}</td><td class="r ${z.worst <= 15 ? "up" : z.worst > 20 ? "dn" : ""}">${z.worst}%</td><td class="r">${z.nf}</td><td class="r">${rsb(z.rs)}</td><td>${fundTags(z) || '<span class="mut sm">Nothing on file: research it</span>'}</td></tr>
      ${OPEN === z.s ? `<tr class="mochart"><td colspan="10">${chartBar()}<div class="fig" data-pro="1" data-sym="${esc(z.s)}" style="height:300px"></div></td></tr>` : ""}`).join("")}</tbody></table></div>`;
}

function shortDraw() {
  const S = MO.short; if (!S) { $("moshort").hidden = true; return; }
  const card = x => `<div class="shc"><div class="shh"><a href="${stockUrl(x.s)}"><b>${esc(x.s)}</b></a>${rsb(x.rs)}<span class="mut sm">${esc(x.size)}</span><span class="shp" title="How many signals agree">${x.pts}</span></div>
    <div class="rgp mut">${esc(x.g)} · ${x.fh != null ? pct(x.fh) + " from high" : ""} · <b class="${x.e21 > 10 ? "dn" : x.e21 <= 7 ? "up" : ""}">${x.e21 != null ? pct(x.e21) : "–"}</b> above 21-day line</div>
    <ul class="stwhy">${x.why.map(w => `<li>${esc(w)}</li>`).join("")}${x.biz ? "" : "<li class='mut'>Business side: nothing on file, research it</li>"}</ul></div>`;
  const col = (t_, d, L) => `<div class="shcol"><h3>${t_} <small class="mut">${L.length}</small></h3><p class="fine">${d}</p>${L.length ? L.map(card).join("") : '<p class="empty">None today.</p>'}</div>`;
  $("shcnt").textContent = `${S.buy.length + S.wait.length + S.research.length} of ${S.n_in}`;
  $("shout").innerHTML = col("1. Closest to buyable", "Several signals agree and price is within 7% of its 21-day line. Open the stock page first.", S.buy) +
    col("2. Strong but stretched", "Great runs, more than 7% above the 21-day line (over 10% is late). Watchlist: wait for a pause or a pullback to the line.", S.wait) +
    col("3. Research the business", "New runs that passed the filters. Look at results, orders and capacity before anything else.", S.research) +
    `<details class="stre shcut"><summary>Removed by the funnel today (${S.cut.length})</summary><p class="sm">${S.cut.map(c => `<a href="${stockUrl(c.s)}"><b>${esc(c.s)}</b></a> <span class="mut">${esc(c.why)}</span>`).join(" · ")}</p></details>`;
}
function moDraw() {
  shortDraw();
  $("mocnt").textContent = `${MO.live} live runs`;
  $("motop").innerHTML = MO.top.slice(0, 10).map(tile).join("");
  $("mostrong").innerHTML = MO.strong.slice(0, 12).map(tile).join("");
  $("mochips").innerHTML = MOLISTS.map(([k, n]) => `<button type="button" class="chipf${MOL === k ? " on" : ""}" data-mol="${k}">${n} <small>${MO[k].length}</small></button>`).join("");
  $("modesc").textContent = (MOLISTS.find(x => x[0] === MOL) || [])[2] || "";
  $("moout").innerHTML = moTable(MO[MOL]);
  wireChartBar($("moout"), () => redrawPro($("moout")));
  watchCharts($("moout"));
  $("rscnt").textContent = MO.resil.length;
  $("rsdesc").innerHTML = `The market (median liquid stock) had <b>${MO.downs.length} bad days</b> in the last 30 sessions (${MO.downs.map(esc).join(", ")}), and the typical stock is ${pct(MO.mkt_fh)} from its 52-week high. These RS 70+ stocks did clearly better than the market on those days and stay within 12% of their highs. A stock that refuses to fall is often being held by someone who is not selling.`;
  $("rsout").innerHTML = MO.resil.length ? `<div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th class="r">Price</th><th class="r">RS</th><th class="r">On bad days (avg)</th><th class="r">Better than market by</th><th class="r">Green on bad days</th><th class="r">From 52-week high</th><th>Business side</th></tr></thead><tbody>
    ${MO.resil.map(z => `<tr class="morow" data-mo="${esc(z.s)}"><td><a href="${stockUrl(z.s)}"><b>${esc(z.s)}</b></a><div class="sm mut">${esc(z.g)} · ${esc(z.size)}</div></td><td class="r">₹${n2(z.c)}</td><td class="r">${rsb(z.rs)}</td><td class="r ${cls(z.on)}">${pct(z.on)}</td><td class="r up">+${z.beat} pts</td><td class="r">${z.green}%</td><td class="r">${pct(z.fh)}</td><td>${fundTags(z) || '<span class="mut sm">–</span>'}${z.st2 ? "" : ' <span class="tag">Not Stage 2</span>'}</td></tr>
      ${OPEN === z.s ? `<tr class="mochart"><td colspan="8">${chartBar()}<div class="fig" data-pro="1" data-sym="${esc(z.s)}" style="height:300px"></div></td></tr>` : ""}`).join("")}</tbody></table></div>` : '<p class="empty">Not enough market down days in the last 30 sessions to judge.</p>';
  wireChartBar($("rsout"), () => redrawPro($("rsout")));
  watchCharts($("rsout"));
  const H = MO.hist, row = (k, n) => H[k] ? `<tr${k === "market" ? ' class="tot"' : ""}><td>${n}</td><td class="r">${H[k].n.toLocaleString("en-IN")}</td><td class="r ${cls(H[k].avg40)}">${pct(H[k].avg40)}</td><td class="r ${cls(H[k].r40)}">${pct(H[k].r40)}</td><td class="r">${H[k].w40}%</td><td class="r up">${H[k].p20 ?? "–"}${H[k].p20 != null ? "%" : ""}</td><td class="r dn">${H[k].d10 ?? "–"}${H[k].d10 != null ? "%" : ""}</td></tr>` : "";
  $("mhdesc").innerHTML = `Every run that started since ${esc(MO.hist_from)} and was still alive after 20 sessions. We judge it on those first 20 sessions, then measure only the <b>next 40</b>, so the result is not flattered by what we already knew.`;
  $("mhout").innerHTML = `<div class="scroll"><table class="mini"><thead><tr><th>Runs where the first 20 sessions…</th><th class="r">Cases</th><th class="r">Next 40: average</th><th class="r">Median</th><th class="r">Up</th><th class="r">Added 20%+</th><th class="r">Fell 10%+ on the way</th></tr></thead><tbody>
    ${row("all", "Any live run")}${row("calm", "…had pullbacks of 8% or less")}${row("rough", "…had a pullback over 8%")}${row("fresh2", "…made 2+ fresh breakouts")}${row("fresh0", "…made no fresh breakout")}${row("best", "…calm, 2+ breakouts, within 5% of the high")}${row("market", "Every liquid stock (for comparison)")}</tbody></table></div>
    <div class="stlearn"><b>What this teaches</b><ul><li>A run that is still alive beats the average stock, and about 1 in 5 adds another 20%+. That small group pays for everything: <b>the edge is in riding the few big runners, not in the average one</b>.</li>
    <li>Fresh breakouts during the run are the better sign of strength. But even good runs often dip 10% on the way, so use a trailing stop (the 21 or 50-day line), not a tight one.</li>
    <li>Detection tells you <b>where to look</b>. The business (orders, capacity, earnings growth) tells you <b>whether to stay</b>. Check the "Business side" column, and research the empty ones.</li></ul></div>`;
}
document.addEventListener("click", e => {
  const c_ = e.target.closest("[data-mol]"); if (c_) { MOL = c_.dataset.mol; OPEN = null; moDraw(); return; }
  const t = e.target.closest("[data-mo]"); if (!t || e.target.closest("a") || e.target.closest(".cbar")) return;
  const s = t.dataset.mo;
  if (t.classList.contains("motile")) { const k = MOLISTS.find(([k]) => MO[k].some(z => z.s === s)); if (k) MOL = k[0]; }
  OPEN = OPEN === s ? null : s; moDraw();
  if (t.classList.contains("motile")) setTimeout(() => { const r = document.querySelector(`.morow[data-mo="${CSS.escape(s)}"]`); r && r.scrollIntoView({behavior: "smooth", block: "center"}); }, 60);
});
Promise.all([fetch("data/momo.json", {cache: "no-cache"}).then(r => r.json()), fetch("data/bars.json", {cache: "no-cache"}).then(r => r.json())])
  .then(([m, b]) => { if (isFail(m)) { $("moout").innerHTML = failNote(m); $("moshort").innerHTML = failNote(m); return; } MO = m; BARSX = b; moDraw(); }).catch(() => { $("moout").innerHTML = '<p class="empty">Builds in the evening update.</p>'; });
