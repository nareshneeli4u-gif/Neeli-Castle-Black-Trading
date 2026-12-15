"""Accumulation footprints: signs that big money is quietly buying, and warning signs of operator games.

We cannot see who buys. We can see what big buying leaves behind:
  - more volume on up days than on down days        (Up/Down volume)
  - closes near the day's high on volume             (CMF, Chaikin money flow)
  - volume flowing in on balance                     (OBV % over 20 days)
  - shares taken into demat, not churned intraday    (NSE delivery %; our extra)
  - price kept in a calm, tight range while this happens
Gate (as in common accumulation scanners): liquid, RS 70+, within 25% of the 52-week high, 30%+ off the
52-week low, not up more than 60% in 3 months, last month between -8% and +12%, industry group strong.
Score = 7 signals. Confirmed = Up/Down volume, CMF, OBV and a tight 20-day range all pass.
History: the same rules every 5th session for two years, with the 20-day result, so we know if it helps.
Operator warnings: huge volume with low delivery, circuit-style runs, delivery falling while price flies.
"""
import json
import os

import numpy as np
import pandas as pd

from . import analyze

GATE = {"rs": 70, "h52": 75, "off_l52": 30, "max3m": 60, "m1_lo": -8, "m1_hi": 12, "grp": 70}
CONF = {"updn": 1.3, "cmf": 0.05, "obv": 10, "rng": 12}


def _grp_pct(rs, groups):
    """Each industry group's average RS, as a percentile among groups (3+ stocks), mapped back to stocks."""
    g = pd.Series(groups)
    out = pd.DataFrame(np.nan, index=rs.index, columns=rs.columns)
    labs = g.reindex(rs.columns)
    big = labs.value_counts()
    big = big[big >= 3].index
    means = pd.DataFrame({k: rs.loc[:, labs[labs == k].index].mean(axis=1) for k in big})
    pct = means.rank(axis=1, pct=True) * 100
    for k in big:
        cols = labs[labs == k].index
        out.loc[:, cols] = np.repeat(pct[k].to_numpy()[:, None], len(cols), axis=1)
    return out


