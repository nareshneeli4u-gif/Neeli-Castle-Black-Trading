const names = Object.fromEntries((D.reads || []).map(r => [r[0], r[1]]));
// the read
$("read").classList.add("r-" + D.read);
$("kick").textContent = names[D.read] || D.read;
$("lede").textContent = D.lede;
$("breadth").textContent = `Up ${D.adv} · Down ${D.dec}`;
const sw = D.swing_counts || {};
// "in a setup" = new high since listing, breakout try, tight near the listing high, or first base. Names only above their
// listing price are counted apart (the evening email used to add them in, which is why it showed a bigger number).
const ipoAbove = (D.ipos || []).filter(d => (d.tags || []).length && !(d.tags || []).some(t => ["ipo_break", "ipo_try", "ipo_base", "ipo_first"].includes(t))).length;
$("kpis").innerHTML = `
  <div class="kpi"><b>${D.today.p50 ?? "–"}%</b><span>stocks above their 50-day average</span></div>
  <div class="kpi"><b>${D.counts.stage2}</b><span>stocks in Stage 2 (rising)</span></div>
  <div class="kpi"><b>★ ${D.ntop}</b><span>best breakout setups, hand-picked by the checklist</span><br><a href="scans.html#most">Open →</a></div>
  <div class="kpi"><b>${D.nswing}</b><span>swing setups for next session</span><br><a href="scans.html">Open →</a></div>
  <div class="kpi"><b>${D.ncook}</b><span>early setups cooking</span><br><a href="scans.html#cook_coc">Open →</a></div>
  <div class="kpi"><b>${D.nipo}</b><span>recent IPOs, ${D.nipo_setups} in a setup${ipoAbove ? ` + ${ipoAbove} just above listing price` : ""}</span><br><a href="ipos.html">Open →</a></div>`;

// index strip
{ const sd = (D.strip || [])[0] && D.strip[0].d, stale = sd && D.asof && String(D.asof).slice(0, 10) !== sd;
$("ixs").innerHTML = ((D.strip || []).map(s => `<span class="ix"><span>${esc(s.name)}</span><b class="${cls(s.chg)}">${pct(s.chg)}</b></span>`).join("")
  || '<span class="empty">Index file not available today.</span>') +
  (stale ? `<p class="fine" style="flex-basis:100%;margin:6px 0 0">NSE's index file for the latest day is not out yet: these are the moves of ${esc(sd)}. They update on the next run.</p>` : ""); }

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
    ${(s.stocks || []).length ? `<details class="secld" open><summary>Strongest ${s.stocks.length} in ${esc(s.name)}</summary><div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th class="r">1D</th><th class="r">1W</th><th class="r">From high</th><th class="r">₹ Cr</th><th></th></tr></thead><tbody>${
      s.stocks.map(t => `<tr><td class="sym"><a href="${stockUrl(t.sym)}">${esc(t.sym)}</a> ${rsb(t.rs)}</td><td class="r ${cls(t.chg)}">${pct(t.chg)}</td><td class="r ${cls(t.r5)}">${pct(t.r5)}</td><td class="r">${pct(t.from_high)}</td><td class="r">${t.turn ?? "–"}</td><td><a class="mut sm" href="${tvUrl(t.sym)}" target="_blank" rel="noopener">chart</a></td></tr>`).join("")}</tbody></table></div></details>` : ""}</div>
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
$("alln").textContent = (D.sectors || []).length ? `rows 1–${(D.sectors || []).length}` : "";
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

// ---------- which size is leading: 3M index returns (slow) next to money flow (fast)
const SZ = D.size || [];
if (SZ.length) $("capret_t").innerHTML = `<div class="scroll"><table class="mini"><thead><tr><th>Index</th><th class="r">1 month</th><th class="r">3 months</th></tr></thead><tbody>${
  SZ.map((s, i) => `<tr><td>${i === 0 ? "★ " : ""}${esc(s.name)}${i === 0 ? ' <span class="ldb">3M leader</span>' : ""}</td><td class="r ${cls(s.r21)}">${pct(s.r21)}</td><td class="r ${cls(s.r63)}">${pct(s.r63)}</td></tr>`).join("")}</tbody></table></div>
  <p class="fine">NSE's own index levels, ranked by the 3-month return. Slow and steady: it shows which size has led the trend, not where money is moving this week.</p>`;
else $("capret").remove();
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
} else { const fl = $("flt").closest(".capgrid > div"); if (fl) fl.remove(); }

// ---------- copy the Top 7 leaders (they are shown inside each Top 7 card above)
const LD = D.lead || [];
$("copystrong").addEventListener("click", () => copyText(tvList(LD.flatMap(sx => sx.stocks.map(t => t.sym))), "Symbols copied. Paste into a TradingView watchlist."));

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

