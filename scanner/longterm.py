"""
Positional (weekly candles) and Investment (monthly candles) lists.

Positional  holding weeks to a few months. Weekly Stage 2: price above a rising 30-week average with the
            10-week above it. Setups: weekly breakout on volume, tight weekly base near the high,
            3 weeks tight, pullback to the 10-week line.
Investment  holding months to years. Price above the 10 and 20-month averages, the 20-month rising, close to the
            highest price of the last ~4 years. Setups: multi-year breakout, long base near the high,
            steady compounder, pullback to the 10-month line.
"""
import math

import numpy as np
import pandas as pd

from . import settings as S


def r1(x, d=1):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), d)


def _resample(P, syms, rule):
    o, h, l, c, v = (P[k][syms] for k in ("open", "high", "low", "close", "vol"))
    try:
        g = lambda df: df.resample(rule)
        out = {"o": g(o).first(), "h": g(h).max(), "l": g(l).min(), "c": g(c).last(), "v": g(v).sum(min_count=1)}
    except ValueError:   # older pandas spells month-end "M"
        rule = rule.replace("ME", "M")
        g = lambda df: df.resample(rule)
        out = {"o": g(o).first(), "h": g(h).max(), "l": g(l).min(), "c": g(c).last(), "v": g(v).sum(min_count=1)}
    days = c.notna().resample(rule).sum()
    keep = out["c"].notna().any(axis=1)
    return {k: x[keep] for k, x in out.items()}, days[keep]


def _r2(y):
    y = np.asarray(y, float)
    y = y[~np.isnan(y)]
    if len(y) < 8 or (y <= 0).any():
        return 0.0, 0.0
    y = np.log(y)
    x = np.arange(len(y), dtype=float)
    m, b = np.polyfit(x, y, 1)
    pred = m * x + b
    ss = ((y - y.mean()) ** 2).sum()
    return (1 - ((y - pred) ** 2).sum() / ss) if ss > 0 else 0.0, m


def _chart(W, sym, n, mas, pv, fmt):
    sl = lambda s: [r1(x, 2) for x in s[sym].iloc[-n:]]
    idx = W["c"].index[-n:]
    first = int(np.argmax(W["c"][sym].iloc[-n:].notna().values))
    return {"o": sl(W["o"]), "h": sl(W["h"]), "l": sl(W["l"]), "c": sl(W["c"]),
            "v": [int(x) if x == x else 0 for x in W["v"][sym].iloc[-n:]],
            "ma": [[lab, col, [r1(x, 2) for x in ser.iloc[-n:]]] for lab, col, ser in mas],
            "pv": r1(pv, 2), "dl": [idx[first].strftime(fmt), idx[-1].strftime(fmt)]}


