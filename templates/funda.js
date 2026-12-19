// Fundamentals & news: data/news.json (collected each evening) joined with data/index.json (RS, Stage 2, scans)
const LAB = {pos: "Positive", neg: "Negative", sec: "Sector news", neu: "Neutral", rev: "Read yourself"};
const SCOPE = {company: "Company", market: "Market", macro: "RBI · SEBI · Govt", global: "World"};
let N = null, I = null, byS = {}, scanName = {}, shownN = 60, PR = {};
const REC_TYPES = new Set(["Strong results", "Guidance raised", "Beyond guidance", "Order win", "Capacity expansion", "Big investment plan", "Promoter buying", "Demerger / value unlock", "Drug / product approval", "Rating upgrade"]);
const F = {lab: "all", pick: "strong"};

function techChips(s) {
  const r = byS[s];
  if (!r) return "";
  const sc = (r[9] || []).filter(id => scanName[id]);
  return `${r[3] ? '<span class="tag k-ready">Stage 2</span>' : ""}${rsb(r[4])}${sc.length ? `<span class="tag" title="${esc(sc.map(id => scanName[id]).join(", "))}">In ${sc.length} scan${sc.length > 1 ? "s" : ""}</span>` : ""}`;
}
const symLink = s => `<a class="fsym" href="${stockUrl(s)}">${esc(s)}</a>`;
const when = w => { const d = new Date(w.replace(" ", "T") + ":00+05:30"); return isNaN(d) ? esc(w) : d.toLocaleString("en-IN", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}); };
const amt = a => a == null ? "" : `<span class="famt">₹${a >= 100 ? Math.round(a).toLocaleString("en-IN") : a.toFixed(1)} Cr</span>`;

function fItem(x, wide) {
  const secs = (x.sec || []).map(v => `<p class="fsx">${v.up.length ? `<span class="up">Helps: ${esc(v.up.join(", "))}</span>` : ""}${v.up.length && v.down.length ? " · " : ""}${v.down.length ? `<span class="dn">Hurts: ${esc(v.down.join(", "))}</span>` : ""} <span class="mut">(${esc(v.why)})</span></p>`).join("");
  return `<article class="fi ${x.l}">
    <div class="fih"><span class="fl ${x.l}">${LAB[x.l]}</span>${x.ty ? `<b class="fty">${esc(x.ty)}</b>` : ""}${amt(x.a)}${x.du ? `<span class="fdu" title="How long the effect is likely to last">${esc(x.du)}</span>` : ""}<span class="fmeta">${esc(x.src)} · ${when(x.w)}</span></div>
    <h3 class="fht">${x.u ? `<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>` : esc(x.t)}</h3>
    ${x.y.length ? `<div class="fsyms">${x.y.map(s => `<span class="fsg">${symLink(s)}${techChips(s)}</span>`).join("")}</div>` : x.co ? `<div class="fsyms mut">${esc(x.co)}</div>` : ""}
    ${x.m && x.l !== "rev" || x.ty ? `<p class="fmean">${esc(x.m)}${x.c && x.c !== "Nothing to do." ? ` <span class="fchk">Check: ${esc(x.c)}</span>` : ""}</p>` : ""}
    ${secs}
  </article>`;
}

