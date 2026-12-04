const V = D.variants || {}, M = V.main ? V.main.stats : null, BN = D.bench;
const rupee = x => x == null ? "–" : "₹" + Math.round(x).toLocaleString("en-IN");
const lakh = x => x == null ? "–" : x >= 1e7 ? "₹" + (x / 1e7).toFixed(2) + " Cr" : "₹" + (x / 1e5).toFixed(2) + " L";
if (!M) { $("head").textContent = "No backtest results yet."; }
else {
  const verdict = M.cagr == null ? "" : !BN ? (M.cagr > 0 ? "made money" : "lost money")
    : M.cagr > BN.cagr + 3 ? "beat the Nifty 50" : M.cagr > 0 ? "made money but did not clearly beat the Nifty 50" : "lost money";
  $("head").textContent = `${rupee(D.capital)} became ${rupee(M.final)} in ${M.years} years: the strategy ${verdict}.`;
  $("lede").textContent = `From ${D.start_txt} to ${D.asof_txt}: ${M.cagr}% a year on average (Nifty 50 ETF: ${BN ? BN.cagr + "%" : "not available"}). ` +
    `The worst fall from a peak was ${M.maxdd}%${BN ? ` (Nifty: ${BN.maxdd}%)` : ""}, and the longest time below a previous best was ${M.dd_days} trading days. ` +
    `${M.trades} trades, ${M.win}% winners; an average winner made ${M.avg_win}% and an average loser lost ${Math.abs(M.avg_loss)}%.`;
  $("kpis").innerHTML = [
    [lakh(M.final), "final value, after all charges"], [M.cagr + "%", "average yearly growth (CAGR)"], [M.maxdd + "%", "worst fall from a peak"],
    [M.win + "%", "of trades were winners"], [M.pf ?? "–", "profit factor (wins ÷ losses, above 1.5 is good)"], [M.hold + " days", "average holding time"],
    [M.streak, "longest run of losing trades"], [BN ? lakh(BN.final) : "–", "same money in the Nifty 50 ETF"]
  ].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");
}
// equity chart
const SER = [["main", "Your rules", "--teal"], ["fast", "Faster exit (10 EMA)", "--e21"], ["filter", "Your rules + weak-market filter", "--e50"]]
  .filter(([k]) => V[k]).map(([k, n, c]) => ({n, c, pts: V[k].curve}));
