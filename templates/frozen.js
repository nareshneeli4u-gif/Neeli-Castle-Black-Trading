// Frozen System forward test (data/frozen.json)
const rup = x => x == null ? "–" : (x < 0 ? "−₹" : "₹") + Math.abs(Math.round(x)).toLocaleString("en-IN");
const rR = x => x == null ? "–" : (x > 0 ? "+" : "") + Number(x).toFixed(2) + "R";
const dtx = s => s ? new Date(s + "T00:00").toLocaleDateString("en-IN", {day: "numeric", month: "short", year: "2-digit"}) : "–";

function fzDraw(F) {
  $("fzasof").textContent = "as of " + dtx(F.asof);
  const S = F.switch;
  const dots = (S.last10 || []).map(x => `<i class="fzdot ${x ? "on" : "off"}" title="${x ? "on" : "off"}"></i>`).join("");
  $("fzswitch").innerHTML = `<div class="fzsw ${S.on ? "on" : "off"}"><b>Market switch: ${S.on ? "ON, new buys allowed tomorrow" : "OFF, no new buys tomorrow"}</b>
    <span>Equal-weight liquid index is ${Math.abs(S.gap_pct).toFixed(2)}% ${S.gap_pct >= 0 ? "above" : "below"} its 50-day average.</span>
    <span class="fzdots" title="Last 10 sessions, oldest first">Last 10 sessions: ${dots}</span></div>`;

  // tonight's signals
  const T = F.tonight || [];
  window.__FZT = T;
  $("fzn").textContent = T.length ? T.length + (T.length === 1 ? " signal" : " signals") : "";
  const cash = F.account.cash;
  $("fzsay").innerHTML = !T.length ? "No stock met every rule today." :
    S.on ? `In priority order (tightest base first). The paper account has ${rup(cash)} cash and buys from the top while cash lasts. Quantities are for the paper account (${rup(F.account.equity)}); for your own account use 0.5% of it at risk.`
         : `<b>The market switch is OFF, so none of these will be bought tomorrow.</b> Shown so you can watch how they do.`;
  $("fzsig").innerHTML = T.length ? `<div class="scroll"><table class="mini ${S.on ? "" : "fzoff"}"><thead><tr><th>#</th><th>Stock</th><th class="r">RS</th><th class="r" title="How far the close is above the 5-day low: smaller = tighter base = goes first">Base</th><th class="r">Buy-stop above</th><th class="r" title="If it opens above this, skip it">Don't buy above</th><th class="r" title="Stop = your fill minus this amount">2×ATR</th><th class="r" title="Stop if filled exactly at the buy-stop: fill − 2×ATR">2×ATR stop (Frozen)</th><th class="r">Risk</th><th class="r">Paper qty</th><th>Note</th></tr></thead><tbody>
    ${T.map((x, i) => `<tr><td>${i + 1}</td><td><a href="${stockUrl(x.sym)}"><b>${esc(x.sym)}</b></a><div class="sm mut">${esc(x.name || "")}</div></td><td class="r">${x.rs}</td><td class="r">${x.base_pct}%</td>
      <td class="r"><b>₹${n2(x.entry)}</b></td><td class="r">₹${n2(x.max_buy)}</td><td class="r">₹${n2(x.atr2)}</td><td class="r">₹${n2(x.stop)}</td><td class="r">${x.risk_pct}%</td>
      <td class="r">${x.qty.toLocaleString("en-IN")}<div class="sm mut">${rup(x.value)}</div></td>
      <td class="sm">${x.held ? '<span class="tag">already held</span> ' : ""}${x.band ? `<span class="warn" style="padding:0">${esc(x.band)}</span>` : ""}<div><a class="sm fzj" href="journal.html#new" data-fzj="${i}" title="Open the journal with this signal filled in as Frozen · Paper">+ Journal</a></div></td></tr>`).join("")}</tbody></table></div>
    <p class="fine">A buy-stop fills only if the stock trades at or above the price tomorrow. If it opens higher (but not above "Don't buy above") you buy at the open. Set the stop from your real fill: fill − 2×ATR.</p>` : "";

  // open positions
  const O = F.open || [];
  $("fzon").textContent = O.length ? O.length + " open" : "";
  $("fzpos").innerHTML = !F.started ? '<p class="empty">The paper account starts with the signals of 16 Dec 2026 (bought the next day).</p>' :
    !O.length ? '<p class="empty">No open positions.</p>' :
    `<div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th>Bought</th><th class="r">Fill</th><th class="r">Stop</th><th class="r">Qty</th><th class="r">Close</th><th class="r">50 DMA</th><th class="r">P&amp;L</th><th class="r">R</th><th>Tomorrow</th></tr></thead><tbody>
    ${O.map(x => `<tr><td><a href="${stockUrl(x.sym)}"><b>${esc(x.sym)}</b></a>${x.band ? `<div class="sm warn" style="padding:0">${esc(x.band)}</div>` : ""}</td><td class="sm">${dtx(x.bought)}<div class="mut">${x.days} day${x.days === 1 ? "" : "s"}</div></td>
      <td class="r">₹${n2(x.fill)}</td><td class="r">₹${n2(x.stop)}</td><td class="r">${x.qty.toLocaleString("en-IN")}</td><td class="r">₹${n2(x.close)}</td><td class="r">₹${n2(x.dma50)}</td>
      <td class="r ${cls(x.pnl)}">${rup(x.pnl)}</td><td class="r ${cls(x.R)}">${rR(x.R)}</td>
      <td>${x.sell_tomorrow ? '<b class="dn">Sell at the open: closed below the 50 DMA</b>' : `Hold · stop ₹${n2(x.stop)}`}</td></tr>`).join("")}</tbody></table></div>`;

  // account
  const A = F.account;
  const k = (v, t, c) => `<div class="kpi"><b class="${c || ""}">${v}</b><span>${t}</span></div>`;
  $("fzk").innerHTML = k(rup(A.equity), "paper account value (started ₹10 lakh)") +
    k(A.ret != null ? pct(A.ret, 2) : "–", "return since 16 Dec 2026", cls(A.ret)) +
    k(A.market != null ? pct(A.market, 2) : "–", "equal-weight market, same period (no costs)", cls(A.market)) +
    k(A.trades, "closed trades") + k(A.win != null ? A.win + "%" : "–", "winners") + k(A.avgR != null ? rR(A.avgR) : "–", "average trade") +
    k(A.pf != null ? A.pf : "–", "profit factor") + k(A.mdd != null ? A.mdd + "%" : "–", "worst fall from a peak") +
    k(rup(A.invested), "in stocks now") + k(rup(A.open_risk), "open risk (to the stops)");
  const C = F.curve || [];
  if (C.length > 1) {
    const w = 640, h = 120, ys = C.map(x => x[1]), lo = Math.min(...ys, F.rules.cap), hi = Math.max(...ys, F.rules.cap), sx = i => i / (C.length - 1) * w, sy = y => h - 6 - (y - lo) / ((hi - lo) || 1) * (h - 12);
    $("fzcurve").innerHTML = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:${h}px" role="img" aria-label="Paper account value"><line x1="0" x2="${w}" y1="${sy(F.rules.cap)}" y2="${sy(F.rules.cap)}" stroke="var(--rule2)" stroke-dasharray="4 4"/>
      <polyline fill="none" stroke="var(--b)" stroke-width="2" points="${C.map((x, i) => sx(i).toFixed(1) + "," + sy(x[1]).toFixed(1)).join(" ")}"/></svg><div class="hax"><span>${dtx(C[0][0])}</span><span>dashed line = ₹10 lakh start</span><span>${dtx(C[C.length - 1][0])}</span></div>`;
  }
  const o = F.oos;
  $("fzcmp").innerHTML = `For comparison, the one-time test on ${esc(o.window)}: ${o.trades} trades, ${o.win}% winners, ${rR(o.avgR)} average, profit factor ${o.pf} (random trade order: ${o.random_pf}), +${o.ret}%, worst fall ${o.mdd}%. A few months of forward results will swing a lot either way: judge it after 50+ trades, not after 5.`;

  // closed trades
  const X = F.closed || [];
  $("fzcn").textContent = X.length ? X.length + " trades" : "";
  $("fzcl").innerHTML = !X.length ? '<p class="empty">No closed trades yet.</p>' :
    `<div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th>Bought</th><th>Sold</th><th class="r">Fill</th><th class="r">Exit</th><th class="r">Qty</th><th class="r">P&amp;L</th><th class="r">R</th><th>Why</th></tr></thead><tbody>
    ${X.map(x => `<tr><td><a href="${stockUrl(x.sym)}"><b>${esc(x.sym)}</b></a></td><td class="sm">${dtx(x.bought)}</td><td class="sm">${dtx(x.sold)}</td><td class="r">₹${n2(x.fill)}</td><td class="r">₹${n2(x.exit)}</td><td class="r">${x.qty.toLocaleString("en-IN")}</td><td class="r ${cls(x.pnl)}">${rup(x.pnl)}</td><td class="r ${cls(x.R)}">${rR(x.R)}</td><td class="sm">${esc(x.why)}</td></tr>`).join("")}</tbody></table></div>
    <p class="fine">P&amp;L after all costs and slippage, as in the tests.</p>`;
}
fetch("data/frozen.json", {cache: "no-cache"}).then(r => r.json()).then(F => isFail(F) ? ($("fzswitch").innerHTML = failNote(F)) : fzDraw(F)).catch(() => {});

// "+ Journal": open the trade journal with this signal pre-filled as System = Frozen, Account = Paper (nothing here changes the paper account)
document.addEventListener("click", e => {
  const b = e.target.closest("[data-fzj]"); if (!b || !window.__FZT) return;
  const x = window.__FZT[+b.dataset.fzj]; if (!x) return;
  try { sessionStorage.setItem("msd-j", JSON.stringify({sym: x.sym, setup: "Frozen: 20-day high breakout", entry: x.entry, stop: x.stop, qty: x.qty, system: "Frozen", acct: "Paper", sector: x.sector || ""})); } catch (err) {}
});