// value lens: price marked down, business news improving
function drawRec() {
  const turnOnly = ($("recf").querySelector("[aria-pressed=true]") || {}).dataset?.r !== "all";
  const rows = Object.entries(N.tally).filter(([s, t]) => t.neg === 0 && t.types.some(x => REC_TYPES.has(x)) && PR[s] && (PR[s].from_high ?? 0) <= -20).map(([s, t]) => {
    const p = PR[s], e = p.ema || {}, turning = (e.e21 ?? -1) > 0 || (p.rsd ?? 0) > 0;
    return {s, t, p, turning, score: (turning ? 50 : 0) + (p.rs ?? 0) / 2 + t.pos * 5};
  }).filter(r => !turnOnly || r.turning).sort((a, b) => b.score - a.score).slice(0, 30);
  $("recn").textContent = rows.length;
  $("rec").innerHTML = rows.length ? `<table class="mini fpt"><thead><tr><th>Stock</th><th>Improving news</th><th>Price</th><th>Chart</th></tr></thead><tbody>${rows.map(r => {
    const news = N.items.filter(x => x.l === "pos" && x.y.includes(r.s) && REC_TYPES.has(x.ty)).slice(0, 2), e = r.p.ema || {};
    const sig = [(e.e21 ?? -1) > 0 ? "back above the 21-day line" : "still under the 21-day line", (r.p.rsd ?? 0) > 0 ? "RS rising" : "RS not rising yet", (e.e200 ?? -1) > 0 ? "above 200-day line" : "under 200-day line"];
    return `<tr><td class="sym">${symLink(r.s)}<div class="mut sm">${esc(r.p.group || "")}</div></td>
      <td>${news.map(x => `<div><b class="fty">${esc(x.ty)}</b>${amt(x.a)} ${x.u ? `<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>` : esc(x.t)}</div>`).join("")}</td>
      <td><b class="dn">${pct(r.p.from_high)}</b> <span class="mut sm">from high</span><div class="mut sm">${sig.join(" · ")}</div></td>
      <td>${techChips(r.s) || (r.p.rs != null ? rsb(r.p.rs) : "")}</td></tr>`; }).join("")}</tbody></table>`
    : '<p class="empty">No marked-down stock with improving news this week. Try "All marked-down names".</p>';
}
const MVF = {g: "", a: "", n: 40};
const MVG = [["", "All"], ["Famous investor", "Famous investors"], ["Fund house", "Mutual funds"], ["Foreign fund", "Foreign funds"], ["Insurer & government", "Insurers & govt"], ["Institution", "Other institutions"], ["Deal news", "Deal news"]];
// deals in the same stock, same day and same side (3 or more tranches) collapse into one summary row
function mvGroups(M) {
  const isDeal = m => m.kind && m.kind !== "News" && /deal/i.test(m.kind), key = m => m.w.slice(0, 10) + "|" + (m.syms || []).join(",") + "|" + m.act;
  const cnt = {}, out = [], at = {};
  M.forEach(m => { if (isDeal(m)) cnt[key(m)] = (cnt[key(m)] || 0) + 1; });
  M.forEach(m => {
    const k = isDeal(m) ? key(m) : null;
    if (k && cnt[k] >= 3) { if (at[k] == null) { at[k] = out.length; out.push({g: true, k, rows: []}); } out[at[k]].rows.push(m); }
    else out.push(m);
  });
  return out;
}
function drawMoves() {
  const all = N.moves || [], q = ($("mvq").value || "").trim().toLowerCase(), strong = $("mvstrong").checked;
  const M = all.filter(m => (!MVF.g || m.grp === MVF.g) && (!MVF.a || m.act.startsWith(MVF.a))
    && (!q || (m.inv + " " + (m.syms || []).join(" ") + " " + m.t).toLowerCase().includes(q))
    && (!strong || (m.syms || []).some(s => byS[s] && (byS[s][3] || (byS[s][9] || []).length))));
  $("mvn").textContent = M.length;
  $("mvg").innerHTML = MVG.map(([k, t]) => { const n = k ? all.filter(m => m.grp === k).length : all.length;
    return n || !k ? `<button class="pill sm" type="button" data-g="${esc(k)}" aria-pressed="${MVF.g === k}">${t} <small>${n}</small></button>` : ""; }).join("");
  const V = mvGroups(M);                 // multi-tranche block deals (same day, stock, side) become one row
  $("mvn").textContent = M.length + (V.length < M.length ? ` trades · ${V.length} rows` : "");
  const one = (m, sub, gk) => `<tr${sub ? ` class="mvsub" data-gk="${esc(gk)}" hidden` : ""}><td class="mut sm" style="white-space:nowrap">${when(m.w)}</td><td>${sub ? '<span class="mut">↳</span> ' : ""}<b>${esc(m.inv)}</b><div class="mut sm">${esc(m.grp || "")}</div></td>
     <td><span class="fl ${m.act.startsWith("Bought") ? "pos" : m.act.startsWith("Sold") ? "neg" : "neu"}">${esc(m.act)}</span><div class="mut sm">${esc(m.kind || "")}</div></td>
     <td>${(m.syms || []).length ? m.syms.map(s => `<span class="fsg">${symLink(s)}${sub ? "" : techChips(s)}</span>`).join(" ") : '<span class="mut">–</span>'}</td>
     <td class="r">${m.val != null ? "₹" + m.val.toLocaleString("en-IN") + " Cr" : ""}</td>
     <td>${m.u ? `<a href="${esc(m.u)}" target="_blank" rel="noopener">${esc(m.t)}</a>` : esc(m.t)}</td></tr>`;
  const grp = x => {
    const r = x.rows, m0 = r[0], buy = m0.act.startsWith("Bought"), who = [...new Set(r.map(m => m.inv))];
    const tot = r.reduce((a, m) => a + (m.val || 0), 0), big = [...r].sort((a, b) => (b.val || 0) - (a.val || 0)).slice(0, 3).map(m => m.inv);
    return `<tr class="mvgrp"><td class="mut sm" style="white-space:nowrap">${when(m0.w)}</td><td><b>${who.length} ${buy ? "buyers" : "sellers"}</b><div class="mut sm">${r.length} trades · institutions</div></td>
     <td><span class="fl ${buy ? "pos" : "neg"}">${esc(m0.act)}</span><div class="mut sm">Block deals, grouped</div></td>
     <td>${(m0.syms || []).map(s => `<span class="fsg">${symLink(s)}${techChips(s)}</span>`).join(" ")}</td>
     <td class="r"><b>₹${(Math.round(tot * 10) / 10).toLocaleString("en-IN")} Cr</b><div class="mut sm">total</div></td>
     <td>${esc(who.length)} institutions ${buy ? "bought" : "sold"} in the same block window. Largest: ${esc(big.join(", "))}.
       <button type="button" class="pill sm mvtog" data-gk="${esc(x.k)}" aria-expanded="false">Show ${r.length} trades</button></td></tr>`
      + r.map(m => one(m, true, x.k)).join("");
  };
  $("moves").innerHTML = M.length ? `<div class="scroll"><table class="mini fpt"><thead><tr><th>Date</th><th>Who</th><th>Action</th><th>Stock</th><th class="r">Value</th><th>What happened</th></tr></thead><tbody>${V.slice(0, MVF.n).map(x => x.g ? grp(x) : one(x)).join("")}</tbody></table></div>`
    + (N.dup_deals ? `<p class="fine">${N.dup_deals} trade${N.dup_deals > 1 ? "s" : ""} NSE listed in both its bulk and its block file ${N.dup_deals > 1 ? "are" : "is"} shown once (marked "Block + bulk deal").</p>` : "")
    : '<p class="empty">No moves match. The list fills up each evening from NSE deal files, filings and news, and keeps a year of history.</p>';
  $("mvmore").hidden = V.length <= MVF.n;
  const G = {}; (N.investors || []).forEach(([n, g]) => (G[g] = G[g] || []).push(n));
  $("mvwho").innerHTML = Object.entries(G).map(([g, ns]) => `<p><b>${esc(g)}:</b> ${esc(ns.join(", "))}</p>`).join("") + '<p class="fine">To add or remove names, just tell me.</p>';
}
$("mvg").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; MVF.g = b.dataset.g; MVF.n = 40; drawMoves(); });
$("mva").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; MVF.a = b.dataset.a; $("mva").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); MVF.n = 40; drawMoves(); });
$("mvq").addEventListener("input", () => { MVF.n = 40; drawMoves(); });
$("mvstrong").addEventListener("change", () => { MVF.n = 40; drawMoves(); });
$("mvmore").addEventListener("click", () => { MVF.n += 40; drawMoves(); });
$("moves").addEventListener("click", e => {
  const b = e.target.closest(".mvtog"); if (!b) return;
  const open = b.getAttribute("aria-expanded") !== "true";
  $("moves").querySelectorAll(`tr.mvsub[data-gk="${CSS.escape(b.dataset.gk)}"]`).forEach(r => r.hidden = !open);
  const n = $("moves").querySelectorAll(`tr.mvsub[data-gk="${CSS.escape(b.dataset.gk)}"]`).length;
  b.setAttribute("aria-expanded", String(open)); b.textContent = open ? "Hide trades" : `Show ${n} trades`;
});
function drawPicks() {
  const rows = Object.entries(N.tally).filter(([s, t]) => t.pos > 0 && t.neg === 0).map(([s, t]) => {
    const r = byS[s] || [];
    const sc = (r[9] || []).filter(id => scanName[id]).length;
    return {s, t, r, sc, score: sc * 30 + (r[3] ? 25 : 0) + (r[4] || 0) * 0.5 + t.pos * 5};
  }).filter(p => F.pick === "all" || p.sc > 0 || p.r[3]).sort((a, b) => b.score - a.score).slice(0, 30);
  $("pickn").textContent = rows.length;
  $("picks").innerHTML = rows.length ? `<table class="mini fpt"><thead><tr><th>Stock</th><th>Good news this week</th><th>Chart</th><th>Close · 5 days</th></tr></thead><tbody>${rows.map(p => {
    const news = N.items.filter(x => x.l === "pos" && x.y.includes(p.s)).slice(0, 2);
    return `<tr><td class="sym">${symLink(p.s)}<div class="mut sm">${esc(p.r[2] || "")}</div></td>
      <td>${news.map(x => `<div><b class="fty">${esc(x.ty)}</b>${amt(x.a)} ${x.u ? `<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>` : esc(x.t)}</div>`).join("")}</td>
      <td>${techChips(p.s) || '<span class="mut">not in our list</span>'}</td>
      <td>${p.r[5] != null ? n2(p.r[5]) : "–"} <span class="${cls(p.r[7])}">${pct(p.r[7])}</span></td></tr>`;
  }).join("")}</tbody></table>` : '<p class="empty">No stock has good news and a strong chart today. Try "All with good news".</p>';
}

