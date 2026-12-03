const TAGS = {
  tight: ["Base tightening", "Each pullback in the base is smaller than the last (for example 18% → 10% → 5%) and volume is getting quieter. A classic contraction before a breakout."],
  coc: ["Change of character", "After a fall, price is back above a rising 50-day EMA and is making higher lows. Often the start of a new uptrend (Stage 1 turning into Stage 2)."],
  rslead: ["RS line leading", "The stock is beating the market (its RS line is at a 3-month high) even though its price has not made a new high yet. Strength often shows here first."],
  ppv: ["Pocket pivots", "Several up-days with more volume than any down-day of the previous 10 days: quiet buying by big hands inside the base."],
  dry: ["Dry-up on support", "Resting on its 21 or 50-day EMA while volume has dried up to well under normal: sellers are tired."],
  nr7: ["Coiling", "Today was the narrowest day of the last 7 and stayed inside yesterday's range: price is winding up near its high."],
};
const CK = D.cooking || [];
let wl = []; try { wl = JSON.parse(store("msd-watch") || "[]"); } catch (e) {}
const F = {tag: "all", mine: false, top: false, q: ""};
const cnt = {all: CK.length}; CK.forEach(s => s.tags.forEach(t => cnt[t] = (cnt[t] || 0) + 1));
$("tags").innerHTML = [["all", "All"], ...Object.entries(TAGS).map(([k, v]) => [k, v[0]])].filter(([k]) => k === "all" || cnt[k])
  .map(([k, t]) => `<button class="pill sm" type="button" data-t="${k}" aria-pressed="${k === "all"}">${t} <small>${cnt[k] || 0}</small></button>`).join("");
$("taghelp").innerHTML = Object.values(TAGS).map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("");
$("tags").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; F.tag = b.dataset.t; $("tags").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(); });
const flip = (id, k) => $(id).addEventListener("click", e => { F[k] = !F[k]; e.currentTarget.setAttribute("aria-pressed", String(F[k])); draw(); });
flip("mine", "mine"); flip("toponly", "top");
$("q").addEventListener("input", e => { F.q = e.target.value.trim().toLowerCase(); draw(); });

function card(s) {
  const on = wl.includes(s.sym);
  return `<article class="card">
    <div class="ch"><div><h3><a href="${tvUrl(s.sym)}" target="_blank" rel="noopener">${esc(s.sym)}</a> ${rsb(s.rs)}</h3>
      <div class="sub">${esc(s.name || "")}${s.name ? " · " : ""}${esc(s.sector)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${s.tags.map(t => `<span class="tag">${TAGS[t] ? TAGS[t][0] : t}</span>`).join("")}${s.top ? '<span class="tag top">Top 7 sector</span>' : ""}${s.stage2 ? '<span class="tag st2">Stage 2</span>' : ""}</div></div>
      <div style="display:flex;flex-direction:column;align-items:center;gap:4px"><div class="score" title="Strength score out of 100">${s.score}<small>score</small></div>
      <button class="star" type="button" data-star="${esc(s.sym)}" aria-pressed="${on}" aria-label="${on ? "Remove from" : "Add to"} my watchlist">${on ? "★" : "☆"}</button></div></div>
    <ul class="notes">${s.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
    <div class="fig" data-sym="${esc(s.sym)}"></div>${chartLegend}
    <p class="watch">${esc(s.watch)}${s.below > 0 ? ` (${s.below.toFixed(1)}% away)` : ""}</p>
    ${facts(s)}
  </article>`;
}
let shown = [];
function draw() {
  shown = CK.filter(s => (F.tag === "all" || s.tags.includes(F.tag)) && (!F.mine || wl.includes(s.sym)) && (!F.top || s.top)
    && (!F.q || s.sym.toLowerCase().includes(F.q) || s.sector.toLowerCase().includes(F.q) || (s.name || "").toLowerCase().includes(F.q)));
  $("cnt").textContent = shown.length === CK.length ? CK.length : `${shown.length} of ${CK.length}`;
  $("cards").innerHTML = shown.length ? shown.map(card).join("") : `<p class="empty">${F.mine ? "Tap the ☆ on a card to add it to your watchlist." : "Nothing matches these filters today."}</p>`;
  watchCharts($("cards"));
}
$("cards").addEventListener("click", e => {
  const b = e.target.closest("[data-star]"); if (!b) return;
  const s = b.dataset.star, i = wl.indexOf(s);
  if (i >= 0) wl.splice(i, 1); else wl.push(s);
  store("msd-watch", JSON.stringify(wl));
  b.setAttribute("aria-pressed", String(i < 0)); b.textContent = i < 0 ? "★" : "☆";
  if (F.mine) draw();
});
$("copyall").addEventListener("click", () => copyText(shown.map(s => "NSE:" + s.sym).join(","), "Symbols copied. Paste into a TradingView watchlist."));
draw();

if (location.hash === "#signs") $("signs").open = true;
document.querySelector('a[href="#signs"]').addEventListener("click", () => { $("signs").open = true; });
