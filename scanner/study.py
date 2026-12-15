"""Chart study: good-looking chart shapes in ANY liquid stock, strong or weak.

This is for learning, not a buy list. RS and Stage 2 are shown as labels, never required.
Three parts:
  today    - the cleanest shapes on the latest day, each with a "beauty" score and plain reasons
  recent   - what the same detector found 10 and 20 sessions ago, and what happened next
  history  - the same shapes over about two years, split by strong stocks (RS 70+ and Stage 2)
             and the rest, so we learn which shapes are worth trading
Writes docs/data/study.json.
"""
import json
import os
import time

import numpy as np
import pandas as pd

from . import analyze

PATTERNS = [
    ("coil", "Tight coil (contraction)", "Each swing smaller than the one before, volume drying up, price near the top of the base. The classic VCP-like look."),
    ("squeeze", "EMA squeeze", "The 10, 21 and 50-day lines bunched within 3% with price sitting on top of them. Energy is stored; a move usually follows."),
    ("flat", "Flat base near the top", "A sideways box of 15% or less, price in the top part of it, the ceiling tested at least twice."),
    ("asc", "Higher lows into a flat top", "Sellers stop at the same price while buyers step in higher each time: an ascending triangle."),
    ("nr", "Quiet day in a coil (NR7 / inside day)", "Today is the narrowest day of the last 7 or sits inside yesterday, close to recent highs. Often the calm before a move."),
    ("cup", "Cup forming", "A rounded dip of 15-40% and a climb back to within 8% of the old high, with or without a small handle."),
    ("retest", "Breakout retest", "Broke above a 3-month high recently and has come back calmly to that level, holding it."),
]
PNAME = {k: n for k, n, _ in PATTERNS}
FWD = 20          # sessions we follow a shape for
STOP = 0.08       # 8% stop for the history test
GOAL = 0.10       # "worked" = +10% before -8%


def _ema(df, n):
    return df.ewm(span=n, adjust=False, min_periods=n).mean()


class Panels:
    def __init__(self, P, syms):
        self.dates = list(P["close"].index)
        cols = [s for s in syms if s in P["close"].columns]
        self.syms = cols
        g = lambda k: P[k][cols]
        c, h, l, o, v = g("close"), g("high"), g("low"), g("open"), g("vol")
        self.c, self.h, self.l, self.o, self.v = (x.to_numpy(float) for x in (c, h, l, o, v))
        self.e10, self.e21, self.e50 = (_ema(c, n).to_numpy(float) for n in (10, 21, 50))
        self.s50 = c.rolling(50, min_periods=50).mean().to_numpy(float)
        self.s150 = c.rolling(150, min_periods=150).mean().to_numpy(float)
        self.s200 = c.rolling(200, min_periods=200).mean().to_numpy(float)
        self.v50 = v.shift(1).rolling(50, min_periods=30).mean().to_numpy(float)
        self.hi250 = h.rolling(250, min_periods=60).max().to_numpy(float)
        rng = ((h - l) / c)
        self.rng = rng.to_numpy(float)
        self.medrng20 = rng.rolling(20, min_periods=15).median().to_numpy(float)
        # strength at any past date: IBD-style weighted return, as a percentile across stocks
        r = lambda n: c / c.shift(n) - 1
        w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
        w = w.where(c.shift(63).notna())
        self.rs = (w.rank(axis=1, pct=True) * 99).to_numpy(float)
        st2 = (c > self.df(self.s50, c)) & (self.df(self.s50, c) > self.df(self.s150, c)) & (self.df(self.s150, c) > self.df(self.s200, c)) \
            & (self.df(self.s200, c) > self.df(self.s200, c).shift(20))
        self.st2 = st2.to_numpy(bool)

    @staticmethod
    def df(a, like):
        return pd.DataFrame(a, index=like.index, columns=like.columns)


def _swing_lows(lo, k=3):
    out = []
    for i in range(k, len(lo) - k):
        seg = lo[i - k:i + k + 1]
        if lo[i] == np.nanmin(seg):
            out.append(i)
    return out


