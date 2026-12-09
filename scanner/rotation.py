"""Group strength and rotation, for any way of grouping stocks (sectors, industry groups, themes).

For every group and every one of the last ~60 sessions it works out:
  median 1M and 3M return, % of stocks above the 50-day average, % within 10% of the 52-week high, median RS.
The five are ranked against the other groups and averaged into a score (100 = strongest); the rank on each day
gives "#48 -> #14" style climbers and fallers.
The rotation quadrant compares the group's equal-weight index with the whole market (like an RRG chart):
  RS-ratio  > 100: beating the market lately        RS-momentum > 100: getting stronger
"""
import numpy as np
import pandas as pd

K = 62                         # sessions of history kept per group
BACK = {"1D": 1, "1W": 5, "3W": 15, "6W": 30}


def r1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, d)


def rsi14(cf):
    d = cf.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def stock_panels(cf, hf=None, lf=None, vf=None):
    """Per-stock daily panels used by every level (computed once)."""
    r21 = cf / cf.shift(21) - 1
    r63 = cf / cf.shift(63) - 1
    a50 = (cf > cf.rolling(50, min_periods=40).mean()).astype(float).where(cf.notna())
    hi = cf.rolling(252, min_periods=120).max()
    nh = (cf >= hi * 0.9).astype(float).where(hi.notna())
    def ret(n):
        return cf / cf.shift(n) - 1
    comp = 0.4 * ret(63) + 0.2 * ret(126).fillna(ret(63)) + 0.2 * ret(189).fillna(ret(126)).fillna(ret(63)) + 0.2 * ret(252).fillna(ret(189)).fillna(ret(126)).fillna(ret(63))
    rs = comp.rank(axis=1, pct=True) * 99
    lr = np.log(cf / cf.shift(1)).clip(-0.2, 0.2)
    k = min(K, len(cf))
    extra = {}
    a20 = (cf > cf.ewm(span=20, adjust=False).mean()).astype(float).where(cf.notna())
    extra["a20"] = a20.iloc[-k:]
    extra["rsi"] = rsi14(cf).iloc[-k:]
    if hf is not None and lf is not None and vf is not None:
        rng = (hf - lf).replace(0, np.nan)
        mfv = (((cf - lf) - (hf - cf)) / rng).fillna(0) * vf
        cmf = mfv.rolling(20, min_periods=10).sum() / vf.rolling(20, min_periods=10).sum().replace(0, np.nan)
        extra["cmf"] = cmf.iloc[-k:]
    return {**extra, "r21": r21.iloc[-k:], "r63": r63.iloc[-k:], "a50": a50.iloc[-k:], "nh": nh.iloc[-k:], "rs": rs.iloc[-k:],
            "lr": lr.iloc[-160:], "mkt": lr.iloc[-160:].mean(axis=1)}


def _agg(L, X, how):
    m = L.merge(X.T, left_on="sym", right_index=True, how="inner")
    g = m.drop(columns="sym").groupby("group")
    return g.median() if how == "median" else g.mean()