def analyze_long(P, syms, M, names, top_secs):
    out = {"positional": [], "invest": [], "charts_w": {}, "charts_m": {}, "weeks": 0, "months": 0}
    W, wdays = _resample(P, syms, "W-FRI")
    Mo, _ = _resample(P, syms, "ME")
    out["weeks"], out["months"] = len(W["c"]), len(Mo["c"])
    sector = M["sector"]

    # ---------------- Positional (weekly)
    if len(W["c"]) >= 40:
        wc, wh, wl, wv = W["c"], W["h"], W["l"], W["v"]
        ma10, ma30 = wc.rolling(10, min_periods=8).mean(), wc.rolling(30, min_periods=24).mean()
        hi52, lo52 = wh.rolling(52, min_periods=30).max(), wl.rolling(52, min_periods=30).min()
        done = int(wdays.iloc[-1].max()) or 1
        pace = 5.0 / done                      # this week may be incomplete: scale its volume to a full week
        rows = []
        for s in syms:
            c_, h_, l_, v_ = wc[s].values, wh[s].values, wl[s].values, wv[s].values
            if np.isnan(c_[-30:]).any():
                continue
            cl, m10, m30 = c_[-1], ma10[s].iloc[-1], ma30[s].iloc[-1]
            if not (cl > m10 > m30 and m30 > ma30[s].iloc[-5] and cl >= 0.75 * hi52[s].iloc[-1] and cl >= 1.2 * lo52[s].iloc[-1]):
                continue
            rs = M.at[s, "rs"]
            if not (rs == rs and rs >= S.MIN_RS):
                continue
            piv = np.nanmax(h_[-27:-1])
            vavg = np.nanmean(v_[-11:-1])
            vnow = v_[-1] * pace / vavg if vavg > 0 else 0
            below = (1 - cl / piv) * 100
            rng3 = (np.nanmax(h_[-3:]) - np.nanmin(l_[-3:])) / cl * 100
            v3 = np.nanmean(v_[-4:-1]) / np.nanmean(v_[-14:-4]) if np.nanmean(v_[-14:-4]) > 0 else 1
            r2, _ = _r2(c_[-26:])
            tags, notes = [], []
            if cl > piv and c_[-2] <= piv * 1.01 and vnow >= 1.5:
                tags.append("wbreak"); notes.append(f"Weekly close above the 26-week high ₹{piv:,.2f} on {vnow:.1f}x normal weekly volume")
            if 0 <= below <= 8 and rng3 <= 10 and v3 <= 0.9:
                tags.append("wtight"); notes.append(f"{below:.1f}% under the 26-week high; last 3 weeks moved only {rng3:.1f}% on quieter volume")
            c3 = c_[-3:]
            if np.nanmax(c3) / np.nanmin(c3) - 1 <= 0.015 and cl >= hi52[s].iloc[-1] * 0.9:
                tags.append("w3t"); notes.append("3 weeks tight: the last three weekly closes within 1.5% of each other near the high")
            if "wbreak" not in tags and l_[-1] <= m10 * 1.02 and m10 * 0.995 <= cl <= m10 * 1.05 and c_[-1] / c_[-27] - 1 >= 0.25:
                tags.append("w10"); notes.append(f"Pulled back to the rising 10-week line (₹{m10:,.2f}) and held it")
            # weekly inside bar (DarvaX idea: a higher time frame coil). Uses finished weeks only:
            # if this week is not over yet, the inside week is last week and this week must still be inside the mother week.
            k = -1 if done >= 5 else -2
            ib = None
            if not np.isnan(h_[k - 1]) and h_[k] <= h_[k - 1] and l_[k] >= l_[k - 1] and cl >= hi52[s].iloc[-1] * 0.85:
                if k == -1 or (h_[-1] <= h_[k - 1] and l_[-1] >= l_[k - 1]):
                    ib = (h_[k], l_[k], h_[k - 1], l_[k - 1])
                    tags.append("wib"); notes.append(f"Weekly inside bar: the week stayed inside the previous week's range (₹{l_[k - 1]:,.2f}–₹{h_[k - 1]:,.2f}). Trigger above ₹{h_[k]:,.2f}")
            if not tags:
                continue
            entry = (h_[-1] if "wbreak" in tags or "w10" in tags else max(piv, h_[-1])) * 1.002
            if tags == ["wib"]:
                entry = ib[0] * 1.002                  # buy above the inside week's high
            stop_ib = ib[1] * 0.985 if tags == ["wib"] else None
            stop = stop_ib or min(np.nanmin(l_[-3:]), m10) * 0.985     # inside bar alone: stop under the inside week's low
            if stop >= entry:
                stop = np.nanmin(l_[-3:]) * 0.985
            risk = (entry - stop) / entry * 100
            score = (rs / 99 * 30 + (12 if sector[s] in top_secs else 0) + max(0, min(18, (15 - rng3) / 12 * 18))
                     + max(0, min(15, (20 - max(below, 0)) / 20 * 15)) + r2 * 15 + (10 if "wbreak" in tags else 5 if "wtight" in tags or "w3t" in tags or "wib" in tags else 0))
            rows.append({"sym": s, "name": names.get(s, ""), "sector": sector[s], "top": sector[s] in top_secs, "rs": int(rs),
                         "close": r1(cl, 2), "tags": tags, "notes": notes, "score": int(round(min(100, score))),
                         "w26": r1((cl / c_[-27] - 1) * 100), "w52hi": r1((cl / hi52[s].iloc[-1] - 1) * 100), "below": r1(below),
                         "rng3": r1(rng3), "r2": r1(r2, 2), "ma10": r1(m10, 2), "ma30": r1(m30, 2), "vnow": r1(vnow, 1), "ext": r1((cl / m10 - 1) * 100),
                         "plan": {"entry": r1(entry, 2), "stop": r1(stop, 2), "risk": r1(risk, 1), "t2": r1(entry + 2 * (entry - stop), 2),
                                  "t3": r1(entry + 3 * (entry - stop), 2), "wide": bool(risk > 15)}, "pivot": r1(piv, 2)})
        rows.sort(key=lambda d: ("wbreak" not in d["tags"], -d["score"]))
        out["positional"] = rows[: S.MAX_POSITIONAL]
        for d in out["positional"]:
            out["charts_w"][d["sym"]] = _chart(W, d["sym"], 60, [["10-week MA", "--e10", ma10[d["sym"]]], ["30-week MA", "--e50", ma30[d["sym"]]]],
                                               d["pivot"], "%b %y")

    # ---------------- Investment (monthly)
    if len(Mo["c"]) >= 24:
        mc, mh, ml, mv = Mo["c"], Mo["h"], Mo["l"], Mo["v"]
        m10, m20 = mc.rolling(10, min_periods=10).mean(), mc.rolling(20, min_periods=18).mean()
        rows = []
        for s in syms:
            c_, h_, l_, v_ = mc[s].values, mh[s].values, ml[s].values, mv[s].values
            valid = ~np.isnan(c_)
            if valid.sum() < 24 or np.isnan(c_[-1]):
                continue
            cl, a10, a20 = c_[-1], m10[s].iloc[-1], m20[s].iloc[-1]
            if not (a20 == a20 and cl > a10 > a20 and a20 > m20[s].iloc[-4]):
                continue
            hi = np.nanmax(h_)
            from_hi = (cl / hi - 1) * 100
            if from_hi < -20:
                continue
            last24 = c_[-24:] > m10[s].values[-24:]
            above = float(np.nanmean(last24))
            r2, slope = _r2(c_[-36:])
            cc = c_[valid]
            peak = np.maximum.accumulate(cc[-24:])
            mdd = float(np.min(cc[-24:] / peak - 1) * 100)
            yrs = min(3, (valid.sum() - 1) / 12)
            base = cc[-int(round(yrs * 12)) - 1]
            cagr = ((cl / base) ** (1 / yrs) - 1) * 100 if yrs >= 1 and base > 0 else None
            r12 = (cl / c_[-13] - 1) * 100 if not np.isnan(c_[-13]) else None
            tags, notes = [], []
            # a real base: an old high set 9+ months ago, the stock stayed under it for 6+ months, then broke it in the last 3 months
            if len(h_) >= 30:
                hist_h = h_[:-9]
                old_hi = np.nanmax(hist_h) if np.isfinite(hist_h).any() else np.nan
                capped = old_hi == old_hi and np.nanmax(h_[-9:-3]) <= old_hi * 1.02
                vr = np.nanmean(v_[-3:]) / np.nanmean(v_[-15:-3]) if np.nanmean(v_[-15:-3]) > 0 else 1
                if capped and cl > old_hi and vr >= 1.0:
                    tags.append("mbreak"); notes.append(f"Broke above its multi-year high ₹{old_hi:,.2f} after 6+ months under it, on {vr:.1f}x its usual monthly volume")
            if "mbreak" not in tags and 0 <= (hi / cl - 1) * 100 <= 10 and (np.nanmax(h_[-6:]) - np.nanmin(l_[-6:])) / cl <= 0.30:
                tags.append("mbase"); notes.append(f"Long base just {(hi / cl - 1) * 100:.1f}% under its ~4-year high, last 6 months in a {((np.nanmax(h_[-6:]) - np.nanmin(l_[-6:])) / cl * 100):.0f}% range")
            if above >= 0.8 and r2 >= 0.8 and from_hi >= -12:
                tags.append("mcomp"); notes.append(f"Steady compounder: above its 10-month line in {above * 100:.0f}% of the last 24 months, trend straightness {r2:.2f}")
            if l_[-1] <= a10 * 1.03 and cl >= a10 and above >= 0.7:
                tags.append("m10"); notes.append(f"Resting on its rising 10-month line (₹{a10:,.2f})")
            if not tags:
                continue
            rs = M.at[s, "rs"]
            score = ((rs / 99 * 20 if rs == rs else 0) + above * 25 + max(0, r2) * 20 + max(0, min(15, (20 + from_hi) / 20 * 15))
                     + max(0, min(10, (40 + mdd) / 40 * 10)) + (10 if "mbreak" in tags else 5 if "mbase" in tags else 0))
            rows.append({"sym": s, "name": names.get(s, ""), "sector": sector[s], "top": sector[s] in top_secs,
                         "rs": int(rs) if rs == rs else None, "close": r1(cl, 2), "tags": tags, "notes": notes,
                         "score": int(round(min(100, score))), "from_hi": r1(from_hi), "above": int(round(above * 100)), "r2": r1(r2, 2),
                         "mdd": r1(mdd), "cagr": r1(cagr), "r12": r1(r12), "ma10": r1(a10, 2), "ma20": r1(a20, 2), "hi": r1(hi, 2),
                         "zone": [r1(a10, 2), r1(cl, 2)], "exit": r1(a20, 2), "years": r1(yrs, 1), "ext": r1((cl / a10 - 1) * 100)})
        rows.sort(key=lambda d: ("mbreak" not in d["tags"], -d["score"]))
        out["invest"] = rows[: S.MAX_INVEST]
        for d in out["invest"]:
            out["charts_m"][d["sym"]] = _chart(Mo, d["sym"], 60, [["10-month MA", "--e10", m10[d["sym"]]], ["20-month MA", "--e50", m20[d["sym"]]]],
                                               d["hi"], "%b %y")
    return out