def build(bhav, D, out):
    prof = ((D.get("sc") or {}).get("profiles")) or {}
    syms = sorted(s for s in prof if not analyze.is_etf(s))
    P = analyze.build_panels(bhav[bhav["symbol"].isin(syms)])
    syms = [s for s in syms if s in P["close"].columns]
    c, h, l, o, v = (P[k][syms] for k in ("close", "high", "low", "open", "vol"))
    dl = P["deliv"][syms] if "deliv" in P else pd.DataFrame(np.nan, index=c.index, columns=syms)
    val = P["val_cr"][syms] if "val_cr" in P else c * v / 1e7

    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    rs = (w.where(c.shift(63).notna()).rank(axis=1, pct=True) * 99)
    groups = {s: (prof[s].get("group") or "") for s in syms}
    gp = _grp_pct(rs, groups)
    hi52, lo52 = h.rolling(250, min_periods=120).max(), l.rolling(250, min_periods=120).min()
    v50 = v.shift(1).rolling(50, min_periods=30).mean()
    turn = val.rolling(20, min_periods=15).mean()
    up = c > c.shift(1)
    dn = c < c.shift(1)
    updn = (v.where(up, 0).rolling(20).sum() / v.where(dn, 0).rolling(20).sum().replace(0, np.nan))
    mfm = ((c - l) - (h - c)) / (h - l).replace(0, np.nan)
    cmf = (mfm.fillna(0) * v).rolling(20).sum() / v.rolling(20).sum()
    obv_step = np.sign(c.diff()).fillna(0) * v
    obvp = obv_step.rolling(20).sum() / v.rolling(20).sum() * 100
    rng20 = (h.rolling(20).max() / l.rolling(20).min() - 1) * 100
    hi20 = h.rolling(20).max()
    d20 = dl.rolling(20, min_periods=10).mean()
    d60p = dl.shift(20).rolling(60, min_periods=30).mean()
    dup = dl.where(up).rolling(20, min_periods=5).mean()
    ddn = dl.where(dn).rolling(20, min_periods=5).mean()
    foot = ((v > v50 * 2) & up & ((c - l) >= (h - l) * 0.5) & ((dl >= d60p) | dl.isna())).rolling(20).sum() > 0
    m1, m3 = r(21) * 100, r(63) * 100

    gate = ((turn >= 5) & (rs >= GATE["rs"]) & (c >= hi52 * GATE["h52"] / 100) & (c >= lo52 * (1 + GATE["off_l52"] / 100))
            & (m3 <= GATE["max3m"]) & (m1 >= GATE["m1_lo"]) & (m1 <= GATE["m1_hi"]) & (gp >= GATE["grp"]))
    sig = {
        "nh": c >= hi52 * 0.90,                      # near the 52-week high
        "offl": c >= lo52 * 1.5,                     # well off the 52-week low
        "up3": m3 > 0, "up9": r(189) > 0,            # 3 and 9 months up
        "grp": gp >= 80,                             # strong industry group
        "foot": foot,                                # a big-volume up day with real delivery in 20 days
        "dlv": d20 >= d60p * 1.10,                   # delivery rising: more shares going home
    }
    score = sum(s_.astype(int) for s_ in sig.values())
    conf = (updn >= CONF["updn"]) & (cmf >= CONF["cmf"]) & (obvp >= CONF["obv"]) & (rng20 <= CONF["rng"])

    T = len(c) - 1
    rows = []
    for s in syms:
        if not gate[s].iloc[T]:
            continue
        C = float(c[s].iloc[T])
        setup = ("Demand day" if v[s].iloc[T] >= v50[s].iloc[T] * 1.5 and up[s].iloc[T] and (C - l[s].iloc[T]) >= (h[s].iloc[T] - l[s].iloc[T]) * 0.5 else
                 "Near pivot" if C >= hi20[s].iloc[T] * 0.97 else
                 "Quiet dip" if C >= hi20[s].iloc[T] * 0.90 and v[s].iloc[T - 4:T + 1].mean() <= v50[s].iloc[T] * 0.8 else "Building")
        f = lambda z, k=1: None if pd.isna(z) else round(float(z), k)
        p = prof.get(s, {})
        rows.append({"s": s, "c": f(C, 2), "chg": p.get("chg"), "vx": f(v[s].iloc[T] / v50[s].iloc[T], 2), "rs": p.get("rs"),
                     "h52": f(C / hi52[s].iloc[T] * 100), "m1": f(m1[s].iloc[T]), "m3": f(m3[s].iloc[T]), "gp": f(gp[s].iloc[T], 0),
                     "g": p.get("group") or "", "score": int(score[s].iloc[T]), "sig": {k: bool(x[s].iloc[T]) for k, x in sig.items()},
                     "updn": f(updn[s].iloc[T], 2), "cmf": f(cmf[s].iloc[T], 2), "obv": f(obvp[s].iloc[T]), "rng": f(rng20[s].iloc[T]),
                     "d20": f(d20[s].iloc[T], 0), "d60": f(d60p[s].iloc[T], 0), "dup": f(dup[s].iloc[T], 0), "ddn": f(ddn[s].iloc[T], 0),
                     "conf": bool(conf[s].iloc[T]), "setup": setup, "pv": f(hi20[s].iloc[T], 2), "st2": bool(p.get("stage2"))})
    rows.sort(key=lambda z: (-(z["conf"]), -z["score"], -(z["rs"] or 0)))

    # ---- operator warning signs (any liquid stock, last 20 sessions)
    dav = dl.shift(1).rolling(20, min_periods=10).mean()
    churn = ((v > v50 * 4) & (dl < dav * 0.6)).iloc[-20:].sum()
    chg = (c / c.shift(1) - 1) * 100
    band = lambda a, b: (chg >= a) & (chg <= b)
    circ = (((band(4.85, 5.05) | band(9.8, 10.05) | band(19.8, 20.05)) & (c >= h * 0.998))
            | ((band(-5.05, -4.85) | band(-10.05, -9.8) | band(-20.05, -19.8)) & (c <= l * 1.002))).iloc[-20:].sum()
    run = m1.iloc[T] >= 40
    dfall = d20.iloc[T] < d60p.iloc[T] * 0.8
    flags = []
    for s in syms:
        why = []
        if churn[s] >= 2:
            why.append(f"{int(churn[s])} days of 4×+ volume with low delivery: traders churning, not investors holding")
        if circ[s] >= 3:
            why.append(f"{int(circ[s])} circuit-limit closes in 20 days: price set by a few hands")
        if run[s] and dfall[s]:
            why.append(f"Up {m1[s].iloc[T]:.0f}% in a month while delivery fell to {d20[s].iloc[T]:.0f}% (was {d60p[s].iloc[T]:.0f}%)")
        if prof.get(s, {}).get("ser") in ("BE", "SM", "ST") and why:
            why.append("Trade-to-trade / SME series: thin and easy to move")
        if why:
            p = prof.get(s, {})
            flags.append({"s": s, "why": why, "m1": round(float(m1[s].iloc[T]), 1) if pd.notna(m1[s].iloc[T]) else None, "rs": p.get("rs"),
                          "size": p.get("size") or "", "n": len(why)})
    flags.sort(key=lambda z: (-z["n"], -(z["m1"] or 0)))

    # ---- history: does it help? every 5th session, 20-session result vs all liquid stocks
    fwd = (c.shift(-20) / c - 1) * 100
    first = max(260, T - 500)
    buckets = {"all": [], "gate": [], "score6": [], "conf": [], "best": []}
    for t in range(first, T - 20 + 1, 5):
        liq = turn.iloc[t] >= 5
        f_ = fwd.iloc[t]
        g_ = gate.iloc[t] & liq
        buckets["all"] += f_[liq].dropna().tolist()
        buckets["gate"] += f_[g_].dropna().tolist()
        buckets["score6"] += f_[g_ & (score.iloc[t] >= 6)].dropna().tolist()
        buckets["conf"] += f_[g_ & conf.iloc[t]].dropna().tolist()
        buckets["best"] += f_[g_ & conf.iloc[t] & (score.iloc[t] >= 6)].dropna().tolist()
    hist = {}
    for k, a in buckets.items():
        a = np.array(a)
        hist[k] = None if not len(a) else {"n": int(len(a)), "avg": round(float(a.mean()), 2), "med": round(float(np.median(a)), 2),
                                            "win": round(float((a > 0).mean() * 100)), "big": round(float((a >= 10).mean() * 100)),
                                            "bad": round(float((a <= -8).mean() * 100))}

    data = {"asof": str(c.index[T])[:10], "gate": GATE, "conf": CONF, "rows": rows, "flags": flags[:60], "hist": hist,
            "hist_from": str(c.index[first])[:10], "hist_to": str(c.index[T - 20])[:10],
            "passed": len(rows), "n_conf": sum(r_["conf"] for r_ in rows)}
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "accum.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    return data