// ---------------- market exposure ladder (data/regime.json)
function rgDraw(R) {
  const L = R.levels, steps = [0, 25, 50, 100];
  const col = k => k === 100 ? "var(--cu)" : k === 50 ? "#3b82c4" : k === 25 ? "#e0912b" : "var(--cd)";
  const V = R.vital, q1 = R.q1, q2 = R.q2;
  const yes = b => b ? '<b class="up">✓</b>' : '<b class="dn">✕</b>';
  const ladder = `<div class="rgl">${steps.map(k => `<div class="rgs${k === (R.final ?? R.level) ? " on" : ""}" style="--c:${col(k)}"><b>${k}%</b><span>${esc(L[k][0])}</span></div>`).join("")}</div>`;
  const hist = `<div class="rgh" title="Last 60 sessions, oldest on the left">${R.hist.map(h => `<i style="background:${h.lv == null ? "var(--rule)" : col(h.lv)}" title="${esc(h.d)}: breakout odds ${h.lv == null ? "–" : L[h.lv][0]}"></i>`).join("")}</div>`;
  const mx = Math.max(...R.hist.slice(-20).map(h => Math.max(h.up, h.dn)), 1);
  const bars = `<div class="rgbars">${R.hist.slice(-20).map(h => `<div title="${esc(h.d)}: ${h.up} up 4%+, ${h.dn} down 4%+"><i class="u" style="height:${h.up / mx * 48}px"></i><i class="d" style="height:${h.dn / mx * 48}px"></i></div>`).join("")}</div>`;
  const ep = q1.names.filter(z => z.hold);
  $("rgasof").textContent = "for " + (R.asof ? "the next session after " + R.asof : "");
  const fin = R.final ?? R.level, finLab = R.final_label || R.label;
  $("rgout").innerHTML = `<div class="rgtop"><div><p class="rglab" style="color:${col(fin)}">${esc(finLab)} <small>· ${fin}% of your normal size</small></p>
      <p class="desc" style="margin:4px 0">${esc(R.final_why || R.why)}</p>
      <div class="rg2"><div><span class="mut">Market condition</span> <small>(classic breadth, as the books read it)</small><b>${esc(R.classic_label || "–")}</b></div>
        <div><span class="mut">Breakout odds</span> <small>(our 2-year test)</small><b style="color:${col(R.level)}">${R.level === 100 ? "Better than usual" : R.level === 50 ? "About average" : "Worse than usual"}</b></div></div>
      <p class="rgp"><b>Exits are not set here.</b> Each system states its own: A+ in <a href="index.html#rules">My rules</a> (⅓ at +2R, rest on the 21 EMA); Frozen on the <a href="forward.html">Frozen page</a> (hold until a close under the 50 DMA).</p>
      <p class="rgp mut">Breakout odds "${esc(R.label)}" for ${R.run} session${R.run === 1 ? "" : "s"} in a row · if the market stays flat tomorrow: <b>${esc(R.flat_label)}</b></p></div>${ladder}</div>
    ${hist}<p class="fine" style="margin:2px 0 12px">Breakout odds, last 60 sessions, oldest on the left. "Full size" means your normal size under your own rules, never more.</p>
    <div class="rgq"><div class="rgqc"><h3>${yes(q1.ep > q1.mid)} 1. Are fresh catalyst stocks holding?</h3>
        <p class="rgp">Gap-ups of the last 10 sessions (gap 4%+, close up 6%+, 3× volume) still above their gap-day low: <b>${q1.hold} of ${q1.n10}</b>, ${q1.ep}% of liquid stocks (3-day average). Strong above ${q1.mid}%.</p>
        ${ep.length ? `<p class="rgp">Holding: ${ep.slice(0, 18).map(z => `<a href="${stockUrl(z.s)}"><b>${esc(z.s)}</b></a> <span class="${cls(z.now)}">${pct(z.now)}</span>`).join(" · ")}</p>` : ""}</div>
      <div class="rgqc"><h3>${yes(q2.ec != null && q2.ec <= 0)} 2. Have recent breakouts been shaken out?</h3>
        <p class="rgp">Breakouts that closed in the last 20 sessions: <b>${q2.n}</b>, average <b class="${cls(q2.avg)}">${q2.avg ?? "–"}R</b>, ${q2.win ?? "–"}% winners. In our history, a <b>losing</b> stretch came before <b>better</b> breakouts (the weak hands are out); a winning stretch came before worse ones.</p></div></div>
    <details class="stre"><summary><b>Market vital signs</b> (for reading the market, not part of the decision)</summary>
      <div class="kpis rgk">
        <div class="kpi"><b>${V.bo_work}% / ${V.bo_fail}%</b><span>breakouts worked / failed (2-3 weeks ago, +5% before closing under the breakout-day low)</span></div>
        <div class="kpi"><b>${V.follow}%</b><span>big up days still higher 3 sessions later</span></div>
        <div class="kpi"><b>${V.up10} vs ${V.dn10}</b><span>stocks up 4%+ vs down 4%+ on rising volume, 10 days</span></div>
        <div class="kpi"><b>${V.p20}%</b><span>in a short-term uptrend (above a rising 20-day line)</span></div>
        <div class="kpi"><b>${V.a50}%</b><span>above the 50-day average</span></div>
        <div class="kpi"><b>${V.lead}%</b><span>of the strongest 10% still above their 21-day line</span></div>
        <div class="kpi"><b>${V.bo_week}</b><span>new breakouts this week</span></div>
        <div class="kpi"><b>${V.dist}</b><span>selling days in 25 (market down on higher turnover)</span></div>
        <div class="kpi"><b>${V.nh}% / ${V.nl}%</b><span>at a new 52-week high / low today</span></div>
      </div>
      <p class="rgp" style="margin:10px 0 4px"><b>Big movers each day</b> (green up 4%+, red down 4%+, last 20 sessions)</p>${bars}
      <p class="fine">Honest note: in our 2-year test none of these, on its own, told reliably whether the next breakouts would work. They flipped between 2024-25 and 2025-26. That is why the decision above uses only the two questions that held up in both periods.</p></details>
    <details class="stre"><summary><b>How we know</b>: tested on ${esc(R.tested.period)}, ${R.tested.trades.toLocaleString("en-IN")} breakouts</summary>
      <div class="scroll"><table class="mini"><thead><tr><th>Level</th><th class="r">Avg R per breakout (with its rule)</th><th class="r">Older half</th><th class="r">Newer half</th><th class="r">Winners</th><th class="r">Days at level</th></tr></thead><tbody>
      ${R.tested.rows.map(r => `<tr><td><b style="color:${col(r[0])}">${esc(r[1])}</b></td><td class="r ${cls(r[2])}">${r[2] > 0 ? "+" : ""}${r[2]}R</td><td class="r ${cls(r[3])}">${r[3] > 0 ? "+" : ""}${r[3]}R</td><td class="r ${cls(r[4])}">${r[4] > 0 ? "+" : ""}${r[4]}R</td><td class="r">${r[5]}%</td><td class="r">${r[6]}</td></tr>`).join("")}</tbody></table></div>
      <p class="fine">Breakout = close above the 20-day high on 1.5× volume, above the 50-day line, RS 70+, stop at the breakout-day low (2-10% away). The level used each day was known the evening before. A plain breakout system only has a small edge even at Full size: your A+ rules, groups and stops are what add the rest.</p></details>`;
}
fetch("data/regime.json", {cache: "no-cache"}).then(r => r.json()).then(R => isFail(R) ? ($("rgout").innerHTML = failNote(R)) : rgDraw(R)).catch(() => {});

