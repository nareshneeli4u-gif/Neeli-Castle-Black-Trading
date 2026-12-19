// Chart study: good-looking shapes in any stock (data/study.json), charts from data/bars.json
let ST = null, PAT = "", STR = "strong", NEAR = false, NOSC = false, AL = false, SHOWN = 24;
const PN = {};
const OUTL = {worked: ["Worked", "up"], stopped: ["Stopped out", "dn"], open: ["Triggered, still open", ""], "no trigger": ["No breakout yet", "mut"]};

function chipsTop() {
  const cnt = k => ST.cards.filter(c => (!k || c.p === k || (c.also || []).includes(k))).length;
  $("stpat").innerHTML = [["", "All shapes"], ...ST.patterns.map(p => [p.id, p.name])].map(([k, n]) =>
    `<button type="button" class="chipf${PAT === k ? " on" : ""}" data-pat="${k}">${esc(n)} <small>${cnt(k)}</small></button>`).join("");
  $("ststr").innerHTML = [["strong", "Strong (RS 70+ & Stage 2)"], ["all", "All stocks"], ["other", "Not strong yet"]].map(([k, n]) =>
    `<button type="button" class="chipf${STR === k ? " on" : ""}" data-str="${k}">${esc(n)} <small>${ST.cards.filter(c => k === "all" || (k === "strong") === c.strong).length}</small></button>`).join("");
  $("stmore").innerHTML = `<button type="button" class="chipf${AL ? " on" : ""}" data-al="1" title="Price above the 10-day line, and 10 > 21 > 50 > 200-day lines">EMAs aligned <small>${ST.cards.filter(c => c.al).length}</small></button>`+`<button type="button" class="chipf${NEAR ? " on" : ""}" data-near="1">Within 3% of pivot</button><button type="button" class="chipf${NOSC ? " on" : ""}" data-nosc="1">Not in any of our scans</button>`;
  const d = ST.patterns.find(p => p.id === PAT);
  $("stpdesc").textContent = d ? d.desc : "Pick a shape to read what it is.";
}

function list() {
  let r = ST.cards.filter(c => (!PAT || c.p === PAT || (c.also || []).includes(PAT)) && (STR === "all" || (STR === "strong") === c.strong) && (!NEAR || (c.dist >= 0 && c.dist <= 3)) && (!NOSC || !c.nsc) && (!AL || c.al));
  const so = $("stsort").value;
  r.sort((a, b) => so === "dist" ? Math.abs(a.dist) - Math.abs(b.dist) : so === "rs" ? (b.rs ?? -1) - (a.rs ?? -1) : b.b - a.b);
  return r;
}

function drawCards() {
  const r = list(), show = r.slice(0, SHOWN);
  $("stcount").textContent = `${r.length} of ${ST.cards.length}`;
  $("stout").innerHTML = r.length ? chartBar() + `<div class="cgrid">${show.map(c => `<article class="cg">
      <div class="cgh"><a href="${stockUrl(c.s)}"><b>${esc(c.s)}</b></a><span class="cgp">₹${n2(c.c)} <span class="${cls(c.chg)}">${pct(c.chg)}</span></span><span class="beau" title="How clean the chart looks, 0 to 100">${c.b}</span></div>
      <div class="cgt"><span class="tag k-ready">${esc(PN[c.p] || c.p)}</span>${(c.also || []).map(a => `<span class="tag">${esc(PN[a] || a)}</span>`).join("")}${rsb(c.rs)}${c.st2 ? '<span class="tag k-ready">Stage 2</span>' : '<span class="tag">Not Stage 2</span>'}${c.nsc ? `<span class="tag ngood">In ${c.nsc} of our scans</span>` : ""}${c.al ? '<span class="tag ngood">EMAs aligned</span>' : ""}${c.down ? '<span class="tag nbad">Weak trend</span>' : ""}</div>
      <div class="fig cgf" data-pro="1" data-sym="${esc(c.s)}" data-pv="${c.pv}" data-lo="${c.lo}"></div>
      <ul class="stwhy">${c.why.map(w => `<li>${esc(w)}</li>`).join("")}<li>Watch: a close above <b>₹${n2(c.pv)}</b> (${c.dist >= 0 ? pct(c.dist) + " away" : "already above"}) on good volume${c.strong ? "" : ". Not strong yet: your rules would wait for RS and Stage 2"}.</li></ul>
      <div class="cgf2"><span class="mut sm">${esc(c.g)}</span><a class="sm" href="${tvUrl(c.s)}" target="_blank" rel="noopener">TradingView ↗</a></div>
    </article>`).join("")}</div>` : `<p class="empty">No chart matches these choices today.</p>`;
  $("stmorebtn").hidden = r.length <= SHOWN;
  wireChartBar($("stout"), () => redrawPro($("stout")));
  (CHOPT.span > 125 ? loadBarsLong() : Promise.resolve()).then(() => watchCharts($("stout")));
}

