"""Market exposure: one daily score (0-100) that says how much to have invested, built from checks
on all liquid NSE stocks, and tested on our full history.

Every check uses only data up to that day (no peeking). Breakout and follow-through checks only count
events that have already had time to resolve.
"""
import json
import os

import numpy as np
import pandas as pd

from . import analyze

LIQ = 5.0            # ₹ Cr average daily turnover (20 days) to count as liquid


def _panels(bhav):
    syms = [s for s in bhav["symbol"].unique() if not analyze.is_etf(s)]
    P = analyze.build_panels(bhav[bhav["symbol"].isin(syms)])
    return P


def _metrics(c, o, h, l, v, val):
    """Daily market measures from wide price panels (dates x stocks)."""
    chg = (c / c.shift(1) - 1) * 100
    turn = val.rolling(20, min_periods=15).mean()
    liq = turn >= LIQ
    nliq = liq.sum(axis=1).replace(0, np.nan)
    volup = v > v.shift(1)
    v50 = v.shift(1).rolling(50, min_periods=30).mean()
    e10, e20, e21, e50 = (c.ewm(span=n, adjust=False, min_periods=n).mean() for n in (10, 20, 21, 50))
    s50 = c.rolling(50, min_periods=50).mean()
    s200 = c.rolling(200, min_periods=150).mean()
    M = pd.DataFrame(index=c.index)

    up4 = (chg >= 4) & volup & liq
    dn4 = (chg <= -4) & volup & liq
    M["up4"], M["dn4"] = up4.sum(axis=1), dn4.sum(axis=1)
    M["br5"] = M["up4"].rolling(5).sum() / M["dn4"].rolling(5).sum().replace(0, np.nan)
    M["br10"] = M["up4"].rolling(10).sum() / M["dn4"].rolling(10).sum().replace(0, np.nan)
    M["up10"], M["dn10"] = M["up4"].rolling(10).sum(), M["dn4"].rolling(10).sum()

    M["p20"] = ((c > e20) & (e20 > e20.shift(5)) & liq).sum(axis=1) / nliq * 100      # short-term uptrend
    M["p50"] = ((c > s50) & (s50 > s50.shift(10)) & liq).sum(axis=1) / nliq * 100     # medium-term uptrend
    M["a50"] = ((c > s50) & liq).sum(axis=1) / nliq * 100
    M["a200"] = ((c > s200) & liq).sum(axis=1) / nliq * 100
    hi = h.shift(1).rolling(250, min_periods=120).max()
    lo = l.shift(1).rolling(250, min_periods=120).min()
    M["nh"] = ((h > hi) & liq).sum(axis=1) / nliq * 100
    M["nl"] = ((l < lo) & liq).sum(axis=1) / nliq * 100
    M["net_hl"] = (M["nh"] - M["nl"]).rolling(5).mean()

    # leaders holding: top-RS stocks (IBD-style weighted return, top 10%) still above their 21-day line
    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    rs = w.where(c.shift(63).notna() & liq).rank(axis=1, pct=True)
    lead = rs >= 0.9
    M["lead"] = ((c > e21) & lead).sum(axis=1) / lead.sum(axis=1).replace(0, np.nan) * 100

    # breakouts: close above the 20-day high on 1.5x volume, above the 50-day line
    bo = (c > h.shift(1).rolling(20, min_periods=15).max()) & (v >= v50 * 1.5) & (chg > 0) & (c > e50) & liq
    C, L, B = c.to_numpy(float), l.to_numpy(float), bo.to_numpy(bool)
    n, m = C.shape
    res = np.zeros((n, m), np.int8)          # 1 worked, -1 failed, 0 open (resolved within 5 sessions)
    for i in range(n - 1):
        js = np.where(B[i])[0]
        if not len(js):
            continue
        end = min(n, i + 6)
        for j in js:
            c0, l0 = C[i, j], L[i, j]
            for k in range(i + 1, end):
                ck = C[k, j]
                if np.isnan(ck):
                    continue
                if ck < l0:
                    res[i, j] = -1
                    break
                if ck >= c0 * 1.05:
                    res[i, j] = 1
                    break
    resd = pd.DataFrame(res, index=c.index, columns=c.columns)
    worked = (resd == 1).sum(axis=1)
    failed = (resd == -1).sum(axis=1)
    # at day t, breakouts from t-15..t-5 (all resolved by t)
    W15 = worked.shift(5).rolling(11, min_periods=5).sum()
    F15 = failed.shift(5).rolling(11, min_periods=5).sum()
    M["bo_n"] = bo.sum(axis=1).shift(5).rolling(11, min_periods=5).sum()
    M["bo_work"] = W15 / M["bo_n"].replace(0, np.nan) * 100
    M["bo_fail"] = F15 / M["bo_n"].replace(0, np.nan) * 100
    M["bo_week"] = bo.sum(axis=1).rolling(5).sum()

    # follow-through: big up days 3-10 sessions ago, % that closed higher 3 sessions later
    ft = (c.shift(-3) > c)
    big = up4
    ok = (ft & big).sum(axis=1).shift(3)       # known at t for events at t-3
    tot = big.sum(axis=1).shift(3)
    M["follow"] = ok.rolling(8, min_periods=4).sum() / tot.rolling(8, min_periods=4).sum().replace(0, np.nan) * 100

    # episodic pivots: gap up 4%+, close up 6%+, volume 3x; still holding = above that day's low
    ep = (o >= c.shift(1) * 1.04) & (chg >= 6) & (v >= v50 * 3) & liq
    M["ep10"] = ep.astype(int).rolling(10).sum().sum(axis=1)
    hold = np.zeros(n)
    EP = ep.to_numpy(bool)
    for t in range(n):
        a = max(0, t - 9)
        rows, cols = np.where(EP[a:t + 1])
        hold[t] = sum(1 for r_, j in zip(rows, cols) if C[t, j] >= L[a + r_, j])
    M["ep_hold"] = hold

    # our market line: median daily move of liquid stocks, compounded; distribution days on it
    real = chg.where(liq & (chg.abs() < 19.9))             # skip split/bonus days (raw NSE prices are not adjusted)
    med = real.mean(axis=1).fillna(0)                      # equal-weight average move of liquid stocks
    M["mkt"] = 100 * (1 + med / 100).cumprod()
    tv = val.where(liq).sum(axis=1)
    dd = (med <= -0.2) & (tv > tv.shift(1))
    M["dist"] = dd.astype(int).rolling(25).sum()
    me10, me21 = M["mkt"].ewm(span=10, adjust=False).mean(), M["mkt"].ewm(span=21, adjust=False).mean()
    M["mtrend"] = ((M["mkt"] > me10).astype(int) + (M["mkt"] > me21).astype(int) + (me21 > me21.shift(5)).astype(int))
    M["nliq"] = nliq
    M["ep_pct"] = M["ep_hold"] / nliq * 100
    return M, {"bo": bo, "liq": liq, "e10": e10, "e21": e21, "chg": chg}