def detect(X, j, t):
    """All shapes stock j shows at day index t. Returns list of (pattern, pivot, base_low, score_bonus, reasons)."""
    c, h, l, v = X.c[:t + 1, j], X.h[:t + 1, j], X.l[:t + 1, j], X.v[:t + 1, j]
    n = np.count_nonzero(~np.isnan(c))
    if n < 60 or np.isnan(c[-1]) or np.isnan(c[-60:]).any():
        return []
    C = c[-1]
    e10, e21, e50 = X.e10[t, j], X.e21[t, j], X.e50[t, j]
    v50 = X.v50[t, j]
    vdry = np.nanmean(v[-10:]) / v50 if v50 and v50 > 0 else np.nan
    out = []

    # 1. tight coil: four 10-day blocks, ranges shrinking, last one tight, near the 40-day high
    blocks = [(np.nanmax(h[-40 + 10 * i:len(h) - 30 + 10 * i if i < 3 else None]), np.nanmin(l[-40 + 10 * i:len(l) - 30 + 10 * i if i < 3 else None])) for i in range(4)]
    rr = [(a / b - 1) * 100 for a, b in blocks]
    top40 = np.nanmax(h[-40:])
    if (rr[3] <= 8 and rr[3] <= 0.6 * rr[0] and rr[2] <= rr[1] * 1.15 and rr[3] <= rr[2] * 1.05 and rr[0] >= 8
            and C >= top40 * 0.94 and (np.isnan(vdry) or vdry <= 0.85)):
        out.append(("coil", float(np.nanmax(h[-10:])), float(np.nanmin(l[-10:])), 10,
                    [f"Swings shrank {rr[0]:.0f}% → {rr[1]:.0f}% → {rr[2]:.0f}% → {rr[3]:.0f}%",
                     f"Volume {vdry:.1f}× normal (drying up)" if not np.isnan(vdry) else "Volume quiet"]))

    # 2. EMA squeeze
    if not np.isnan(e50):
        spread = (max(e10, e21, e50) / min(e10, e21, e50) - 1) * 100
        slope50 = (e50 / X.e50[t - 10, j] - 1) * 100 if t >= 10 and not np.isnan(X.e50[t - 10, j]) else -9
        r10 = (np.nanmax(h[-10:]) / np.nanmin(l[-10:]) - 1) * 100
        if spread <= 3 and C > max(e10, e21, e50) and C <= max(e10, e21, e50) * 1.05 and slope50 >= -0.5 and r10 <= 10:
            out.append(("squeeze", float(np.nanmax(h[-10:])), float(min(np.nanmin(l[-10:]), e50)), 6,
                        [f"10/21/50-day lines within {spread:.1f}% of each other", f"Price just above them, 10-day range {r10:.0f}%"]))

    # 3. flat base near the top (look back 30-60 days, pick the longest window that fits)
    for N in (60, 45, 30):
        hh, ll = np.nanmax(h[-N:]), np.nanmin(l[-N:])
        depth = (hh / ll - 1) * 100
        if depth <= 15 and C >= ll + 0.75 * (hh - ll):
            touch = np.where(h[-N:] >= hh * 0.985)[0]
            groups = 1 + int(np.sum(np.diff(touch) > 4)) if len(touch) else 0
            if groups >= 2:
                out.append(("flat", float(hh), float(ll), 5, [f"{N}-day box only {depth:.0f}% deep", f"Ceiling ₹{hh:,.1f} tested {groups} times"]))
                break

    # 4. ascending triangle: flat top, rising swing lows, last 40 days
    hh = np.nanmax(h[-40:])
    touch = np.where(h[-40:] >= hh * 0.98)[0]
    groups = 1 + int(np.sum(np.diff(touch) > 4)) if len(touch) else 0
    sl = _swing_lows(l[-40:], 3)
    if groups >= 2 and len(sl) >= 3 and C >= hh * 0.95:
        lows = [l[-40:][i] for i in sl[-3:]]
        if lows[0] < lows[1] < lows[2] and (hh / lows[0] - 1) * 100 <= 25:
            out.append(("asc", float(hh), float(lows[2]), 7, [f"Top ₹{hh:,.1f} held {groups} times", "Three rising lows: " + " → ".join(f"₹{x:,.0f}" for x in lows)]))

    # 5. NR7 / inside day near highs, in an orderly stock
    r7 = h[-7:] - l[-7:]
    inside = h[-1] <= h[-2] and l[-1] >= l[-2]
    nr7 = r7[-1] == np.nanmin(r7)
    hi50 = np.nanmax(h[-50:])
    if (nr7 or inside) and not np.isnan(e21) and C > e21 and C >= hi50 * 0.92:
        lab = "NR7 and inside day" if nr7 and inside else "NR7 (narrowest day in 7)" if nr7 else "Inside day"
        out.append(("nr", float(h[-1]), float(l[-1]), 3 if nr7 and inside else 0, [lab, f"{(C / hi50 - 1) * 100:+.0f}% from the 50-day high, above the 21-day line"]))

    # 6. cup forming: left rim 40-150 days back, 15-40% deep, now within 8% of the rim
    if n >= 80:
        L = min(150, n - 1)
        seg = h[-L:-30]
        if len(seg) and not np.isnan(seg).all():
            a = int(np.nanargmax(seg))
            rim = seg[a]
            after = l[-L + a:]
            b = int(np.nanargmin(after))
            bot = after[b]
            depth = (1 - bot / rim) * 100
            ln = len(after)
            if 15 <= depth <= 40 and 0.25 <= b / ln <= 0.75 and C >= rim * 0.92 and C <= rim * 1.01 and np.nanmax(h[-10:]) <= rim * 1.02:
                hd = (np.nanmax(h[-10:]) / np.nanmin(l[-10:]) - 1) * 100
                out.append(("cup", float(rim), float(np.nanmin(l[-10:])), 6 if hd <= 10 else 2,
                            [f"Dipped {depth:.0f}% from ₹{rim:,.0f} and climbed back", f"Handle: last 10 days {hd:.0f}% range" if hd <= 10 else "No tight handle yet"]))

    # 7. breakout retest: broke the prior 3-month high 5-20 days ago, now back near it and holding
    for k in range(5, 21):
        i = len(c) - 1 - k
        if i < 66:
            break
        lvl = np.nanmax(h[i - 63:i])
        if c[i] > lvl and c[i - 1] <= lvl:
            after_lo = np.nanmin(l[i + 1:])
            if lvl * 0.97 <= after_lo and C <= lvl * 1.04 and np.nanmax(h[i:]) >= lvl * 1.04:
                pv = float(np.nanmax(h[i:]))
                out.append(("retest", pv, float(after_lo), 5, [f"Broke ₹{lvl:,.1f} {k} sessions ago", f"Came back to it and held (low ₹{after_lo:,.1f})"]))
            break
    return out


