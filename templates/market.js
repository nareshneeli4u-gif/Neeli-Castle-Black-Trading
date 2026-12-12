const names = Object.fromEntries((D.reads || []).map(r => [r[0], r[1]]));
// the read
$("read").classList.add("r-" + D.read);
$("kick").textContent = names[D.read] || D.read;
$("lede").textContent = D.lede;
$("breadth").textContent = `Up ${D.adv} · Down ${D.dec}`;
const sw = D.swing_counts || {};
$("kpis").innerHTML = `
  <div class="kpi"><b>${D.today.p50 ?? "–"}%</b><span>stocks above their 50-day average</span></div>
  <div class="kpi"><b>${D.counts.stage2}</b><span>stocks in Stage 2 (rising)</span></div>
  <div class="kpi"><b>★ ${D.ntop}</b><span>best breakout setups, hand-picked by the checklist</span><br><a href="scans.html#most">Open →</a></div>
  <div class="kpi"><b>${D.nswing}</b><span>swing setups for next session</span><br><a href="scans.html">Open →</a></div>
  <div class="kpi"><b>${D.ncook}</b><span>early setups cooking</span><br><a href="scans.html#cook_coc">Open →</a></div>
  <div class="kpi"><b>${D.nipo}</b><span>recent IPOs, ${D.nipo_setups} in a setup</span><br><a href="ipos.html">Open →</a></div>`;

$("verdict").innerHTML = verdictHTML(D.verdict);
// index strip
$("ixs").innerHTML = (D.strip || []).map(s => `<span class="ix"><span>${esc(s.name)}</span><b class="${cls(s.chg)}">${pct(s.chg)}</b></span>`).join("")
  || '<span class="empty">Index file not available today.</span>';

// history bar
const H = D.hist;
function drawHist(n) {
  const k = H.read.length, a = Math.max(0, k - n), cnt = {};
  let html = "";
  for (let i = a; i < k; i++) { const r = H.read[i] || "none"; cnt[r] = (cnt[r] || 0) + 1; html += `<i class="c-${r}" data-i="${i}"></i>`; }
  $("hbar").innerHTML = html;
  $("h0").textContent = H.dates[a];
  $("h1").textContent = H.dates[k - 1] + " (latest)";
  $("hleg").innerHTML = (D.reads || []).map(r => `<span><i class="c-${r[0]}"></i>${r[1]} <b>${cnt[r[0]] || 0}</b></span>`).join("");
}
function showDay(i) {
  const p = H.p50[i], n = H.n1[i];
  $("hday").textContent = H.dates[i] + ": " + (names[H.read[i]] || "not enough data") + (p == null ? "" : ` · ${Math.round(p)}% above 50-day avg`) + (n == null ? "" : ` · net 1M highs ${n > 0 ? "+" : ""}${n}`);
}
$("hbar").addEventListener("mouseover", ev => { const i = ev.target.dataset.i; if (i) showDay(+i); });
$("hbar").addEventListener("click", ev => { const i = ev.target.dataset.i; if (!i) return; $("hbar").querySelectorAll(".sel").forEach(x => x.classList.remove("sel")); ev.target.classList.add("sel"); showDay(+i); });
$("hrng").addEventListener("click", ev => { const b = ev.target.closest("button"); if (!b) return; $("hrng").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); drawHist(+b.dataset.n); });
drawHist(126);

// leading sectors
const mv = (rank, was) => was == null ? '<span class="mv new">New</span>' : was === rank ? "" : was > rank ? `<span class="mv up">▲${was - rank}</span>` : `<span class="mv dn">▼${rank - was}</span>`;
$("secs").innerHTML = (D.lead || []).map(s => `<li>
  <span class="rk">${s.rank}</span>
  <div><div class="sn"><a class="secl" href="scans.html#sec=${encodeURIComponent(s.name)}" title="See setups in this sector">${esc(s.name)}</a> ${mv(s.rank, s.was)}</div>
    <div class="sm"><span><b>${s.st2}%</b> in Stage 2</span><span><b>${s.nh}%</b> near 52W high</span><span>1D <b class="${cls(s.r1)}">${pct(s.r1)}</b></span><span>1W <b class="${cls(s.r5)}">${pct(s.r5)}</b></span><span>1M <b class="${cls(s.r21)}">${pct(s.r21)}</b></span><span>3M <b class="${cls(s.r63)}">${pct(s.r63)}</b></span><span><b>${s.setups}</b> swing setup${s.setups === 1 ? "" : "s"}</span><span>${s.n} stocks</span></div>
    <div class="ss">${s.stocks.map(t => `<a href="${tvUrl(t.sym)}" target="_blank" rel="noopener">${esc(t.sym)} ${rsb(t.rs)}</a>`).join("")}</div></div>
  <div class="ts"><span class="bar"><i style="width:${s.score}%"></i></span><b>${s.score}</b></div></li>`).join("");

