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
  <div class="kpi"><b>★ ${D.ntop}</b><span>best breakout setups, hand-picked by the checklist</span><br><a href="top10.html">Open →</a></div>
  <div class="kpi"><b>${D.nswing}</b><span>swing setups for next session</span><br><a href="swing.html">Open →</a></div>
  <div class="kpi"><b>${D.ncook}</b><span>early setups cooking</span><br><a href="cooking.html">Open →</a></div>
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
$("leadn").textContent = (D.lead || []).length;
$("secs").innerHTML = (D.lead || []).map(s => `<li>
  <span class="rk">${s.rank}</span>
  <div><div class="sn"><a class="secl" href="swing.html" data-sector="${esc(s.name)}" title="See setups in this sector">${esc(s.name)}</a> ${mv(s.rank, s.was)}</div>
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
  {k: "rank", t: "#", f: r => r.rank}, {k: "name", t: "Sector", f: r => `<a class="secl" href="swing.html" data-sector="${esc(r.name)}"><b>${esc(r.name)}</b></a>${mv(r.rank, r.was)}`},
  {k: "score", t: "Score", f: r => `<span class="mb"><i style="width:${r.score}%"></i></span><b>${r.score}</b>`},
  {k: "st2", t: "Stage 2", r: 1, f: r => r.st2 + "%"}, {k: "nh", t: "Near high", r: 1, f: r => r.nh + "%"}, {k: "rs", t: "Avg RS", r: 1, f: r => r.rs},
  Object.assign(pc("r1"), {t: "1D"}), Object.assign(pc("r5"), {t: "1W"}), Object.assign(pc("r21"), {t: "1M"}), Object.assign(pc("r63"), {t: "3M"}), {k: "n", t: "Stocks", r: 1}
], D.sectors || [], "score");
if ((D.indices || []).length) table($("idxtab"), [
  {k: "name", t: "Index", f: r => `<b>${esc(r.name)}</b>`}, {k: "score", t: "Score", f: r => `<span class="mb"><i style="width:${r.score}%"></i></span><b>${r.score}</b>`},
  Object.assign(pc("r1"), {t: "1D"}), Object.assign(pc("r5"), {t: "1W"}), Object.assign(pc("r21"), {t: "1M"}), Object.assign(pc("r63"), {t: "3M"}), Object.assign(pc("r250"), {t: "1Y"}),
  {k: "off", t: "From 1Y high", r: 1, f: r => pct(r.off)}
], D.indices, "score"); else $("idx").remove();
