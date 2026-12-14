"""Confluence map: which stocks show up in several independent signal lists at once.

Lists (a stock can be in many):
  strong   Stage 2 and RS 80+                 (trend and leadership)
  tight    VCP / tight base / tight coil      (the coiled spring)
  pull     Pullback to the rising EMA
  pivot    At the pivot or breaking out
  lrr      Launch · Rest · Release / second leg
  hot      In a hot (leading) industry
  news     Good business news this week, no bad news
  money    A big investor bought in the last 30 days
Confirmed = in 3 or more lists, at least one of them a chart setup (tight, pullback, pivot, staircase). One list away = one short.
Watch out = bad news, a double top, or a Stage 2 stock that closed under its 50-day line.
A short history is kept so the page can show who joined or dropped out since the last update.
"""
import json
import os
from datetime import datetime, timedelta

LISTS = [
    ("strong", "Stage 2 · RS 80+", "Rising trend and stronger than 80% of stocks"),
    ("tight", "Tight base / VCP", "Price coiling in a tight range with shrinking swings"),
    ("pull", "Pullback / riding EMA", "A pause back to, or an orderly climb along, the rising 10 / 21-day line"),
    ("pivot", "At pivot / breakout", "Right at the buy point, breaking out today, or a breakout that came back to retest and held"),
    ("lrr", "Launch · Rest · Release", "Big move, rest, tightness: the staircase"),
    ("hot", "Hot industry", "Its industry is among today's leaders"),
    ("news", "Good news", "Positive business news this week, no bad news"),
    ("money", "Big investor buying", "A well-known investor or fund bought in the last 30 days"),
]
SCAN_LISTS = {
    "tight": {"core_vcp", "tight", "tightspot", "cook_tight", "twt", "ema_squeeze"},
    "pull": {"core_pull", "pullback", "pat_retest_ema", "ema_ride"},
    "pivot": {"ready", "breakout", "top10", "darvas_bo", "fractal_bo", "multiyear", "core_ipo", "pat_retest"},
    "lrr": {"pat_launch_rest", "pat_launch_coil", "core_leg", "prior_leg", "htf"},
}


def build(D, news, out_dir):
    sc = D.get("sc") or {}
    prof = sc.get("profiles") or {}
    member = {r[0]: set(r[9] or []) for r in (sc.get("index") or [])}
    tally = (news or {}).get("tally") or {}
    cut = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    money = {}
    for m in (news or {}).get("moves") or []:
        if m.get("act", "").startswith("Bought") and m.get("w", "")[:10] >= cut:
            for s in m.get("syms") or []:
                money.setdefault(s, m.get("inv"))
    dt = {}
    for x in sc.get("scans") or []:
        if x.get("id") == "dbl":
            for r in x.get("rows") or []:
                if str(r.get("st", "")).startswith("dt_"):
                    dt[r["s"]] = "Double top " + ("broken" if r["st"] == "dt_break" else "forming")

    stocks, counts = {}, {k: 0 for k, _, _ in LISTS}
    for s, p in prof.items():
        mem, t = member.get(s, set()), tally.get(s) or {}
        L = []
        if p.get("stage2") and (p.get("rs") or 0) >= 80:
            L.append("strong")
        for k, ids in SCAN_LISTS.items():
            if mem & ids:
                L.append(k)
        if (p.get("grp") or {}).get("hot"):
            L.append("hot")
        if t.get("pos", 0) > 0 and t.get("neg", 0) == 0:
            L.append("news")
        if s in money:
            L.append("money")
        warn = []
        if t.get("neg", 0) > 0:
            warn.append("Bad news this week")
        if s in dt:
            warn.append(dt[s])
        if p.get("stage2") and ((p.get("ema") or {}).get("e50") or 1) < 0:
            warn.append("Closed under its 50-day line")
        if not L and not warn:
            continue
        for k in L:
            counts[k] += 1
        stocks[s] = {"sec": p.get("sector") or "Other", "grp": p.get("group") or "", "L": L, "w": warn, "rs": p.get("rs"),
                     "st2": bool(p.get("stage2")), "fh": p.get("from_high"), "chg": p.get("chg"), "c": p.get("close"),
                     "inv": money.get(s)}

    # only strong, clean names count as confirmed (a warning keeps a name out)
    SETUP = {"tight", "pull", "pivot", "lrr"}
    ok = lambda x: not x["w"] and bool(SETUP & set(x["L"]))
    conf = sorted([s for s, x in stocks.items() if len(x["L"]) >= 3 and ok(x)], key=lambda s: (-len(stocks[s]["L"]), -(stocks[s]["rs"] or 0)))
    near = sorted([s for s, x in stocks.items() if (len(x["L"]) == 2 and ok(x)) or (len(x["L"]) >= 3 and not x["w"] and not ok(x))],
                  key=lambda s: -(stocks[s]["rs"] or 0))
    for s, x in stocks.items():
        x["o"] = "conf" if s in conf else "near" if s in near else ("one" if x["L"] and not x["w"] else None)
    watch = sorted([s for s, x in stocks.items() if x["w"] and (x["st2"] or len(x["L"]) >= 2)], key=lambda s: -(stocks[s]["rs"] or 0))[:40]

    # sectors in today's rank order (Market page), with how many names they have in the lists
    rank = {x.get("name"): x.get("rank") for x in (D.get("sectors") or [])}
    secs = {}
    for s, x in stocks.items():
        if x["L"]:
            d = secs.setdefault(x["sec"], {"name": x["sec"], "rank": rank.get(x["sec"]), "n": 0, "conf": 0})
            d["n"] += 1
            d["conf"] += s in conf
    seclist = sorted(secs.values(), key=lambda d: (d["rank"] is None, d["rank"] or 999, -d["n"]))

    # history: who joined or dropped since the last update
    path = os.path.join(out_dir, "data", "confluence.json")
    hist = {}
    try:
        old = json.load(open(path, encoding="utf-8"))
        hist = old.get("hist") or {}
    except Exception:
        pass
    asof = str(D.get("asof"))
    hist[asof] = conf
    days = sorted(hist)[-15:]
    hist = {d: hist[d] for d in days}
    log = []
    for a, b in zip(days, days[1:]):
        A, B = set(hist[a]), set(hist[b])
        log.append({"d": b, "in": sorted(B - A), "out": sorted(A - B)})
    log.reverse()

    # one-line summary in plain words
    top_secs = [d["name"] for d in sorted(seclist, key=lambda d: -d["conf"]) if d["conf"] and d["name"] != "Other"][:2]
    lead = ", ".join(conf[:3])
    j = log[0] if log else {"in": [], "out": []}
    parts = []
    parts.append(" and ".join(top_secs) + " lead the confirmed list" if top_secs else "No sector stands out")
    if conf:
        parts[-1] += f"; {lead} {'are' if len(conf) > 1 else 'is'} in the most lists"
    tail = f"{len(conf)} names confirmed, {len(near)} one list away, {len(watch)} to watch out for"
    if log:
        tail += f"; {len(j['in'])} joined and {len(j['out'])} dropped since the last update"
    summary = parts[0] + ". " + tail + "."

    out = {"asof": asof, "lists": [{"id": k, "name": n, "desc": d, "n": counts[k]} for k, n, d in LISTS], "sectors": seclist,
           "stocks": stocks, "conf": conf, "near": near, "watch": watch, "log": log, "hist": hist, "summary": summary}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return out