def level(members, SP, dates):
    """members: {group: [symbols]}. Returns a list of group dicts, strongest first."""
    pairs = [(g, s) for g, ss in members.items() for s in ss]
    if not pairs:
        return []
    L = pd.DataFrame(pairs, columns=["group", "sym"])
    n = L.groupby("group").size()
    met = {
        "r21": _agg(L, SP["r21"], "median") * 100, "r63": _agg(L, SP["r63"], "median") * 100,
        "p50": _agg(L, SP["a50"], "mean") * 100, "nh": _agg(L, SP["nh"], "mean") * 100, "rs": _agg(L, SP["rs"], "median"),
    }
    score = sum(m.rank(axis=0, pct=True) for m in met.values()) / len(met) * 100       # groups x days
    side = {"a20": _agg(L, SP["a20"], "mean") * 100, "rsi": _agg(L, SP["rsi"], "median")}
    if "cmf" in SP:
        side["cmf"] = _agg(L, SP["cmf"], "mean")
    rank = score.rank(axis=0, ascending=False, method="first")
    k = score.shape[1]
    # rotation (RRG-style) from the groups' equal-weight daily returns vs the whole market
    glr = _agg(L, SP["lr"], "mean").T                                                   # days x groups
    rel = np.exp(glr.sub(SP["mkt"], axis=0).fillna(0).cumsum())
    ratio = 100 * rel / rel.rolling(63, min_periods=40).mean()
    mom = 100 * ratio / ratio.shift(10)
    relw = rel.iloc[::-1].iloc[::5].iloc[::-1]                                          # one point per week, ending today
    ratiow = 100 * relw / relw.rolling(10, min_periods=8).mean()
    momw = 100 * ratiow / ratiow.shift(2)
    out = []
    for g in score.index:
        sc = score.loc[g]
        if pd.isna(sc.iloc[-1]):
            continue
        rk = rank.loc[g]
        rr, mm = ratio[g].iloc[-1], mom[g].iloc[-1]
        q = None
        if pd.notna(rr) and pd.notna(mm):
            q = "leading" if rr >= 100 and mm >= 100 else "weakening" if rr >= 100 else "improving" if mm >= 100 else "lagging"
        p50 = met["p50"].loc[g]
        d5 = p50.iloc[-1] - p50.iloc[-6] if k > 6 else 0
        steam = "Gaining" if d5 >= 5 else "Fading" if d5 <= -5 else "Holding"
        out.append({
            "name": g, "n": int(n[g]), "score": int(round(sc.iloc[-1])), "rank": int(rk.iloc[-1]),
            "was": {p: (int(rk.iloc[-1 - b]) if k > b and pd.notna(rk.iloc[-1 - b]) else None) for p, b in BACK.items()},
            "hist": [int(x) if pd.notna(x) else None for x in rk.iloc[::-1][::5][:12][::-1]],
            "q": q, "ratio": r1(rr), "mom": r1(mm),
            "trail": [[r1(ratio[g].iloc[t], 2), r1(mom[g].iloc[t], 2)] for t in range(len(ratio) - 36, len(ratio), 5)],
            "trailw": [[r1(ratiow[g].iloc[t], 2), r1(momw[g].iloc[t], 2)] for t in range(max(0, len(ratiow) - 8), len(ratiow))],
            "qw": _quad(ratiow[g].iloc[-1], momw[g].iloc[-1]),
            "r21": r1(met["r21"].loc[g].iloc[-1]), "r63": r1(met["r63"].loc[g].iloc[-1]),
            "p50": r1(p50.iloc[-1], 0), "p50d": r1(d5, 0),
            "nh": r1(met["nh"].loc[g].iloc[-1], 0), "nhd": r1(met["nh"].loc[g].iloc[-1] - met["nh"].loc[g].iloc[-6], 0) if k > 6 else None,
            "rs": r1(met["rs"].loc[g].iloc[-1], 0), "steam": steam,
            "a20": r1(side["a20"].loc[g].iloc[-1], 0), "rsi14": r1(side["rsi"].loc[g].iloc[-1], 0),
            **_money(side, g, k),
        })
    out.sort(key=lambda d: d["rank"])
    return out


def _quad(rr, mm):
    if pd.isna(rr) or pd.isna(mm):
        return None
    return "leading" if rr >= 100 and mm >= 100 else "weakening" if rr >= 100 else "improving" if mm >= 100 else "lagging"


def _money(side, g, k):
    """Chaikin money flow (20 days) of the group: are big players accumulating or distributing?"""
    if "cmf" not in side or g not in side["cmf"].index:
        return {"cmf": None, "money": None}
    cm = side["cmf"].loc[g]
    now, ago = cm.iloc[-1], cm.iloc[-6] if k > 6 else cm.iloc[0]
    if pd.isna(now):
        return {"cmf": None, "money": None}
    if now >= 0.05 and now >= ago:
        m = "Accumulating"
    elif now < -0.05 and now <= ago:
        m = "Distributing"
    elif now > ago + 0.02:
        m = "Improving"
    else:
        m = "Neutral"
    return {"cmf": r1(now, 3), "money": m}


def heat(d):
    bonus = {"leading": 20, "improving": 12, "weakening": -5, "lagging": -30}.get(d["q"], -10)
    return d["score"] + bonus + (d["p50d"] or 0) * 0.5


def pick_focus(rows, k):
    ok = [d for d in rows if d["q"] in ("leading", "improving") or (d["q"] == "weakening" and d["score"] >= 85)]
    return [d["name"] for d in sorted(ok, key=lambda d: -heat(d))[:k]]