def trend_note(X, j, t):
    """Shapes count only when the stock is not in a clear fall: a coil in a downtrend is not a setup."""
    e50, e50b = X.e50[t, j], X.e50[t - 20, j] if t >= 20 else np.nan
    s200, C = X.s200[t, j], X.c[t, j]
    pen, note = 0, None
    if not np.isnan(e50b) and e50 < e50b * 0.99:
        pen += 12; note = "50-day line falling: shape inside a downtrend"
    if not np.isnan(s200) and C < s200:
        pen += 8; note = note or "Below the 200-day average"
    return pen, note


def beauty(X, j, t, bonus):
    """0-100: how clean the chart looks, regardless of strength."""
    c, h, l = X.c[:t + 1, j], X.h[:t + 1, j], X.l[:t + 1, j]
    C = c[-1]
    med = X.medrng20[t, j]
    rng = X.rng[t - 19:t + 1, j]
    wild = int(np.nansum(rng > 2.2 * med)) if med and med > 0 else 5
    r10 = (np.nanmax(h[-10:]) / np.nanmin(l[-10:]) - 1) * 100
    v50 = X.v50[t, j]
    vdry = np.nanmean(X.v[t - 9:t + 1, j]) / v50 if v50 and v50 > 0 else 1
    e21 = X.e21[t, j]
    cross = int(np.nansum(np.diff(np.sign(c[-20:] - X.e21[t - 19:t + 1, j])) != 0)) if not np.isnan(e21) else 6
    s = (max(0, 25 - max(r10 - 4, 0) * 2.2)            # tight last 10 days
         + max(0, 15 - max(vdry - 0.5, 0) * 25)         # quiet volume
         + max(0, 15 - wild * 4)                        # few wild days
         + max(0, 10 - cross * 2)                       # orderly around the 21-day line
         + max(0, 15 - max((np.nanmax(h[-20:]) / C - 1) * 100 - 1, 0) * 2)   # close to the pivot area
         + bonus + 10)
    pen, _ = trend_note(X, j, t)
    s -= pen
    return int(max(0, min(100, round(s)))), dict(r10=round(r10, 1), vdry=round(float(vdry), 2), wild=wild)