if (BN) SER.push({n: "Nifty 50 ETF (buy and hold)", c: "--mut", pts: BN.curve, dash: true});
let LOG = true;
$("eqleg").innerHTML = SER.map(s => `<span><i style="background:var(${s.c})"></i>${esc(s.n)}</span>`).join("");
function drawEq() {
  const el = $("eq"), W = el.clientWidth, H = el.clientHeight; if (!W || !SER.length) return;
  const all = SER.flatMap(s => s.pts.map(p => p[1])).filter(x => x > 0);
  const f = LOG ? Math.log : (x => x), lo = f(Math.min(...all)), hi = f(Math.max(...all));
  const dates = SER[0].pts.map(p => p[0]), n = dates.length, pl = 64, pr = 12, pt = 12, pb = 26;
  const X = i => pl + i / Math.max(1, n - 1) * (W - pl - pr), Y = v => pt + (hi - f(v)) / (hi - lo || 1) * (H - pt - pb);
  const idx = Object.fromEntries(dates.map((d, i) => [d, i]));
  let s = "";
  const ticks = LOG ? [...new Set([1, 2, 5].flatMap(m => [1e4, 1e5, 1e6, 1e7, 1e8].map(b => m * b)))].filter(v => f(v) >= lo && f(v) <= hi) : Array.from({length: 5}, (_, k) => Math.exp ? lo + (hi - lo) * k / 4 : 0);
  ticks.forEach(v => { const y = Y(v); s += `<line x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}" stroke="${css("--rule")}"/><text x="${pl - 6}" y="${y + 4}" text-anchor="end" font-size="11" fill="${css("--mut")}" font-family="JetBrains Mono,monospace">${v >= 1e7 ? (v / 1e7).toFixed(v % 1e7 ? 1 : 0) + "Cr" : (v / 1e5).toFixed(v % 1e5 ? 1 : 0) + "L"}</text>`; });
  let yr = ""; dates.forEach((d, i) => { const y4 = d.slice(0, 4); if (y4 !== yr) { yr = y4; s += `<text x="${X(i)}" y="${H - 8}" font-size="11" fill="${css("--mut")}" font-family="JetBrains Mono,monospace">${y4}</text>`; } });
  SER.slice().reverse().forEach(se => {
    const pts = se.pts.filter(p => idx[p[0]] != null && p[1] > 0).map(p => `${X(idx[p[0]])},${Y(p[1])}`).join(" ");
    s += `<polyline points="${pts}" fill="none" stroke="${css(se.c)}" stroke-width="${se.n === "Your rules" ? 2.6 : 1.6}" ${se.dash ? 'stroke-dasharray="5 4"' : ""}/>`;
  });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
function drawDD() {
  const el = $("dd"), W = el.clientWidth, H = el.clientHeight; if (!W || !V.main) return;
  const pts = V.main.curve; let peak = 0; const dd = pts.map(p => { peak = Math.max(peak, p[1]); return p[1] / peak - 1; });
  const mn = Math.min(...dd, -0.01), pl = 64, pr = 12, n = dd.length;
  const X = i => pl + i / Math.max(1, n - 1) * (W - pl - pr), Y = v => 6 + v / mn * (H - 16);
  let s = `<line x1="${pl}" x2="${W - pr}" y1="${Y(0)}" y2="${Y(0)}" stroke="${css("--rule")}"/>`;
  [-0.1, -0.2, -0.3, -0.4, -0.5].filter(v => v >= mn).forEach(v => { s += `<text x="${pl - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="10.5" fill="${css("--mut")}" font-family="JetBrains Mono,monospace">${v * 100}%</text><line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${css("--rule")}" stroke-dasharray="2 3"/>`; });
  s += `<polygon points="${X(0)},${Y(0)} ${dd.map((v, i) => `${X(i)},${Y(v)}`).join(" ")} ${X(n - 1)},${Y(0)}" fill="${css("--clay")}" opacity=".55"/>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
$("scale").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; LOG = b.dataset.s === "log"; $("scale").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawEq(); });
const ro = new ResizeObserver(() => { drawEq(); drawDD(); }); ro.observe($("eq"));
// Monte Carlo
const mc = D.mc;
if (mc) {
  $("mcintro").textContent = `The ${mc.trades} real trades were reshuffled into ${mc.sims.toLocaleString("en-IN")} different orders, as if luck had dealt them differently. This shows how much of the result depends on luck, and how rough the ride can get.`;
  $("mc").innerHTML = [
    [mc.p_profit + "%", "of the reshuffles ended in profit over the full period"], [mc.p_profit_1y + "%", "were in profit after the first year"],
    [mc.median_cagr + "%", `typical yearly growth (bad luck: ${mc.bad_cagr}%, good luck: ${mc.good_cagr}%)`],
    [mc.p_dd30 + "%", "chance of a fall of 30% or more from a peak at some point"], [mc.p_dd50 + "%", "chance of a fall of 50% or more"],
    [mc.p_half + "%", "chance the account dropped below half of the starting money"]
  ].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
} else $("mcintro").textContent = "Not enough trades to estimate.";
// yearly table
const yrs = [...new Set(Object.values(V).flatMap(v => Object.keys(v.stats.yearly || {})))].sort();
const byr = {}; if (BN) { let prev = null, last = {}; BN.curve.forEach(([d, x]) => { last[d.slice(0, 4)] = x; }); let start = BN.curve.length ? BN.curve[0][1] : null;
  Object.keys(last).sort().forEach(y => { byr[y] = ((last[y] / (prev ?? start)) - 1) * 100; prev = last[y]; }); }
$("ytab").innerHTML = `<thead><tr><th>Year</th>${SER.filter(s => !s.dash).map(s => `<th class="r">${esc(s.n)}</th>`).join("")}${BN ? '<th class="r">Nifty 50 ETF</th>' : ""}</tr></thead><tbody>` +
  yrs.map(y => `<tr><td><b>${y}</b></td>${["main", "fast", "filter"].filter(k => V[k]).map(k => { const x = V[k].stats.yearly[y]; return `<td class="r ${cls(x)}">${pct(x)}</td>`; }).join("")}${BN ? `<td class="r ${cls(byr[y])}">${pct(byr[y])}</td>` : ""}</tr>`).join("") + "</tbody>";
// comparison table
const rows = [["final", "Final value", rupee], ["cagr", "Yearly growth (CAGR)", x => x + "%"], ["maxdd", "Worst fall from a peak", x => x + "%"], ["dd_days", "Longest time below a previous best", x => x + " days"],
  ["trades", "Trades", x => x], ["win", "Winning trades", x => x + "%"], ["avg_win", "Average winner", x => pct(x)], ["avg_loss", "Average loser", x => pct(x)],
  ["pf", "Profit factor", x => x ?? "–"], ["hold", "Average holding", x => x + " days"], ["streak", "Longest losing streak", x => x + " trades"], ["exposure", "Money invested on average", x => x + "%"]];
const ks = ["main", "fast", "filter"].filter(k => V[k]);
$("ctab").innerHTML = `<thead><tr><th></th>${ks.map(k => `<th class="r">${esc(V[k].label)}</th>`).join("")}${BN ? '<th class="r">Nifty 50 ETF</th>' : ""}</tr></thead><tbody>` +
  rows.map(([k, t, f]) => `<tr><th scope="row" style="font-weight:600;color:var(--ink2)">${t}</th>${ks.map(v => `<td class="r">${V[v].stats[k] == null ? "–" : f(V[v].stats[k])}</td>`).join("")}${BN ? `<td class="r">${k === "final" ? rupee(BN.final) : k === "cagr" ? BN.cagr + "%" : k === "maxdd" ? BN.maxdd + "%" : "–"}</td>` : ""}</tr>`).join("") + "</tbody>";
// trades
const TR = (D.trades || []).slice().reverse();
$("tn").textContent = `${D.ntrades} in total`;
$("ttab").innerHTML = `<thead><tr><th>Stock</th><th>Bought</th><th class="r">Buy ₹</th><th>Sold</th><th class="r">Sell ₹</th><th class="r">Shares</th><th class="r">Profit ₹</th><th class="r">Return</th><th class="r">Days</th><th>Why sold</th></tr></thead><tbody>` +
  TR.map(t => `<tr><td><a href="${tvUrl(t.sym)}" target="_blank" rel="noopener"><b>${esc(t.sym)}</b></a></td><td>${t.buy_date}</td><td class="r">${n2(t.buy)}</td><td>${t.sell_date}</td><td class="r">${n2(t.sell)}</td><td class="r">${t.shares}</td><td class="r ${cls(t.pnl)}">${Math.round(t.pnl).toLocaleString("en-IN")}</td><td class="r ${cls(t.ret)}">${pct(t.ret)}</td><td class="r">${t.days}</td><td>${esc(t.why)}</td></tr>`).join("") + "</tbody>";
if ((D.open || []).length) $("openpos").innerHTML = `<p class="desc" style="margin-top:14px"><b>Still held at the end:</b> ${D.open.map(p => `${esc(p.sym)} (${pct(p.ret)})`).join(", ")}</p>`;
const A = D.assume || {};
$("rul").innerHTML = [
  `Starting money ${rupee(D.capital)}, split into ${A.slots} equal slots. Each slot is 1/${A.slots} of the whole account at that time, so profits and losses roll on.`,
  "Every evening the Top 10 is chosen exactly as on the Top 10 page (Stage 2, RS 70+, at or near the pivot, six checks, at most 2 per sector).",
  `Each morning every empty slot buys the best-ranked stock from the previous evening's list that is not already held, at the open plus ${A.entry_slip}% (stand-in for the 9:15–9:16 high). Skipped if it opens below its stop.`,
  `Stop loss: the setup's stop. Sold at the stop, or at the open if it opened below, minus ${A.stop_slip}%.`,
  `Momentum exit: from the second day, a close below the 21-day EMA sells at the close minus ${A.exit_slip}% (stand-in for the 3:15–3:16 low).`,
  `Charges: ${A.buy_cost}% on buys (STT, stamp duty, exchange and SEBI fees, GST), ${A.sell_cost}% on sales, plus ₹${A.dp} DP charge per sale. Zero brokerage.`,
  "The benchmark buys the Nifty 50 ETF (NIFTYBEES) with the same money on the first day and holds it."
].map(x => `<li>${esc(x)}</li>`).join("");