// highs vs lows
const T = D.today, Y = D.yday;
const rows = [["1M", T.h1, T.l1, Y.n1], ["6M", T.h6, T.l6, Y.n6], ["52W", T.h52, T.l52, Y.n52]].filter(r => r[1] != null);
const mx = Math.max(1, ...rows.map(r => Math.max(r[1], r[2])));
$("hl").innerHTML = `<div class="hlr hlh"><span></span><span style="text-align:right">New lows</span><span class="c">Net</span><span>New highs</span><span style="text-align:right">Yesterday's net</span></div>` +
  rows.map(([k, hh, ll, yn]) => `<div class="hlr"><span class="hll">${k}</span><span class="hlo"><small>${ll}</small><i style="width:${ll / mx * 100}%"></i></span>
  <span class="hln ${cls(hh - ll)}">${hh - ll > 0 ? "+" : ""}${hh - ll}</span><span class="hhi"><i style="width:${hh / mx * 100}%"></i><small>${hh}</small></span><span class="hly">${yn == null ? "–" : (yn > 0 ? "+" : "") + yn}</span></div>`).join("")
  || '<p class="empty">Needs more history.</p>';

const pc = k => ({k, r: 1, f: r => pct(r[k]), cl: r => cls(r[k])});
table($("sectab"), [
  {k: "rank", t: "#", f: r => r.rank}, {k: "name", t: "Sector", f: r => `<a class="secl" href="scans.html#sec=${encodeURIComponent(r.name)}"><b>${esc(r.name)}</b></a>${mv(r.rank, r.was)}`},
  {k: "score", t: "Score", f: r => `<span class="mb"><i style="width:${r.score}%"></i></span><b>${r.score}</b>`},
  {k: "st2", t: "Stage 2", r: 1, f: r => r.st2 + "%"}, {k: "nh", t: "Near high", r: 1, f: r => r.nh + "%"}, {k: "rs", t: "Avg RS", r: 1, f: r => r.rs},
  Object.assign(pc("r1"), {t: "1D"}), Object.assign(pc("r5"), {t: "1W"}), Object.assign(pc("r21"), {t: "1M"}), Object.assign(pc("r63"), {t: "3M"}), {k: "n", t: "Stocks", r: 1}
], D.sectors || [], "score");
const IX = D.indices || [];
if (IX.length) {
  $("idxn").textContent = IX.length;
  $("ixr").innerHTML = IX.map((r, i) => `<li><span class="rk"${i === 0 ? ' style="background:var(--y);color:#18181b"' : ""}>${i + 1}</span>
    <div><b>${esc(r.name)}</b><small>1W <span class="${cls(r.r5)}">${pct(r.r5)}</span> · 1M <span class="${cls(r.r21)}">${pct(r.r21)}</span> · 3M <span class="${cls(r.r63)}">${pct(r.r63)}</span> · ${pct(r.off)} from 1Y high</small></div>
    <div class="ts"><span class="bar"><i style="width:${r.score}%"></i></span><b>${r.score}</b></div></li>`).join("");
  table($("idxtab"), [
    {k: "name", t: "Index", f: r => `<b>${esc(r.name)}</b>`}, {k: "score", t: "Score", f: r => `<span class="mb"><i style="width:${r.score}%"></i></span><b>${r.score}</b>`},
    Object.assign(pc("r1"), {t: "1D"}), Object.assign(pc("r5"), {t: "1W"}), Object.assign(pc("r21"), {t: "1M"}), Object.assign(pc("r63"), {t: "3M"}), Object.assign(pc("r250"), {t: "1Y"}),
    {k: "off", t: "From 1Y high", r: 1, f: r => pct(r.off)}
  ], IX, "score");
  $("idxv").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return;
    $("idxv").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
    const t = b.dataset.v === "table"; $("idxwrap").hidden = !t; $("ixr").hidden = t; });
} else $("idx").remove();