def _follow(X, j, t, pivot, T):
    """What happened after day t: trigger above the pivot, then +10% before -8%?"""
    end = min(T, t + FWD)
    if end <= t:
        return None
    C0 = X.c[t, j]
    hh, ll, cc, oo = X.h[t + 1:end + 1, j], X.l[t + 1:end + 1, j], X.c[t + 1:end + 1, j], X.o[t + 1:end + 1, j]
    res = {"days": int(end - t), "chg": round((cc[-1] / C0 - 1) * 100, 1) if len(cc) and not np.isnan(cc[-1]) else None,
           "best": round((np.nanmax(hh) / C0 - 1) * 100, 1) if len(hh) else None, "trig": False, "out": "waiting"}
    for i in range(len(hh)):
        if hh[i] > pivot * 1.002:
            entry = max(pivot * 1.002, oo[i]) if not np.isnan(oo[i]) else pivot * 1.002
            res["trig"] = True
            stop, goal = entry * (1 - STOP), entry * (1 + GOAL)
            out = "open"
            for k in range(i, len(hh)):
                if ll[k] <= stop and (k > i or oo[i] <= stop):
                    out = "stopped"
                    break
                if hh[k] >= goal:
                    out = "worked"
                    break
            res["out"] = out
            res["ret"] = round((cc[-1] / entry - 1) * 100, 1)
            break
    if not res["trig"]:
        lo = np.nanmin(ll) if len(ll) else np.nan
        res["out"] = "no trigger"
    return res


def _rows_at(X, t, keep):
    rows = []
    for j in range(len(X.syms)):
        if not keep[j]:
            continue
        try:
            found = detect(X, j, t)
        except Exception:
            continue
        for pid, pv, lo, bonus, why in found:
            sc, extra = beauty(X, j, t, bonus)
            _, note = trend_note(X, j, t)
            rows.append({"s": X.syms[j], "j": j, "p": pid, "pv": round(pv, 2), "lo": round(lo, 2), "b": sc, "why": why + ([note] if note else []), "down": bool(note), **extra})
    return rows