function drawRecent() {
  $("strdesc").innerHTML = `The same detector, run on the market as it was 10 and 20 sessions ago (best-looking 30 each). "Worked" = after a close above the pivot it gained ${ST.rules.goal}% before falling ${ST.rules.stop}%. This is how we keep the page honest.`;
  $("strout").innerHTML = ST.recent.map(g => {
    const c = {}; g.rows.forEach(r => c[r.out] = (c[r.out] || 0) + 1);
    return `<details class="stre"${g.back === 20 ? " open" : ""}><summary><b>${g.back} sessions ago</b> (${esc(g.date)}) · ${Object.entries(OUTL).map(([k, [n]]) => c[k] ? `${n}: ${c[k]}` : "").filter(Boolean).join(" · ")}</summary>
      <div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th>Shape</th><th class="r">Beauty</th><th>Strong then?</th><th class="r">Pivot</th><th>What happened</th><th class="r">Best since</th><th class="r">Now vs then</th></tr></thead><tbody>
      ${g.rows.map(r => `<tr><td><a href="${stockUrl(r.s)}"><b>${esc(r.s)}</b></a></td><td class="sm">${esc(PN[r.p] || r.p)}</td><td class="r">${r.b}</td><td>${r.strong ? '<span class="tag k-ready">Yes</span>' : '<span class="tag">No</span>'}</td><td class="r">₹${n2(r.pv)}</td><td class="${(OUTL[r.out] || ["", ""])[1]}">${esc((OUTL[r.out] || [r.out])[0])}</td><td class="r up">${pct(r.best)}</td><td class="r ${cls(r.chg)}">${pct(r.chg)}</td></tr>`).join("")}
      </tbody></table></div></details>`; }).join("");
}

function drawHist() {
  $("sthdesc").innerHTML = `Every 5th session from ${esc(ST.hist_from)} to ${esc(ST.hist_to)}, the same detector found these shapes. For each, did price close above the pivot within ${ST.rules.fwd} sessions (triggered), and after that did it gain ${ST.rules.goal}% before falling ${ST.rules.stop}%? Split by whether the stock was already strong (RS 70+ and Stage 2) on that day.`;
  const cell = x => x ? `<td class="r">${x.n}</td><td class="r">${x.trig}%</td><td class="r up">${x.worked ?? "–"}%</td><td class="r dn">${x.stopped ?? "–"}%</td><td class="r ${cls(x.avg)}">${pct(x.avg)}</td>` : `<td colspan="5" class="mut">–</td>`;
  $("sthout").innerHTML = `<div class="scroll"><table class="mini sth"><thead><tr><th rowspan="2">Shape</th><th colspan="5" class="cgrp">Strong stocks (RS 70+ & Stage 2)</th><th colspan="5" class="cgrp">Not strong</th></tr>
    <tr>${"<th class='r'>Found</th><th class='r'>Triggered</th><th class='r'>Worked</th><th class='r'>Stopped</th><th class='r'>Avg after 20d</th>".repeat(2)}</tr></thead><tbody>
    ${ST.hist.map(h => `<tr${h.p === "all" ? ' class="tot"' : ""}><td><b>${esc(h.p === "all" ? "All shapes" : PN[h.p] || h.p)}</b></td>${cell(h.strong)}${cell(h.other)}</tr>`).join("")}</tbody></table></div>`;
  const all = ST.hist.find(h => h.p === "all") || {};
  const best = ST.hist.filter(h => h.p !== "all" && h.strong && h.strong.n >= 50).sort((a, b) => (b.strong.avg ?? -9) - (a.strong.avg ?? -9))[0];
  $("sthsum").innerHTML = `<div class="stlearn"><b>What this teaches</b><ul>
    <li>A beautiful shape on its own is close to a coin toss: about ${all.strong && all.other ? Math.min(all.strong.worked, all.other.worked) + "–" + Math.max(all.strong.worked, all.other.worked) : "–"}% reach +${ST.rules.goal}% before −${ST.rules.stop}%, and about ${all.other ? all.other.stopped : "–"}% get stopped. Beauty finds candidates; it does not make the trade.</li>
    ${best ? `<li>Best shape for strong stocks in this period: <b>${esc(PN[best.p])}</b> (${best.strong.worked}% worked, average ${pct(best.strong.avg)}).</li>` : ""}
    <li>What lifts the odds is what your trade rules add on top: a strong market, a leading group, a tight stop, buying the breakout day with volume, and selling losers fast.</li>
    <li>Use this page to train your eye and to spot names early. Move a name to your watchlist, and buy only when your rules say yes.</li></ul></div>`;
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-pat],[data-str],[data-near],[data-nosc],[data-al]"); if (!t || !ST) return;
  if (t.dataset.pat != null) PAT = t.dataset.pat; else if (t.dataset.str) STR = t.dataset.str; else if (t.dataset.near) NEAR = !NEAR; else if (t.dataset.nosc) NOSC = !NOSC; else if (t.dataset.al) AL = !AL;
  SHOWN = 24; chipsTop(); drawCards();
});
$("stsort").addEventListener("change", drawCards);
$("stmorebtn").addEventListener("click", () => { SHOWN += 24; drawCards(); });

(async () => {
  try {
    const [s, b] = await Promise.all([fetch("data/study.json", {cache: "no-cache"}).then(r => r.json()), fetch("data/bars.json", {cache: "no-cache"}).then(r => r.json())]);
    if (isFail(s)) { $("stout").innerHTML = failNote(s); return; }
    ST = s; BARSX = b; ST.patterns.forEach(p => PN[p.id] = p.name);
    if (CHOPT.span > 125) await loadBarsLong();
    chipsTop(); drawCards(); drawRecent(); drawHist();
  } catch (e) { $("stout").innerHTML = `<p class="empty">Chart study is not ready yet. It is built in the evening update.</p>`; }
})();
