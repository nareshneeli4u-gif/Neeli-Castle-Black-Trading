// Confluence map: sectors -> signal lists -> result, drawn as flowing lines (data/confluence.json)
let C = null, HL = null, NW = null;
// the latest negative headline for a stock, from the Fundamentals feed (null = feed not loaded, false = none found)
const badNews = s => !NW ? null : (NW.items || []).filter(x => x.l === "neg" && (x.y || []).includes(s)).sort((a, b) => b.w.localeCompare(a.w))[0] || false;
const NS = "http://www.w3.org/2000/svg";
const OUT = [["conf", "Confirmed", "3+ lists"], ["near", "One list away", "2 lists"], ["one", "Not ready yet", "1 list, or no chart setup"]];
const outOf = s => (C.stocks[s] || {}).o || null;
const el = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
const curve = (x1, y1, x2, y2) => { const m = (x1 + x2) / 2; return `M${x1},${y1} C${m},${y1} ${m},${y2} ${x2},${y2}`; };
let POS = null;

function drawMap() {
  const box = $("cmap"); box.innerHTML = "";
  const secs = C.sectors.slice(0, 22), lists = C.lists, W = 1000, rowS = 26, top = 26;
  const H = Math.max(secs.length * rowS, lists.length * 54, 3 * 110) + top + 20;
  const svg = el("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", class: "cfsvg"});
  const xs = 236, xl1 = 450, xl2 = 630, xo = 830;
  const ys = {}, yl = {}, yo = {};
  secs.forEach((d, i) => ys[d.name] = top + i * rowS + 10);
  const lgap = (H - top - 20) / lists.length; lists.forEach((d, i) => yl[d.id] = top + i * lgap + lgap / 2 - 6);
  const ogap = (H - top - 20) / 3; OUT.forEach(([k], i) => yo[k] = top + i * ogap + ogap / 2 - 6);
  POS = {ys, yl, yo, xs, xl1, xl2, xo};
  const gL = el("g", {class: "cflinks"}); svg.appendChild(gL);
  // sector -> list bundles
  const SL = {}, LO = {};
  Object.entries(C.stocks).forEach(([s, x]) => { const o = outOf(s); if (!o) return;
    x.L.forEach(l => { if (ys[x.sec] != null) { const k = x.sec + "|" + l; (SL[k] = SL[k] || {n: 0, c: 0}).n++; if (o === "conf") SL[k].c++; }
      const k2 = l + "|" + o; LO[k2] = (LO[k2] || 0) + 1; }); });
  const w = n => Math.min(14, 0.8 + Math.sqrt(n) * 1.5);
  Object.entries(SL).forEach(([k, v]) => { const [sec, l] = k.split("|");
    gL.appendChild(el("path", {d: curve(xs + 6, ys[sec], xl1 - 6, yl[l]), "stroke-width": w(v.n), class: "cfl " + (v.c ? "g" : "n"), "data-sec": sec, "data-l": l})); });
  Object.entries(LO).forEach(([k, n]) => { const [l, o] = k.split("|");
    gL.appendChild(el("path", {d: curve(xl2 + 6, yl[l], xo - 6, yo[o]), "stroke-width": w(n), class: "cfl " + (o === "conf" ? "g" : "n"), "data-l": l, "data-o": o})); });
  svg.appendChild(el("g", {class: "cfhl", id: "cfhl"}));
  // nodes
  secs.forEach(d => { const g = el("g", {class: "cfn sec", "data-sec": d.name, tabindex: "0"}); const y = ys[d.name];
    const t = el("text", {x: xs - 4, y: y + 4, "text-anchor": "end"}); const nm = d.name.length > 26 ? d.name.slice(0, 25) + "…" : d.name; t.textContent = (d.rank ? "#" + d.rank + " " : "") + nm; g.appendChild(t);
    g.appendChild(el("rect", {x: xs + 2, y: y - 4, width: 4, height: 8, rx: 2, class: d.conf ? "g" : "n"}));
    const ti = el("title", {}); ti.textContent = `${d.name}: ${d.n} names in the lists, ${d.conf} confirmed`; g.appendChild(ti); svg.appendChild(g); });
  lists.forEach(d => { const g = el("g", {class: "cfn lst", "data-l": d.id, tabindex: "0"}); const y = yl[d.id];
    g.appendChild(el("rect", {x: xl1, y: y - 17, width: xl2 - xl1, height: 34, rx: 10}));
    const t = el("text", {x: xl1 + 12, y: y - 1}); t.textContent = d.name; g.appendChild(t);
    const t2 = el("text", {x: xl1 + 12, y: y + 12, class: "cfsub"}); t2.textContent = d.n + " names"; g.appendChild(t2);
    const ti = el("title", {}); ti.textContent = d.desc; g.appendChild(ti); svg.appendChild(g); });
  OUT.forEach(([k, n, sub]) => { const g = el("g", {class: "cfn out " + k, "data-o": k, tabindex: "0"}); const y = yo[k];
    const cnt = k === "conf" ? C.conf.length : k === "near" ? C.near.length : Object.keys(C.stocks).filter(s => outOf(s) === "one").length;
    g.appendChild(el("rect", {x: xo, y: y - 24, width: W - xo - 4, height: 48, rx: 12}));
    const t = el("text", {x: xo + 14, y: y - 3}); t.textContent = n; g.appendChild(t);
    const t2 = el("text", {x: xo + 14, y: y + 14, class: "cfsub"}); t2.textContent = `${cnt} names · ${sub}`; g.appendChild(t2);
    const big = el("text", {x: W - 18, y: y + 8, "text-anchor": "end", class: "cfbig"}); big.textContent = cnt; g.appendChild(big);
    svg.appendChild(g); });
  box.appendChild(svg);
  svg.addEventListener("mouseover", e => { const g = e.target.closest(".cfn"); if (g) focusNode(g); });
  svg.addEventListener("mouseleave", () => clearHL());
  svg.addEventListener("click", e => { const g = e.target.closest(".cfn.out"); if (g) document.getElementById(g.dataset.o === "conf" ? "cconf" : g.dataset.o === "near" ? "cnear" : "cmapsec").scrollIntoView({behavior: "smooth"}); });
}