def build(bhav, D, out):
    t0 = time.time()
    prof = ((D.get("sc") or {}).get("profiles")) or {}
    syms = sorted(prof)
    P = analyze.build_panels(bhav[bhav["symbol"].isin(syms)])
    X = Panels(P, syms)
    T = len(X.dates) - 1
    keep = np.array([not analyze.is_etf(s) for s in X.syms], bool)

    # ---- today
    today = _rows_at(X, T, keep)
    idx = {r[0]: r for r in ((D.get("sc") or {}).get("index") or [])} if isinstance((D.get("sc") or {}).get("index"), list) and (D.get("sc") or {}).get("index") and isinstance((D["sc"]["index"])[0], list) else {}
    best = {}
    for r in today:                                   # one card per stock: its best-looking shape, others listed
        s = r["s"]
        if s not in best or r["b"] > best[s]["b"]:
            best[s] = dict(r, also=[])
    for r in today:
        if best[r["s"]]["p"] != r["p"]:
            best[r["s"]]["also"].append(r["p"])
    cards = []
    for s, r in best.items():
        p = prof.get(s, {})
        C = float(X.c[T, r["j"]])
        cards.append({"s": s, "n": p.get("name") or "", "g": p.get("group") or "", "p": r["p"], "also": r["also"], "b": r["b"], "why": r["why"],
                      "pv": r["pv"], "lo": r["lo"], "c": round(C, 2), "chg": p.get("chg"), "dist": round((r["pv"] / C - 1) * 100, 1),
                      "rs": p.get("rs"), "st2": bool(p.get("stage2")), "fh": p.get("from_high"), "nsc": len(p.get("scans") or []),
                      "strong": bool((p.get("rs") or 0) >= 70 and p.get("stage2")), "down": r["down"],
                      "al": (lambda e: None not in (e.get("e10"), e.get("e21"), e.get("e50"), e.get("e200")) and 0 < e["e10"] < e["e21"] < e["e50"] < e["e200"])(p.get("ema") or {})})
    cards.sort(key=lambda z: -z["b"])
    cards = [c_ for c_ in cards if c_["b"] >= 45][:150]

    # ---- recent: 10 and 20 sessions ago, what happened next
    recent = []
    for back in (10, 20):
        t = T - back
        rs_ = []
        for r in sorted(_rows_at(X, t, keep), key=lambda z: -z["b"]):
            if r["b"] < 55 or any(x["s"] == r["s"] for x in rs_):
                continue
            f = _follow(X, r["j"], t, r["pv"], T)
            if f is None:
                continue
            strong = bool(X.rs[t, r["j"]] >= 70 and X.st2[t, r["j"]])
            rs_.append({"s": r["s"], "p": r["p"], "b": r["b"], "pv": r["pv"], "c0": round(float(X.c[t, r["j"]]), 2), "strong": strong, **f})
            if len(rs_) >= 30:
                break
        recent.append({"back": back, "date": str(X.dates[t])[:10], "rows": rs_})

    # ---- history: every 5th session over about two years, outcomes split by strength
    hist = {}
    first = max(260, T - 500)
    for t in range(first, T - FWD + 1, 5):
        seen = set()
        for r in sorted(_rows_at(X, t, keep), key=lambda z: -z["b"]):
            if r["b"] < 55 or (r["s"], r["p"]) in seen:
                continue
            seen.add((r["s"], r["p"]))
            f = _follow(X, r["j"], t, r["pv"], T)
            if not f:
                continue
            strong = bool(X.rs[t, r["j"]] >= 70 and X.st2[t, r["j"]])
            for key in ((r["p"], "strong" if strong else "other"), ("all", "strong" if strong else "other")):
                a = hist.setdefault(key, {"n": 0, "trig": 0, "worked": 0, "stopped": 0, "ret": []})
                a["n"] += 1
                if f["trig"]:
                    a["trig"] += 1
                    a["worked"] += f["out"] == "worked"
                    a["stopped"] += f["out"] == "stopped"
                    a["ret"].append(f.get("ret", 0))
    H = []
    for pid in [p[0] for p in PATTERNS] + ["all"]:
        row = {"p": pid}
        for grp in ("strong", "other"):
            a = hist.get((pid, grp))
            if not a or not a["n"]:
                row[grp] = None
                continue
            row[grp] = {"n": a["n"], "trig": round(100 * a["trig"] / a["n"]), "worked": round(100 * a["worked"] / a["trig"]) if a["trig"] else None,
                        "stopped": round(100 * a["stopped"] / a["trig"]) if a["trig"] else None,
                        "avg": round(float(np.mean(a["ret"])), 1) if a["ret"] else None}
        H.append(row)

    data = {"asof": str(X.dates[T])[:10], "patterns": [{"id": k, "name": n, "desc": d} for k, n, d in PATTERNS], "cards": cards,
            "recent": recent, "hist": H, "hist_from": str(X.dates[first])[:10], "hist_to": str(X.dates[T - FWD])[:10],
            "rules": {"fwd": FWD, "stop": int(STOP * 100), "goal": int(GOAL * 100)}}
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "study.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), default=lambda x: x.item() if hasattr(x, "item") else str(x))
    data["seconds"] = round(time.time() - t0, 1)
    return data