def lin(x, a, b):
    """0 at a, 1 at b (clipped)."""
    return np.clip((x - a) / (b - a), 0, 1)


# Only the checks that predicted breakout results in our 2-year test; thresholds = 20th..80th percentile of history.
WEIGHTS = {"trend": 20, "bo": 20, "follow": 15, "short": 15, "ep": 10, "lead": 10, "a50": 10}
CHECK_NAMES = {"trend": "Market trend", "bo": "Breakouts working", "follow": "Follow-through", "short": "Stocks in a short-term uptrend",
               "ep": "Gap-ups still holding", "lead": "Leaders holding up", "a50": "Stocks above the 50-day average"}


def score(M):
    parts = {
        "trend": M["mtrend"] / 3,
        "bo": lin(M["bo_work"], 21, 31),
        "follow": lin(M["follow"], 37, 53),
        "short": lin(M["p20"], 23.5, 50),
        "ep": lin(M["ep_pct"], 0.76, 2.33),
        "lead": lin(M["lead"], 62, 86),
        "a50": lin(M["a50"], 31, 61),
    }
    S = sum(parts[k].fillna(0.5) * w for k, w in WEIGHTS.items())
    return S.clip(0, 100), parts


LADDER = [(70, 100, "Full size", "Strong market: normal size, let winners run."),
          (55, 75, "Most of your size", "Healthy: trade normally, a little more careful."),
          (40, 50, "Half size", "Mixed: half size, only the cleanest setups in the strongest groups."),
          (25, 25, "Quarter size", "Weak: very small and very selective, book profits fast."),
          (0, 0, "Cash", "Very weak: no new trades. Protect capital, look for reversal setups.")]