// ---------- where the money is flowing (by company size)
const F = D.flows;
if (F && F.rows && F.rows.length) {
  $("flsay").textContent = F.say;
  $("flearly").textContent = F.early || "";
  const R = F.rows, win = F.lead, best = F.best || {};
  const sg = x => x == null ? "–" : (x > 0 ? "+" : "") + x.toFixed(Math.abs(x) < 10 ? 1 : 0) + "%";
  const row = (lab, k, f) => `<tr><th scope="row">${lab}</th>${R.map(r => `<td class="${r.key === win ? "win " : ""}${best[k] === r.key ? "best " : ""}${f ? "" : cls(r[k])}">${f ? f(r) : sg(r[k])}</td>`).join("")}</tr>`;
  const spk = h => { const v = (h || []).filter(x => x != null); if (v.length < 3) return ""; const mx = Math.max(...v.map(Math.abs), 1), w = 90, ht = 24;
    return `<svg class="fspark" width="${w}" height="${ht}" viewBox="0 0 ${w} ${ht}" aria-hidden="true"><line x1="0" x2="${w}" y1="${ht / 2}" y2="${ht / 2}" stroke="${css("--rule")}"/>${v.map((x, i) => { const bh = Math.abs(x) / mx * (ht / 2 - 1); return `<rect x="${i * w / v.length + 1}" width="${w / v.length - 2}" y="${x >= 0 ? ht / 2 - bh : ht / 2}" height="${Math.max(bh, .5)}" fill="${x >= 0 ? css("--teal") : css("--clay")}"/>`; }).join("")}</svg>`; };
  $("flt").innerHTML = `<thead><tr><th></th>${R.map(r => `<th class="${r.key === win ? "win" : ""}">${esc(r.name)}${r.key === win ? '<span class="ldb">Leading</span>' : ""}</th>`).join("")}</tr></thead><tbody>
    <tr class="pts"><th scope="row">Points</th>${R.map(r => `<td class="${r.key === win ? "win" : ""}">${r.pts}<small> / ${F.mx}</small></td>`).join("")}</tr>
    ${row("Net money, 20 days", "net20")}${row("Net money, 5 days", "net5")}
    ${row("Net money, week by week", "hist", r => spk(r.hist))}
    ${row("1-month return", "r21")}${row("1-week return", "r5")}
    ${row("Above 20-day average", "a20", r => (r.a20 ?? "–") + "%")}
    ${row("Share of money, 5 days", "share5", r => (r.share5 ?? "–") + "%")}
    ${row("Change in share", "dshare", r => `<span class="${cls(r.dshare)}">${r.dshare == null ? "–" : (r.dshare > 0 ? "+" : "") + r.dshare + " pts"}</span>`)}
    ${row("Trend, 10 & 20 days", "tval", r => `<span class="${r.trend.startsWith("Up · Up") ? "up" : r.trend.startsWith("Down · Down") ? "dn" : ""}">${esc(r.trend)}</span>`)}
    ${row("Liquid stocks", "n", r => r.n)}</tbody>`;
  $("flfine").innerHTML = `Net money = rupees traded on up days minus rupees traded on down days, as a share of all rupees traded. Each size gets 3 points for the best figure in a row, down to 0, so 24 is the most. <u style="text-decoration-color:var(--ochre)">Underlined</u> = best in that row.
    Buckets: ${F.src === "NSE lists" ? "Large = Nifty 100, Mid = Midcap 150, Small = Smallcap 250, Micro = Microcap 250 (NSE's lists)" : "NSE's size lists were not available, so stocks are grouped by how much they trade: top 100, next 150, next 250, next 250"}. Only stocks trading ₹5 Cr+ a day are counted.`;
} else $("flows").remove();