// stocks locked at their price band today (data/bands.json)
fetch("data/bands.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).then(B => {
  if (!B) return;
  const L = Object.entries(B.lock || {}).sort((a, b) => Math.abs(b[1][2]) - Math.abs(a[1][2]));
  $("circn").textContent = L.length ? L.length + " stocks" : "";
  $("circout").innerHTML = "";
  if (!B.ok) { $("circout").innerHTML = '<p class="warn">NSE\'s price band list could not be downloaded this time, so bands are guessed from the move (2/5/10/20%).</p>'; }
  const up = L.filter(x => x[1][0] === "up"), dn = L.filter(x => x[1][0] === "down");
  const row = ([s, v]) => `<tr><td><a href="stock.html#${encodeURIComponent(s)}">${esc(s)}</a></td><td class="r ${cls(v[2])}">${v[2] > 0 ? "+" : ""}${v[2]}%</td><td class="r">${v[1]}%</td></tr>`;
  const tb = (xs, t) => xs.length ? `<h3 style="margin:10px 0 4px;font-size:15px">${t} (${xs.length})</h3><div class="scroll"><table class="mini"><thead><tr><th>Stock</th><th class="r">Today</th><th class="r">Band</th></tr></thead><tbody>${xs.slice(0, 60).map(row).join("")}</tbody></table></div>` : "";
  $("circout").innerHTML += L.length ? tb(up, "Upper circuit (cannot be bought normally)") + tb(dn, "Lower circuit (cannot be sold normally)") + '<p class="fine">Only stocks with real trades in our list are shown. A locked stock can trade again once sellers (or buyers) appear.</p>'
    : '<p class="fine">No stock in our list closed locked at its band today.</p>';
}).catch(() => {});