function focusNode(g) {
  const L = $("cmap").querySelectorAll(".cfl");
  L.forEach(p => p.classList.toggle("dim", !((g.dataset.sec && p.dataset.sec === g.dataset.sec) || (g.dataset.l && p.dataset.l === g.dataset.l) || (g.dataset.o && p.dataset.o === g.dataset.o))));
}
function clearHL() { if (!$("cmap")) return; $("cmap").querySelectorAll(".cfl").forEach(p => p.classList.remove("dim")); const h = document.getElementById("cfhl"); if (h) h.innerHTML = ""; $("cmap").querySelectorAll(".cfn").forEach(n => n.classList.remove("on")); }
function showPath(s) {
  if (!POS) return; clearHL();
  const x = C.stocks[s], o = outOf(s), h = document.getElementById("cfhl"); if (!x || !h) return;
  $("cmap").querySelectorAll(".cfl").forEach(p => p.classList.add("dim"));
  const {ys, yl, yo, xs, xl1, xl2, xo} = POS;
  x.L.forEach(l => {
    if (ys[x.sec] != null) h.appendChild(el("path", {d: curve(xs + 6, ys[x.sec], xl1 - 6, yl[l]), class: "cfp"}));
    if (o) h.appendChild(el("path", {d: curve(xl2 + 6, yl[l], xo - 6, yo[o]), class: "cfp"}));
  });
  $("cmap").querySelectorAll(".cfn").forEach(n => n.classList.toggle("on", n.dataset.sec === x.sec || x.L.includes(n.dataset.l) || n.dataset.o === o));
  const tag = el("text", {x: xo - 10, y: (o ? yo[o] : 20) - 30, "text-anchor": "end", class: "cftag"}); tag.textContent = s + " · " + x.L.length + " lists"; h.appendChild(tag);
}