// ---------- strongest stocks in the Top 7
const LD = D.lead || [];
$("sbs").innerHTML = LD.map(sx => `<div class="sb"><h3><span class="rk">${sx.rank}</span>${esc(sx.name)}</h3>
  <table class="mini"><thead><tr><th>Stock</th><th class="r">1D</th><th class="r">1W</th><th class="r">From high</th><th class="r">₹ Cr</th></tr></thead><tbody>${
  sx.stocks.map(t => `<tr><td class="sym"><a href="${stockUrl(t.sym)}">${esc(t.sym)}</a> ${rsb(t.rs)}</td><td class="r ${cls(t.chg)}">${pct(t.chg)}</td><td class="r ${cls(t.r5)}">${pct(t.r5)}</td><td class="r">${pct(t.from_high)}</td><td class="r">${t.turn ?? "–"}</td></tr>`).join("")}</tbody></table></div>`).join("");
$("copystrong").addEventListener("click", () => copyText(LD.flatMap(sx => sx.stocks.map(t => "NSE:" + t.sym)).join(","), "Symbols copied. Paste into a TradingView watchlist."));

// ---------- recent IPOs acting strong
const IPT = {ipo_break: "New high since listing", ipo_try: "Breakout attempt (closed below)", ipo_base: "Tight near listing high", ipo_first: "Building first base", ipo_above: "Above listing price"};
const IPS = (D.ipos || []).filter(d => d.since > 0).slice(0, 15);
$("ipon").textContent = IPS.length;
if (IPS.length) table($("ipot"), [
  {k: "sym", t: "Stock", f: r => `<a href="${stockUrl(r.sym)}"><b>${esc(r.sym)}</b></a> ${rsb(r.rs)}<div class="fine" style="margin:0">${esc(r.sector)}</div>`},
  {k: "days", t: "Listed", r: 1, f: r => `${esc(r.listed)}<div class="fine" style="margin:0">${r.days} days ago</div>`},
  {k: "since", t: "Since listing", r: 1, f: r => pct(r.since), cl: r => cls(r.since)},
  {k: "below_hi", t: "From listing high", r: 1, f: r => r.below_hi > 0 ? "−" + r.below_hi.toFixed(1) + "%" : "<b class='up'>at high</b>"},
  {k: "chg", t: "1D", r: 1, f: r => pct(r.chg), cl: r => cls(r.chg)},
  {k: "score", t: "Strength", r: 1, f: r => `<span class="mb"><i style="width:${r.score}%"></i></span><b>${r.score}</b>`},
  {k: "tags", t: "What it is doing", f: r => r.tags.length ? r.tags.map(t => `<span class="tag ${t === "ipo_break" ? "k-breakout" : t === "ipo_base" ? "k-ready" : ""}">${IPT[t] || t}</span>`).join(" ") : "–"},
], IPS, "score");
else $("iponow").remove();

// ---------- find a stock (inline)
const fq = $("fq");
fq.addEventListener("focus", () => loadIndex(), {once: true});
fq.addEventListener("input", async () => {
  const q = fq.value.trim().toLowerCase(), I = await loadIndex();
  if (!q) { $("fres").innerHTML = ""; return; }
  const st = I.stocks.filter(r => r[0].toLowerCase().startsWith(q)).concat(I.stocks.filter(r => !r[0].toLowerCase().startsWith(q) && (r[0].toLowerCase().includes(q) || (r[1] || "").toLowerCase().includes(q)))).slice(0, 6);
  const ex = st.find(r => r[0].toLowerCase() === q) || st[0];
  $("fres").innerHTML = (ex ? scanBox(ex, I) : "") + (st.length ? st.map(r => `<div class="fr"><div><a class="fs" href="${stockUrl(r[0])}">${esc(r[0])}</a> ${rsb(r[4])} ${r[3] ? '<span class="tag st2">Stage 2</span>' : ""}<small>${esc(r[1])} · ${esc(r[2])}</small></div>
    <div class="fp"><b>${r[5] != null ? "₹" + n2(r[5]) : "–"}</b><span class="${cls(r[6])}">${pct(r[6])} today</span><span class="${cls(r[7])}">${pct(r[7])} 1W</span></div>
    <div class="acts" style="margin:0;grid-column:1/-1"><a class="pill sm" href="${stockUrl(r[0])}">Full info</a>${watchBtn(r[0])}${chartLinks(r[0])}</div></div>`).join("")
    : `<p class="empty">No stock matches “${esc(fq.value)}”. Only stocks trading ₹5 Cr+ a day are listed.</p>`);
});