def ladder(s):
    for lo, pct, lab, txt in LADDER:
        if s >= lo:
            return pct, lab, txt
    return 0, "Cash", LADDER[-1][3]


# ======================================================================================
# Exposure ladder, built from what held up in our test (Feb 2024 - Nov 2026, ~10,900 breakouts,
# checked separately on the older and newer halves). Two questions decide it:
#   Q1  Are fresh catalyst stocks holding?  -> gap-ups of the last 10 sessions still above their gap-day low,
#                                              as % of liquid stocks (3-day average). Strong if above 1.29% (history median).
#   Q2  Have recent breakouts been shaken out? -> average R of breakout trades that closed in the last 20 sessions
#                                              (3-day average). A losing stretch (<= 0) came BEFORE better breakouts.
EP_MID, EP_LOW = 1.29, 0.90

LEVELS = {
    100: ("Full size", "Breakout odds better than usual in our 2-year test: recent breakouts have been shaken out and fresh gap-ups are holding.",
          "Book half at 2R and move the stop to your buy price; trail the rest on the 21-day line."),
    50: ("Half size", "Mixed: in our history breakouts here were close to break-even. Only your cleanest A+ setups.",
         "Book half at 2R; trail the rest on the 10-day line (faster)."),
    25: ("Quarter size", "Weak: breakouts are failing and few fresh catalysts are holding. Breakouts lost money here.",
         "Avoid new trades. If you must, very small, book half at 2R and trail on the 10-day line."),
    0: ("Cash", "Very weak: breakouts failing and almost no gap-ups holding. This was the worst place to buy breakouts.",
        "No new trades. Protect open profits; exit anything that closes under its 10-day line."),
}
# result of the test, per level (average R per breakout trade with the level's rule, and days at that level)
TESTED = {"period": "Feb 2024 to Nov 2026", "trades": 9731,
          "rows": [[100, "Full size", 0.19, 0.10, 0.30, 39, 188], [50, "Half size", -0.05, -0.04, -0.05, 33, 341],
                   [25, "Quarter size", -0.24, -0.33, -0.16, 32, 87], [0, "Cash", -0.25, -0.28, -0.22, 27, 124]]}


def level_of(ec, ep):
    if ec is None or ep is None or np.isnan(ec) or np.isnan(ep):
        return 50
    if ec <= 0 and ep > EP_MID:
        return 100
    if ep > EP_MID or ec > 0:
        return 50
    return 25 if ep >= EP_LOW else 0


def _breakout_trades(c, o, h, l, v, liq, start):
    """Breakouts from day index `start` on, each followed with stop = breakout-day low and a 21-day-line trail.
    Returns rows (entry index, exit index, R, symbol)."""
    chg = (c / c.shift(1) - 1) * 100
    v50 = v.shift(1).rolling(50, min_periods=30).mean()
    e21 = c.ewm(span=21, adjust=False, min_periods=21).mean()
    e50 = c.ewm(span=50, adjust=False, min_periods=50).mean()
    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    rs = w.where(c.shift(63).notna() & liq).rank(axis=1, pct=True) * 99
    bo = (c > h.shift(1).rolling(20, min_periods=15).max()) & (v >= v50 * 1.5) & (chg > 0) & (c > e50) & liq & (rs >= 70)
    C, O, L, E = (x.to_numpy(float) for x in (c, o, l, e21))
    B = bo.to_numpy(bool)
    n = len(c)
    out = []
    for i in range(max(start, 1), n - 1):
        for j in np.where(B[i])[0]:
            en, st = C[i, j], L[i, j]
            if not (0.02 <= (en - st) / en <= 0.10):
                continue
            R = en - st
            res = None
            for k in range(i + 1, min(n, i + 41)):
                if np.isnan(C[k, j]):
                    continue
                if L[k, j] <= st:
                    res = ((min(O[k, j], st) - en) / R, k)
                    break
                if C[k, j] < E[k, j]:
                    res = ((C[k, j] - en) / R, k)
                    break
            if res is None and i + 40 < n:
                res = ((C[i + 40, j] - en) / R, i + 40)
            if res:
                out.append((i, res[1], res[0], c.columns[j]))
    return out, bo