const dots = s => { const x = C.stocks[s]; return `<span class="cfd" aria-label="${x.L.length} lists">${C.lists.map(l => `<i class="${x.L.includes(l.id) ? "on" : ""}" title="${esc(l.name)}"></i>`).join("")}</span>`; };
function drawTables() {
  $("csum").textContent = C.summary;
  $("cconfn").textContent = C.conf.length; $("cnearn").textContent = C.near.length; $("cwatchn").textContent = C.watch.length;
  $("cconft").innerHTML = C.conf.length ? `<div class="scroll"><table class="mini cft"><thead><tr><th>Stock</th><th>Lists</th><th class="r">RS</th><th class="r">From high</th><th>Sector</th></tr></thead><tbody>${C.conf.map(s => { const x = C.stocks[s];
    return `<tr data-s="${esc(s)}"><td><a href="${stockUrl(s)}"><b>${esc(s)}</b></a>${x.inv ? `<div class="mut sm">Bought by ${esc(x.inv)}</div>` : ""}</td><td>${dots(s)} <b>${x.L.length}</b></td><td class="r">${rsb(x.rs)}</td><td class="r ${cls(x.fh)}">${pct(x.fh)}</td><td class="mut sm">${esc(x.sec)}</td></tr>`; }).join("")}</tbody></table></div>`
    : '<p class="empty">No name is in 3 lists today. In a weak market that is itself a message: stay patient.</p>';
  $("cneart").innerHTML = C.near.slice(0, 40).map(s => `<a class="chipf" data-s="${esc(s)}" href="${stockUrl(s)}" title="${esc(C.stocks[s].L.map(l => C.lists.find(x => x.id === l).name).join(" + "))}">${esc(s)} <small>${C.stocks[s].rs ?? ""}</small></a>`).join("") || '<p class="empty">None today.</p>';
  $("cwatcht").innerHTML = C.watch.length ? `<table class="mini cfw"><tbody>${C.watch.slice(0, 25).map(s => { const x = C.stocks[s];
    const bad = x.w.includes("Bad news this week") ? badNews(s) : null;
    return `<tr data-s="${esc(s)}"><td><a href="${stockUrl(s)}"><b>${esc(s)}</b></a></td><td>${x.w.map(w => `<span class="fl neg">${esc(w)}</span>`).join(" ")}${bad === null ? "" : bad
      ? `<div class="cfwhy" title="${esc(bad.t)}"><b class="fty">${esc(bad.ty || "Bad news")}</b> · <a class="mut sm" href="fundamentals.html#q=${encodeURIComponent(s)}">all news →</a> · ${bad.u ? `<a href="${esc(bad.u)}" target="_blank" rel="noopener">${esc(bad.t)}</a>` : esc(bad.t)}</div>`
      : `<div class="cfwhy mut sm">The headline behind this flag is no longer read as bad news (tagging rules were tightened); the flag clears at the next update. <a href="fundamentals.html#q=${encodeURIComponent(s)}">See the news →</a></div>`}</td><td class="r">${rsb(x.rs)}</td></tr>`; }).join("")}</tbody></table>` : '<p class="empty">Nothing to watch out for today.</p>';
  $("clogt").innerHTML = C.log.length ? C.log.slice(0, 10).map(g => `<div class="cflog"><b>${esc(g.d)}</b>
      <div>${g.in.length ? g.in.map(s => `<a class="fl pos" href="${stockUrl(s)}">+ ${esc(s)}</a>`).join(" ") : '<span class="mut sm">no one joined</span>'}</div>
      <div>${g.out.length ? g.out.map(s => `<a class="fl neg" href="${stockUrl(s)}">− ${esc(s)}</a>`).join(" ") : '<span class="mut sm">no one dropped</span>'}</div></div>`).join("")
    : '<p class="empty">The change log starts with the next update: it compares each evening with the one before.</p>';
  $("clists").innerHTML = C.lists.map(l => `<div><b>${esc(l.name)}</b> <span class="mut">${l.n}</span><p>${esc(l.desc)}</p></div>`).join("");
}

function setFlow(on) { document.body.classList.toggle("cfstill", !on); $("flowbtn").setAttribute("aria-pressed", String(on)); $("flowbtn").textContent = on ? "Flow on" : "Flow off"; store("msd-flow", on ? "on" : "off"); }
async function cBoot() {
  try { C = await (await fetch("data/confluence.json", {cache: "no-cache"})).json(); if (isFail(C)) { document.querySelector("main, body").insertAdjacentHTML("afterbegin", failNote(C)); return; } }
  catch (e) { $("csum").textContent = "The map appears after the next evening update."; return; }
  try { NW = await (await fetch("data/news.json", {cache: "no-cache"})).json(); if (isFail(NW)) NW = null; } catch (e) { NW = null; }
  drawTables(); drawMap();
  setFlow(store("msd-flow") !== "off" && !matchMedia("(prefers-reduced-motion: reduce)").matches);
  document.querySelectorAll("#cconft, #cneart, #cwatcht").forEach(b => {
    b.addEventListener("mouseover", e => { const r = e.target.closest("[data-s]"); if (r) showPath(r.dataset.s); });
    b.addEventListener("mouseleave", clearHL);
  });
}
$("flowbtn").addEventListener("click", () => setFlow(document.body.classList.contains("cfstill")));
cBoot();