// ---------- industries making fresh highs and lows
const GH = D.ghl;
if (GH && GH.industry) {
  const grpUrl = (k, g) => k === "industry" ? `scans.html#grp=${encodeURIComponent(g)}` : null;
  const names = (arr, star) => arr.map(s => `<a href="${stockUrl(s)}">${esc(s)}</a>${star ? '<i class="s52">★</i>' : ""}`).join(" ");
  const ghRow = (k, r, i, up) => {
    const u = grpUrl(k, r.g), sh = up ? r.sh : r.sl;
    const badge = up && r.cl ? '<span class="tag gok">Breaking out together</span>' : !up && r.bd ? '<span class="tag gbd">Breaking down together</span>' : "";
    const mv = r.dnet > 0 ? `<span class="up">▲ ${r.dnet}</span>` : r.dnet < 0 ? `<span class="dn">▼ ${-r.dnet}</span>` : "";
    return `<li class="${up ? "u" : "d"}"><span class="rk">${i + 1}</span><div class="gm">
      <div class="gt">${u ? `<a href="${u}"><b>${esc(r.g)}</b></a>` : `<b>${esc(r.g)}</b>`} ${badge}</div>
      <div class="gbar" title="${r.sh}% made new highs, ${r.sl}% made new lows"><i class="gh" style="width:${r.sh}%"></i><i class="gl" style="width:${r.sl}%"></i></div>
      <small>${up ? `<b class="up">${r.wh}</b> of ${r.n} made new highs` : `<b class="dn">${r.wl}</b> of ${r.n} made new lows`}, ${up ? r.wl : r.wh} ${up ? "lows" : "highs"} · today ${r.h1}↑ ${r.l1}↓${r.h52 ? ` · ${r.h52} at 52W high` : ""}${r.l52 ? ` · ${r.l52} at 52W low` : ""} · ${r.near}% near 52W high · 1W ${pct(r.r5)} ${mv}</small>
      <div class="gn">${up ? names(r.hi, true) + " " + names(r.hi1) : names(r.lo)}</div></div>
      <div class="gp ${up ? "up" : "dn"}"><b>${sh}%</b><small>of group</small></div></li>`;
  };
  function drawGH(k) {
    const X = GH[k]; if (!X) return;
    $("ghk").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.k === k));
    const lab = {industry: "industries", theme: "themes", sector: "sectors"}[k];
    $("ghsay").innerHTML = `${X.nup} of ${X.ng} ${lab} have more stocks making new highs than new lows; ${X.ndn} the other way.` +
      (X.clusters ? ` <b>${X.clusters}</b> ${X.clusters === 1 ? "is" : "are"} breaking out together.` : "") + (X.breaks ? ` ${X.breaks} ${X.breaks === 1 ? "is" : "are"} breaking down together: avoid buying there.` : "");
    $("ghnu").textContent = X.nup; $("ghnd").textContent = X.ndn;
    $("ghup").innerHTML = X.up.length ? X.up.map((r, i) => ghRow(k, r, i, true)).join("") : '<p class="empty">No group has more new highs than lows.</p>';
    $("ghdn").innerHTML = X.dn.length ? X.dn.map((r, i) => ghRow(k, r, i, false)).join("") : '<p class="empty">No group is making more new lows than highs.</p>';
    $("ghl").classList.remove("ghall");
    $("ghmore").hidden = X.up.length <= 8 && X.dn.length <= 6;
  }
  $("ghmore").addEventListener("click", () => { const all = $("ghl").classList.toggle("ghall"); $("ghmore").textContent = all ? "Show fewer" : "Show all"; });
  let ghk = store("msd-ghk") || "industry"; if (!GH[ghk]) ghk = "industry";
  $("ghk").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; ghk = b.dataset.k; store("msd-ghk", ghk); drawGH(ghk); });
  drawGH(ghk);
} else $("ghl").remove();
