"""Momentum tracker: find runners early, then follow how well they hold their momentum.

Detection ("ignition"): a close at a fresh 6-month high on 1.5x+ volume, above a rising 50-day line, with RS 70+.
From that day the stock is tracked: return since detection, peak return, how much it gave back from the peak,
the worst pullback during the run, and how many fresh breakouts it made since. A run ends when price closes 3%
under the 50-day line or falls 25% from its peak.

Lists:
  top      - live runs ranked by return since detection
  strong   - peak return 20%+ and still within 20 points of the peak
  smooth   - steady runners: worst pullback 15% or less, 3+ fresh breakouts
  early    - detected in the last 10 sessions: the ones to research now
  resil    - "refuses to fall": RS 70+ stocks that held up on the market's down days of the last 30 sessions
History: every run that started in the last two years, and what it did next, so we know what to expect.
"""
import json
import os

import numpy as np
import pandas as pd

from . import analyze

END_E50 = 0.97
END_DD = 0.25


def build(bhav, D, out, news=None):
    prof = ((D.get("sc") or {}).get("profiles")) or {}
    syms = sorted(s for s in prof if not analyze.is_etf(s))
    P = analyze.build_panels(bhav[bhav["symbol"].isin(syms)])
    syms = [s for s in syms if s in P["close"].columns]
    c, h, l, v = (P[k][syms] for k in ("close", "high", "low", "vol"))
    dates = list(c.index)
    T = len(dates) - 1
    e50 = c.ewm(span=50, adjust=False, min_periods=50).mean()
    v50 = v.shift(1).rolling(50, min_periods=30).mean()
    hi126 = h.shift(1).rolling(126, min_periods=100).max()
    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    rs = w.where(c.shift(63).notna()).rank(axis=1, pct=True) * 99
    ign = (c > hi126) & (v >= v50 * 1.5) & (c > e50) & (e50 > e50.shift(10)) & (rs >= 70)
    fresh = (c > h.shift(1).rolling(20, min_periods=15).max()) & (v >= v50 * 1.3)    # a fresh breakout during the run

    C, E, IG, FR, H = c.to_numpy(float), e50.to_numpy(float), ign.to_numpy(bool), fresh.to_numpy(bool), h.to_numpy(float)
    runs = []                                         # every run: (sym, start t, end t or None, stats)
    for j, s in enumerate(syms):
        t, n = 0, len(dates)
        while t < n:
            if not IG[t, j]:
                t += 1
                continue
            t0, p0 = t, C[t, j]
            peak, worst, nf, k = p0, 0.0, 0, t
            end = None
            for k in range(t + 1, n):
                ck = C[k, j]
                if np.isnan(ck):
                    continue
                peak = max(peak, ck)
                worst = max(worst, 1 - ck / peak)
                nf += bool(FR[k, j])
                if ck < E[k, j] * END_E50 or ck < peak * (1 - END_DD):
                    end = k
                    break
            runs.append((s, j, t0, end, p0))
            t = (end + 1) if end is not None else n
    f = lambda z, k=1: None if z is None or (isinstance(z, float) and np.isnan(z)) else round(float(z), k)

    def stats(j, t0, end):
        last = end if end is not None else T
        seg = C[t0:last + 1, j]
        seg = seg[~np.isnan(seg)]
        p0, cur = seg[0], seg[-1]
        pk = np.maximum.accumulate(seg)
        return {"ret": (cur / p0 - 1) * 100, "peak": (pk[-1] / p0 - 1) * 100, "give": (pk[-1] - cur) / p0 * 100,
                "worst": float(np.max(1 - seg / pk)) * 100, "nf": int(FR[t0 + 1:last + 1, j].sum()), "days": int(last - t0),
                "from_pk": (cur / pk[-1] - 1) * 100}

    # ---- fundamentals we already know: news tone, big investor buys, accumulation
    good, bad, inv = {}, {}, {}
    if news:
        for it in news.get("items", []) or []:
            for s in it.get("y") or []:
                if it.get("l") == "pos":
                    good[s] = good.get(s, 0) + 1
                elif it.get("l") == "neg":
                    bad[s] = bad.get(s, 0) + 1
        for m in news.get("moves", []) or []:
            if (m.get("act") or "").lower().startswith(("buy", "bought", "lap")):
                for s in m.get("syms", []) or []:
                    inv.setdefault(s, m.get("inv") or m.get("name"))
    acc = {}
    try:
        with open(os.path.join(out, "data", "accum.json"), encoding="utf-8") as fh:
            acc = {r_["s"]: r_ for r_ in json.load(fh).get("rows", [])}
    except Exception:
        pass

    live = []
    for s, j, t0, end, p0 in runs:
        if end is not None:
            continue
        st = stats(j, t0, end)
        p = prof.get(s, {})
        a = acc.get(s) or {}
        live.append({"s": s, "g": p.get("group") or "", "size": p.get("size") or "", "rs": p.get("rs"), "st2": bool(p.get("stage2")),
                     "d0": str(dates[t0])[:10], "p0": f(p0, 2), "c": f(C[T, j], 2), "ret": f(st["ret"]), "peak": f(st["peak"]),
                     "give": f(st["give"]), "worst": f(st["worst"]), "nf": st["nf"], "days": st["days"], "fpk": f(st["from_pk"]),
                     "chg": p.get("chg"), "good": good.get(s, 0), "bad": bad.get(s, 0), "inv": inv.get(s),
                     "acc": bool(a.get("conf")), "accs": a.get("score"), "scans": len(p.get("scans") or [])})

    top = sorted(live, key=lambda z: -(z["ret"] or 0))[:30]
    strong = sorted([z for z in live if (z["peak"] or 0) >= 20 and (z["give"] or 0) <= 20], key=lambda z: -(z["ret"] or 0))[:40]
    smooth = sorted([z for z in live if (z["worst"] or 99) <= 15 and z["nf"] >= 3 and (z["ret"] or 0) > 10], key=lambda z: (z["worst"], -(z["ret"] or 0)))[:40]
    early = sorted([z for z in live if z["days"] <= 10], key=lambda z: (z["days"], -(z["rs"] or 0)))[:60]

    # ---- refuses to fall: last 30 sessions, the market's worst days
    turn = (P["val_cr"][syms] if "val_cr" in P else c * v / 1e7).rolling(20, min_periods=15).mean()
    ret1 = c.pct_change() * 100
    liq = turn.iloc[-1] >= 5
    mkt = ret1.iloc[-30:].loc[:, liq].median(axis=1)
    downs = mkt[mkt <= -0.6].index
    hi250 = h.rolling(250, min_periods=120).max()
    fh = (c.iloc[-1] / hi250.iloc[-1] - 1) * 100
    mkt_fh = fh[liq].median()
    resil = []
    if len(downs) >= 2:
        on = ret1.loc[downs]
        avg_on = on.mean()
        green = (on > 0).mean() * 100
        beat = on.sub(mkt.loc[downs], axis=0).mean()
        for s in syms:
            p = prof.get(s, {})
            if not liq[s] or (p.get("rs") or 0) < 70 or pd.isna(avg_on[s]) or fh[s] < -12:
                continue
            if beat[s] < 0.8:
                continue
            resil.append({"s": s, "g": p.get("group") or "", "size": p.get("size") or "", "rs": p.get("rs"), "c": f(C[T, syms.index(s)], 2),
                          "on": f(avg_on[s], 2), "beat": f(beat[s], 2), "green": f(green[s], 0), "fh": f(fh[s]), "st2": bool(p.get("stage2")),
                          "acc": bool((acc.get(s) or {}).get("conf")), "good": good.get(s, 0), "inv": inv.get(s)})
        resil.sort(key=lambda z: (-(z["beat"] or 0)))
        resil = resil[:40]

    # ---- history: what the FIRST 20 sessions of a run say about the NEXT 40 (no peeking: judged at day 20, measured after)
    first = max(260, T - 500)
    H = []
    for s, j, t0, end, p0 in runs:
        if t0 < first or t0 > T - 60:
            continue
        k20, k60 = t0 + 20, t0 + 60
        seg = C[t0:k20 + 1, j]
        if np.isnan(seg).any():
            continue
        alive = end is None or end > k20
        pb20 = float(np.max(1 - seg / np.maximum.accumulate(seg))) * 100
        fwd = C[k20:k60 + 1, j]
        fwd = fwd[~np.isnan(fwd)]
        if not len(fwd):
            continue
        H.append({"alive": alive, "pb20": pb20, "nf20": int(FR[t0 + 1:k20 + 1, j].sum()), "fh20": seg[-1] / np.max(seg),
                  "r40": (fwd[-1] / fwd[0] - 1) * 100, "pk40": (np.max(fwd) / fwd[0] - 1) * 100, "dd40": (1 - np.min(fwd) / fwd[0]) * 100})

    def summ(rows):
        if not rows:
            return None
        r40 = np.array([x["r40"] for x in rows])
        pk = np.array([x["pk40"] for x in rows])
        dd = np.array([x["dd40"] for x in rows])
        return {"n": len(rows), "r40": round(float(np.median(r40)), 1), "avg40": round(float(r40.mean()), 1), "w40": round(float((r40 > 0).mean() * 100)),
                "p20": round(float((pk >= 20).mean() * 100)), "d10": round(float((dd >= 10).mean() * 100))}
    live20 = [x for x in H if x["alive"]]
    hist = {"all": summ(live20),
            "calm": summ([x for x in live20 if x["pb20"] <= 8]),
            "rough": summ([x for x in live20 if x["pb20"] > 8]),
            "fresh2": summ([x for x in live20 if x["nf20"] >= 2]),
            "fresh0": summ([x for x in live20 if x["nf20"] == 0]),
            "best": summ([x for x in live20 if x["pb20"] <= 8 and x["nf20"] >= 2 and x["fh20"] >= 0.95])}
    base = []
    for t in range(first, T - 40, 5):
        a_ = (c.iloc[min(t + 40, T)] / c.iloc[t] - 1) * 100
        base += a_[turn.iloc[t] >= 5].dropna().tolist()
    base = np.array(base)
    hist["market"] = {"n": int(len(base)), "r40": round(float(np.median(base)), 1), "avg40": round(float(base.mean()), 1), "w40": round(float((base > 0).mean() * 100))}

    # ---- today's shortlist: the funnel, done automatically
    try:
        with open(os.path.join(out, "data", "confluence.json"), encoding="utf-8") as fh_:
            cfs = json.load(fh_).get("stocks", {})
    except Exception:
        cfs = {}
    try:
        with open(os.path.join(out, "data", "accum.json"), encoding="utf-8") as fh_:
            opf = {x["s"]: x["why"][0] for x in json.load(fh_).get("flags", [])}
    except Exception:
        opf = {}
    inl = {}
    for k, L in (("early", early), ("smooth", smooth), ("resil", resil), ("strong", strong)):
        for z in L:
            inl.setdefault(z["s"], []).append(k)
    byS = {z["s"]: z for z in live}
    cut, picks = [], []
    for s, ks in inl.items():
        p = prof.get(s, {})
        e21 = (p.get("ema") or {}).get("e21")
        why_out = (f"operator warning ({opf[s][:60]})" if s in opf else "not Stage 2" if not p.get("stage2") else
                   f"RS {p.get('rs')} under 80" if (p.get("rs") or 0) < 80 else
                   f"{p.get('from_high')}% from its high" if (p.get("from_high") or -99) < -10 else None)
        if why_out:
            cut.append({"s": s, "why": why_out})
            continue
        z = byS.get(s, {})
        a = acc.get(s) or {}
        cf_ = (cfs.get(s) or {}).get("o")
        ap = (p.get("ap") or [None])[0]
        pts, why = 0, []
        if a.get("conf"):
            pts += 2; why.append("accumulation confirmed")
        elif (a.get("score") or 0) >= 6:
            pts += 1; why.append(f"accumulation {a.get('score')}/7")
        if cf_ == "conf":
            pts += 2; why.append("Confluence confirmed")
        elif cf_ == "near":
            pts += 1; why.append("one list from Confluence")
        if ap:
            pts += 1; why.append("A+ near miss" if ap == "near" else "A+ today")
        if inv.get(s):
            pts += 1; why.append(f"{inv[s].split(' (')[0]} bought")
        if good.get(s):
            pts += 1; why.append("good news")
        if bad.get(s):
            pts -= 2; why.append("bad news: check it")
        if z.get("nf", 0) >= 3:
            pts += 1; why.append(f"{z['nf']} fresh breakouts")
        if z and (z.get("worst") or 99) <= 10:
            pts += 1; why.append(f"worst pullback {z['worst']}%")
        if len(ks) >= 2:
            pts += 2; why.insert(0, "in " + " + ".join({"early": "New runs", "smooth": "Steady runners", "resil": "Refuses to fall", "strong": "Strong runs"}[k] for k in ks))
        picks.append({"s": s, "g": p.get("group") or "", "size": p.get("size") or "", "rs": p.get("rs"), "fh": p.get("from_high"),
                      "e21": None if e21 is None else round(float(e21), 1), "pts": pts, "why": why, "lists": ks, "days": z.get("days"),
                      "ret": z.get("ret"), "biz": bool(a.get("conf") or inv.get(s) or good.get(s))})
    buy = sorted([x for x in picks if x["e21"] is not None and x["e21"] <= 7 and x["pts"] >= 3 and "early" not in x["lists"] or
                  (x["e21"] is not None and x["e21"] <= 7 and x["pts"] >= 4)], key=lambda x: -x["pts"])[:6]
    took = {x["s"] for x in buy}
    wait = sorted([x for x in picks if x["s"] not in took and x["e21"] is not None and x["e21"] > 7 and (len(x["lists"]) >= 2 or x["pts"] >= 3)],
                  key=lambda x: -x["pts"])[:8]
    took |= {x["s"] for x in wait}
    research = sorted([x for x in picks if x["s"] not in took and "early" in x["lists"] and (x["e21"] or 0) <= 10],
                      key=lambda x: (-x["pts"], -(x["rs"] or 0)))[:6]
    short = {"buy": buy, "wait": wait, "research": research, "cut": sorted(cut, key=lambda x: x["s"])[:40], "n_in": len(inl)}

    data = {"asof": str(dates[T])[:10], "live": len(live), "short": short, "top": top, "strong": strong, "smooth": smooth, "early": early, "resil": resil,
            "downs": [str(d)[:10] for d in downs], "mkt_fh": f(mkt_fh), "hist": hist, "hist_from": str(dates[first])[:10]}
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "momo.json"), "w", encoding="utf-8") as fh_:
        json.dump(data, fh_, ensure_ascii=False, separators=(",", ":"))
    return data