def build(bhav, D, out, idx=None):
    P = _panels(bhav)
    c, o, h, l, v = (P[k] for k in ("close", "open", "high", "low", "vol"))
    M, X = _metrics(c, o, h, l, v, P["val_cr"])
    liq = X["liq"]
    dates = list(c.index)
    n = len(dates)
    T = n - 1
    trades, bo = _breakout_trades(c, o, h, l, v, liq, max(0, n - 200))
    tr = pd.DataFrame(trades, columns=["i", "k", "R", "s"])
    byk = tr.groupby("k")["R"].agg(["sum", "count"]).reindex(range(n), fill_value=0)
    rsum, rcnt = byk["sum"].rolling(20).sum(), byk["count"].rolling(20).sum()
    ec_raw = (rsum / rcnt.replace(0, np.nan))
    ec3 = ec_raw.rolling(3, min_periods=1).mean()
    ep3 = M["ep_pct"].rolling(3, min_periods=1).mean().reset_index(drop=True)
    lv = [level_of(ec3.iloc[t], ep3.iloc[t]) if t >= n - 140 else None for t in range(n)]

    # if the market stays flat tomorrow: gap-ups older than 9 sessions drop out, no new ones; trades closed 20 sessions ago drop out
    tl = lv[T]
    E = (o >= c.shift(1) * 1.04) & ((c / c.shift(1) - 1) * 100 >= 6) & (v >= v.shift(1).rolling(50, min_periods=30).mean() * 3) & liq
    Lw = l.to_numpy(float)
    Cn = c.to_numpy(float)
    EPv = E.to_numpy(bool)
    hold_t1 = 0
    a = T - 8
    rows, cols = np.where(EPv[a:T + 1])
    hold_t1 = sum(1 for r_, j in zip(rows, cols) if Cn[T, j] >= Lw[a + r_, j])
    ep_t1 = hold_t1 / M["nliq"].iloc[T] * 100
    ep_f = (ep3.iloc[T - 1] + ep3.iloc[T] * 0 + M["ep_pct"].iloc[T] + ep_t1) / 3 if T >= 2 else ep_t1
    ep_f = (M["ep_pct"].iloc[T - 1] + M["ep_pct"].iloc[T] + ep_t1) / 3
    s1 = byk["sum"].iloc[T - 18:T + 1].sum()
    c1 = byk["count"].iloc[T - 18:T + 1].sum()
    ec_t1 = s1 / c1 if c1 else np.nan
    ec_f = np.nanmean([ec_raw.iloc[T - 1], ec_raw.iloc[T], ec_t1])
    flat = level_of(ec_f, ep_f)

    run = 1
    for t in range(T - 1, 0, -1):
        if lv[t] == tl:
            run += 1
        else:
            break

    # names behind Q1 (gap-ups still holding) and Q2 (recent closed breakouts)
    eps = []
    a = T - 9
    rows, cols = np.where(EPv[a:T + 1])
    prof = ((D.get("sc") or {}).get("profiles")) or {}
    for r_, j in zip(rows, cols):
        s = c.columns[j]
        t0 = a + r_
        hold = Cn[T, j] >= Lw[t0, j]
        eps.append({"s": s, "d": str(dates[t0])[:10], "gap": round(float((P["open"].iloc[t0, j] / Cn[t0 - 1, j] - 1) * 100), 1),
                    "day": round(float((Cn[t0, j] / Cn[t0 - 1, j] - 1) * 100), 1), "now": round(float((Cn[T, j] / Cn[t0, j] - 1) * 100), 1),
                    "hold": bool(hold), "rs": (prof.get(s) or {}).get("rs"), "g": (prof.get(s) or {}).get("group") or ""})
    eps.sort(key=lambda z: (not z["hold"], z["d"]), reverse=False)
    eps.sort(key=lambda z: (z["hold"], z["d"]), reverse=True)
    recent = tr[(tr["k"] > T - 20) & (tr["k"] <= T)]
    q2 = {"n": int(len(recent)), "avg": round(float(recent["R"].mean()), 2) if len(recent) else None,
          "win": round(float((recent["R"] > 0).mean() * 100)) if len(recent) else None}

    f = lambda x, k=1: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)
    last = M.iloc[T]
    vit = {"bo_work": f(last["bo_work"], 0), "bo_fail": f(last["bo_fail"], 0), "bo_week": int(last["bo_week"]),
           "follow": f(last["follow"], 0), "up10": int(last["up10"]), "dn10": int(last["dn10"]), "br5": f(last["br5"], 1),
           "p20": f(last["p20"], 0), "p50": f(last["p50"], 0), "a50": f(last["a50"], 0), "lead": f(last["lead"], 0),
           "dist": int(last["dist"]), "ep10": int(last["ep10"]), "ep_hold": int(last["ep_hold"]), "nh": f(last["nh"], 1), "nl": f(last["nl"], 1),
           "mtrend": int(last["mtrend"]), "nliq": int(last["nliq"])}
    hist = []
    for t in range(max(0, T - 59), T + 1):
        hist.append({"d": str(dates[t])[:10], "lv": lv[t], "ec": f(ec3.iloc[t], 2), "ep": f(ep3.iloc[t], 2),
                     "up": int(M["up4"].iloc[t]), "dn": int(M["dn4"].iloc[t])})
    lab, why, rule = LEVELS[tl]
    data = {"asof": str(dates[T])[:10], "level": tl, "label": lab, "why": why, "rule": rule, "run": run,
            "flat": flat, "flat_label": LEVELS[flat][0],
            "q1": {"ep": f(ep3.iloc[T], 2), "mid": EP_MID, "low": EP_LOW, "hold": int(last["ep_hold"]), "n10": int(last["ep10"]), "names": eps[:40]},
            "q2": dict(q2, ec=f(ec3.iloc[T], 2)),
            "vital": vit, "hist": hist, "levels": {str(k): list(v) for k, v in LEVELS.items()}, "tested": TESTED}
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "regime.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    return data