function fnWatch() {
  const wl = (() => { try { return JSON.parse(store("msd-watch") || "[]"); } catch (e) { return []; } })();
  const xs = N.items.filter(x => x.y.some(s => wl.includes(s))).sort((a, b) => (a.l === "neg" ? 0 : 1) - (b.l === "neg" ? 0 : 1));
  $("wln").textContent = xs.length;
  $("wlist").innerHTML = !wl.length ? '<p class="empty">Your watchlist is empty. Tap ☆ Watch on any stock to add it.</p>'
    : xs.length ? xs.slice(0, 20).map(x => fItem(x)).join("") : '<p class="empty">No news this week on the stocks in your watchlist.</p>';
}

function feedRows() {
  const q = $("qf").value.trim().toLowerCase(), sc = $("scopef").value, days = +$("dayf").value, only = $("stockf").checked;
  const cut = new Date(Date.now() - (days === 1 ? 2 : days) * 864e5);
  return N.items.filter(x => (F.lab === "all" || x.l === F.lab) && (!sc || x.sc === sc) && (!only || x.y.length)
    && new Date(x.w.replace(" ", "T") + ":00+05:30") >= cut
    && (!q || (x.t + " " + x.y.join(" ") + " " + x.co + " " + x.ty).toLowerCase().includes(q)));
}
function drawFeed() {
  const rows = feedRows();
  $("feedn").textContent = rows.length;
  $("feed").innerHTML = rows.length ? rows.slice(0, shownN).map(x => fItem(x)).join("") : '<p class="empty">Nothing matches.</p>';
  $("more").hidden = rows.length <= shownN;
}
function drawLabs() {
  const cnt = {all: N.items.length}; N.items.forEach(x => cnt[x.l] = (cnt[x.l] || 0) + 1);
  $("labf").innerHTML = [["all", "All"], ...Object.entries(LAB)].map(([k, t]) => `<button class="pill sm fb-${k}" type="button" data-l="${k}" aria-pressed="${F.lab === k}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
}

function drawSect() {
  const m = {};
  N.items.forEach(x => (x.sec || []).forEach(v => {
    v.up.forEach(s => { (m[s] = m[s] || {up: 0, dn: 0, why: new Set()}).up++; m[s].why.add(v.why); });
    v.down.forEach(s => { (m[s] = m[s] || {up: 0, dn: 0, why: new Set()}).dn++; m[s].why.add(v.why); });
  }));
  const rows = Object.entries(m).sort((a, b) => (b[1].up - b[1].dn) - (a[1].up - a[1].dn));
  $("sect").innerHTML = rows.length ? `<table class="mini"><thead><tr><th>Sector</th><th>Good news</th><th>Bad news</th><th>Why</th></tr></thead><tbody>${rows.map(([s, v]) =>
    `<tr><td><b>${esc(s)}</b></td><td class="up">${v.up || ""}</td><td class="dn">${v.dn || ""}</td><td class="mut">${esc([...v.why].join(" · "))}</td></tr>`).join("")}</tbody></table>`
    : '<p class="empty">No big-picture news this week.</p>';
}

function drawSrc() {
  $("srcs").innerHTML = `<p class="fine">Last collected: ${esc(N.fetched || "–")} IST · ${N.routine || 0} routine filings hidden${N.noise ? ` · ${N.noise} non-market items hidden (PIB political / cultural notes, BBC lifestyle stories)` : ""}.</p><table class="mini"><tbody>${(N.report || []).map(r =>
    `<tr><td>${esc(r.src)}</td><td>${r.ok ? `<span class="up">✓ ${r.got} items, ${r.new} new</span>` : `<span class="dn">✗ could not read</span> <span class="mut sm">${esc(r.err || "")}</span>`}</td></tr>`).join("")}</tbody></table>`;
}

async function fBoot() {
  try {
    const [a, b] = await Promise.all([fetch("data/news.json", {cache: "no-cache"}), fetch("data/index.json", {cache: "no-cache"})]);
    N = await a.json(); I = await b.json();
    if (isFail(N)) { $("feed").innerHTML = failNote(N); return; }
    try { PR = await (await fetch("data/stocks.json", {cache: "no-cache"})).json(); } catch (e) { PR = {}; }
  } catch (e) {
    $("feed").innerHTML = '<p class="empty">News has not been collected yet. It appears after the next evening update.</p>'; return;
  }
  (I.stocks || []).forEach(r => byS[r[0]] = r);
  (I.scans || []).forEach(x => { if (!x.m && x.id !== "most") scanName[x.id] = x.name; });
  const hq = decodeURIComponent((location.hash.match(/q=([^&]+)/) || [])[1] || "");
  if (hq) { $("qf").value = hq; $("stockf").checked = true; setTimeout(() => $("ffeed").scrollIntoView(), 50); }
  drawLabs(); drawRec(); drawMoves(); drawPicks(); fnWatch(); drawFeed(); drawSect(); drawSrc();
}
$("recf").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; $("recf").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawRec(); });
$("labf").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.lab = b.dataset.l; shownN = 60; drawLabs(); drawFeed(); });
$("pickf").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.pick = b.dataset.k; $("pickf").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawPicks(); });
["scopef", "dayf", "stockf"].forEach(id => $(id).addEventListener("change", () => { shownN = 60; drawFeed(); }));
$("qf").addEventListener("input", () => { shownN = 60; drawFeed(); });
$("more").addEventListener("click", () => { shownN += 60; drawFeed(); });
fBoot();

// ---------------- accumulation footprints + operator warnings (data/accum.json)
let AC = null, ACF = "conf";
const ACSIG = [["nh", "Near 52-week high"], ["offl", "Well off the 52-week low"], ["up3", "Up over 3 months"], ["up9", "Up over 9 months"], ["grp", "Strong industry group"], ["foot", "Big-volume up day with real delivery (20 days)"], ["dlv", "Delivery rising vs the last 3 months"]];
function acDraw() {
  if (!AC) return;
  const R = AC.rows.filter(r => ACF === "all" || (ACF === "conf" ? r.conf : ACF === "s6" ? r.score >= 6 : r.setup === ACF));
  $("accnt").textContent = `${AC.n_conf} confirmed · ${AC.passed} passed the gate`;
  const chip = (k, n, c_) => `<button type="button" class="chipf${ACF === k ? " on" : ""}" data-acf="${k}">${n} <small>${c_}</small></button>`;
  $("acchips").innerHTML = chip("conf", "Confirmed", AC.n_conf) + chip("s6", "Score 6+", AC.rows.filter(r => r.score >= 6).length) + ["Demand day", "Near pivot", "Quiet dip", "Building"].map(k => chip(k, k, AC.rows.filter(r => r.setup === k).length)).join("") + chip("all", "All that passed", AC.passed);
  const tick = b => b ? '<span class="up">✔</span>' : '<span class="mut">·</span>';
  const g = (v, ok) => `<td class="r ${ok ? "up" : ""}">${v ?? "–"}</td>`;
  $("acout").innerHTML = R.length ? `<div class="scroll"><table class="mini acc"><thead><tr><th>Stock</th><th class="r">Price</th><th class="r">Vol ×</th><th class="r">RS</th><th class="r">% of high</th><th class="r">1M</th><th class="r">3M</th><th class="r">Group RS</th><th class="r">Score</th>${ACSIG.map(([k, n]) => `<th class="c" title="${esc(n)}">${{nh: "Near H52", offl: "Off L52", up3: "3M up", up9: "9M up", grp: "Group", foot: "Vol foot", dlv: "Delivery ↑"}[k]}</th>`).join("")}<th class="r" title="Volume on up days ÷ volume on down days, 20 days">Up/Dn vol</th><th class="r" title="Chaikin money flow, 20 days">CMF</th><th class="r" title="On-balance volume over 20 days, % of volume">OBV %</th><th class="r" title="High-to-low range of 20 days">Range 20D</th><th class="r" title="Average delivery %: last 20 days / previous 60 days">Delivery %</th><th class="c">Confirmed</th><th>Setup</th></tr></thead><tbody>
    ${R.map(r => `<tr><td><a href="${stockUrl(r.s)}"><b>${esc(r.s)}</b></a><div class="sm mut">${esc(r.g)}</div></td><td class="r">₹${n2(r.c)} <span class="${cls(r.chg)} sm">${pct(r.chg)}</span></td>${g(r.vx != null ? r.vx + "×" : null, r.vx >= 1.5)}<td class="r">${rsb(r.rs)}</td><td class="r">${r.h52}%</td><td class="r ${cls(r.m1)}">${pct(r.m1)}</td><td class="r ${cls(r.m3)}">${pct(r.m3)}</td><td class="r">${r.gp}</td><td class="r"><b class="scorebox s${r.score}">${r.score}</b></td>${ACSIG.map(([k]) => `<td class="c">${tick(r.sig[k])}</td>`).join("")}${g(r.updn != null ? r.updn + "×" : null, r.updn >= AC.conf.updn)}${g(r.cmf, r.cmf >= AC.conf.cmf)}${g(r.obv != null ? r.obv + "%" : null, r.obv >= AC.conf.obv)}${g(r.rng != null ? r.rng + "%" : null, r.rng <= AC.conf.rng)}<td class="r ${r.d20 > r.d60 ? "up" : ""}">${r.d20 ?? "–"}% <span class="sm mut">/ ${r.d60 ?? "–"}%</span></td><td class="c">${r.conf ? '<span class="tag k-ready">✔</span>' : ""}</td><td><span class="tag ${r.setup === "Demand day" ? "ngood" : r.setup === "Near pivot" ? "k-ready" : ""}">${esc(r.setup)}</span></td></tr>`).join("")}</tbody></table></div>`
    : `<p class="empty">No stock matches this view today.</p>`;
  const H = AC.hist || {}, hrow = (k, n) => H[k] ? `<tr><td>${n}</td><td class="r">${H[k].n.toLocaleString("en-IN")}</td><td class="r ${cls(H[k].avg)}">${pct(H[k].avg)}</td><td class="r">${H[k].win}%</td><td class="r up">${H[k].big}%</td><td class="r dn">${H[k].bad}%</td></tr>` : "";
  $("achist").innerHTML = `<details class="stre"><summary><b>Does it work?</b> The same rules every 5th session, ${esc(AC.hist_from)} to ${esc(AC.hist_to)}: what happened over the next 20 sessions</summary>
    <div class="scroll"><table class="mini"><thead><tr><th>Group</th><th class="r">Cases</th><th class="r">Average</th><th class="r">Up after 20d</th><th class="r">Gained 10%+</th><th class="r">Fell 8%+</th></tr></thead><tbody>
    ${hrow("all", "Every liquid stock")}${hrow("gate", "Passed the gate")}${hrow("score6", "Score 6+")}${hrow("conf", "Confirmed")}${hrow("best", "Confirmed and score 6+")}</tbody></table></div>
    <p class="fine">What this says: accumulation footprints mostly <b>cut the bad outcomes</b> (fewer stocks falling 8% or more) rather than adding big winners. They tell you a stock is being held, not when it will move. Use them to choose between setups, and let the breakout and your rules time the entry.</p></details>`;
  $("opcnt").textContent = AC.flags.length;
  $("opout").innerHTML = AC.flags.length ? `<div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th>Size</th><th class="r">RS</th><th class="r">1M</th><th>What we see</th></tr></thead><tbody>${AC.flags.map(f => `<tr><td><a href="${stockUrl(f.s)}"><b>${esc(f.s)}</b></a></td><td class="sm">${esc(f.size)}</td><td class="r">${rsb(f.rs)}</td><td class="r ${cls(f.m1)}">${pct(f.m1)}</td><td class="sm">${f.why.map(esc).join("<br>")}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No warning signs today.</p>`;
}
document.addEventListener("click", e => { const b = e.target.closest("[data-acf]"); if (!b) return; ACF = b.dataset.acf; acDraw(); });
fetch("data/accum.json", {cache: "no-cache"}).then(r => r.json()).then(j => { if (isFail(j)) { $("acout").innerHTML = failNote(j); $("opout").innerHTML = failNote(j); return; } AC = j; acDraw(); }).catch(() => { $("acout").innerHTML = '<p class="empty">Builds in the evening update.</p>'; });
