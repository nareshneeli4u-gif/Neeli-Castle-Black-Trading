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
function drawMoves() {
  const all = N.moves || [], q = ($("mvq").value || "").trim().toLowerCase(), strong = $("mvstrong").checked;
  const M = all.filter(m => (!MVF.g || m.grp === MVF.g) && (!MVF.a || m.act.startsWith(MVF.a))
    && (!q || (m.inv + " " + (m.syms || []).join(" ") + " " + m.t).toLowerCase().includes(q))
    && (!strong || (m.syms || []).some(s => byS[s] && (byS[s][3] || (byS[s][9] || []).length))));
  $("mvn").textContent = M.length;
  $("mvg").innerHTML = MVG.map(([k, t]) => { const n = k ? all.filter(m => m.grp === k).length : all.length;
    return n || !k ? `<button class="pill sm" type="button" data-g="${esc(k)}" aria-pressed="${MVF.g === k}">${t} <small>${n}</small></button>` : ""; }).join("");
  $("moves").innerHTML = M.length ? `<div class="scroll"><table class="mini fpt"><thead><tr><th>Date</th><th>Who</th><th>Action</th><th>Stock</th><th class="r">Value</th><th>What happened</th></tr></thead><tbody>${M.slice(0, MVF.n).map(m =>
    `<tr><td class="mut sm" style="white-space:nowrap">${when(m.w)}</td><td><b>${esc(m.inv)}</b><div class="mut sm">${esc(m.grp || "")}</div></td>
     <td><span class="fl ${m.act.startsWith("Bought") ? "pos" : m.act.startsWith("Sold") ? "neg" : "neu"}">${esc(m.act)}</span><div class="mut sm">${esc(m.kind || "")}</div></td>
     <td>${(m.syms || []).length ? m.syms.map(s => `<span class="fsg">${symLink(s)}${techChips(s)}</span>`).join(" ") : '<span class="mut">–</span>'}</td>
     <td class="r">${m.val != null ? "₹" + m.val.toLocaleString("en-IN") + " Cr" : ""}</td>
     <td>${m.u ? `<a href="${esc(m.u)}" target="_blank" rel="noopener">${esc(m.t)}</a>` : esc(m.t)}</td></tr>`).join("")}</tbody></table></div>`
    : '<p class="empty">No moves match. The list fills up each evening from NSE deal files, filings and news, and keeps a year of history.</p>';
  $("mvmore").hidden = M.length <= MVF.n;
  const G = {}; (N.investors || []).forEach(([n, g]) => (G[g] = G[g] || []).push(n));
  $("mvwho").innerHTML = Object.entries(G).map(([g, ns]) => `<p><b>${esc(g)}:</b> ${esc(ns.join(", "))}</p>`).join("") + '<p class="fine">To add or remove names, just tell me.</p>';
}
$("mvg").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; MVF.g = b.dataset.g; MVF.n = 40; drawMoves(); });
$("mva").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; MVF.a = b.dataset.a; $("mva").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); MVF.n = 40; drawMoves(); });
$("mvq").addEventListener("input", () => { MVF.n = 40; drawMoves(); });
$("mvstrong").addEventListener("change", () => { MVF.n = 40; drawMoves(); });
$("mvmore").addEventListener("click", () => { MVF.n += 40; drawMoves(); });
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
  $("srcs").innerHTML = `<p class="fine">Last collected: ${esc(N.fetched || "–")} IST · ${N.routine || 0} routine filings hidden.</p><table class="mini"><tbody>${(N.report || []).map(r =>
    `<tr><td>${esc(r.src)}</td><td>${r.ok ? `<span class="up">✓ ${r.got} items, ${r.new} new</span>` : `<span class="dn">✗ could not read</span> <span class="mut sm">${esc(r.err || "")}</span>`}</td></tr>`).join("")}</tbody></table>`;
}

async function fBoot() {
  try {
    const [a, b] = await Promise.all([fetch("data/news.json", {cache: "no-cache"}), fetch("data/index.json", {cache: "no-cache"})]);
    N = await a.json(); I = await b.json();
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