CLASSIC = {100: "Healthy", 50: "Mixed", 0: "Weak"}


def finalize(d, classic_level, read, out):
    """Combine the classic market condition (breadth mood, as the books read it) with our tested breakout odds.
    When they disagree we take the smaller one: start small and add size only as your own new trades work."""
    fin = min(d["level"], classic_level)
    agree = d["level"] == classic_level
    d["classic"] = classic_level
    d["classic_label"] = CLASSIC.get(classic_level, "Mixed")
    d["read"] = read
    d["final"] = fin
    d["final_label"] = LEVELS[fin][0] if fin in LEVELS else "Half size"
    if agree:
        d["final_why"] = LEVELS[fin][1]
    elif d["level"] > classic_level:
        d["final_why"] = ("The market itself is " + d["classic_label"].lower() + " (classic breadth), but our test says breakout odds are "
                          "better than usual. They disagree, so take the smaller size: start small, and add only if your own new trades work.")
    else:
        d["final_why"] = ("Breadth looks " + d["classic_label"].lower() + ", but breakouts are not getting follow-through in our test. "
                          "They disagree, so take the smaller size.")
    d["final_rule"] = LEVELS[fin][2] if fin in LEVELS else LEVELS[50][2]
    with open(os.path.join(out, "data", "regime.json"), "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    return d
