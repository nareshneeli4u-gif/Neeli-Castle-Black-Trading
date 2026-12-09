"""Where the money is flowing, by company size, and the daily "last sessions" squares.

Buckets: Large = Nifty 100, Mid = Midcap 150, Small = Smallcap 250, Micro = Microcap 250
(NSE's own lists, refreshed weekly). If the lists could not be downloaded, stocks are bucketed
by how much they trade instead (top 100, next 150, next 250, next 250), which is close.

Net money = (rupees traded on up days - rupees traded on down days) / all rupees traded, in %.
Every bucket is ranked on 8 measures; best gets 3 points, worst 0, so the most is 24.
"""
import numpy as np
import pandas as pd

ORDER = ["Large", "Mid", "Small", "Micro"]
NAMES = {"Large": "Large cap", "Mid": "Mid cap", "Small": "Small cap", "Micro": "Micro cap"}


def r1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, d)


def buckets(syms, size_map, turn20):
    m = {s: size_map[s] for s in syms if size_map.get(s) in ORDER}
    if len(m) >= 150:
        return m, "NSE lists"
    ranked = [s for s in turn20.reindex(syms).sort_values(ascending=False).index]
    cuts = [("Large", 100), ("Mid", 250), ("Small", 500), ("Micro", 750)]
    m, i = {}, 0
    for k, s in enumerate(ranked):
        while i < len(cuts) and k >= cuts[i][1]:
            i += 1
        if i >= len(cuts):
            break
        m[s] = cuts[i][0]
    return m, "trading value"


def money_by_size(c, val, syms, size_map, turn20):
    bk, src = buckets(syms, size_map, turn20)
    if not bk:
        return None
    ch = c.pct_change()
    sign = np.sign(ch).fillna(0)
    signed = val * sign
    e20 = c.ewm(span=20, adjust=False).mean()
    tot5 = val.iloc[-5:].sum().reindex(list(bk)).sum()
    tot20 = val.iloc[-20:].sum().reindex(list(bk)).sum()
    rows = {}
    for b in ORDER:
        mem = [s for s, x in bk.items() if x == b]
        if len(mem) < 10:
            continue
        v5, v20 = val[mem].iloc[-5:].sum().sum(), val[mem].iloc[-20:].sum().sum()
        net5 = signed[mem].iloc[-5:].sum().sum() / v5 * 100 if v5 else None
        net20 = signed[mem].iloc[-20:].sum().sum() / v20 * 100 if v20 else None
        ew = (1 + ch[mem].clip(-0.2, 0.2).mean(axis=1).fillna(0)).cumprod()
        sma10, sma20 = ew.rolling(10).mean().iloc[-1], ew.rolling(20).mean().iloc[-1]
        up10, up20 = ew.iloc[-1] > sma10, ew.iloc[-1] > sma20
        share5 = v5 / tot5 * 100 if tot5 else None
        share20 = v20 / tot20 * 100 if tot20 else None
        rows[b] = {
            "key": b, "name": NAMES[b], "n": len(mem),
            "net20": r1(net20), "net5": r1(net5),
            "r21": r1((ew.iloc[-1] / ew.iloc[-22] - 1) * 100) if len(ew) > 22 else None,
            "r5": r1((ew.iloc[-1] / ew.iloc[-6] - 1) * 100) if len(ew) > 6 else None,
            "a20": r1((c[mem].iloc[-1] > e20[mem].iloc[-1]).mean() * 100, 0),
            "share5": r1(share5), "dshare": r1(share5 - share20) if share5 is not None and share20 is not None else None,
            "trend": "Up · Up" if up10 and up20 else "Down · Down" if not up10 and not up20 else ("Up · Down" if up10 else "Down · Up"),
            "tval": r1((ew.iloc[-1] / sma10 - 1) * 100 + (ew.iloc[-1] / sma20 - 1) * 100, 2),
            "hist": [r1(signed[mem].iloc[i - 5:i].sum().sum() / max(val[mem].iloc[i - 5:i].sum().sum(), 1e-9) * 100, 0)
                     for i in range(len(c) - 55, len(c) + 1, 5) if i >= 5],
        }
    if len(rows) < 2:
        return None
    metrics = ["net20", "net5", "r21", "r5", "a20", "share5", "dshare", "tval"]
    pts = {b: 0 for b in rows}
    best = {}
    for m in metrics:
        vals = sorted(((rows[b][m], b) for b in rows if rows[b][m] is not None), reverse=True)
        if vals:
            best[m] = vals[0][1]
        for i, (_, b) in enumerate(vals):
            pts[b] += max(0, 3 - i)
    for b in rows:
        rows[b]["pts"] = pts[b]
    lead = max(rows, key=lambda b: (pts[b], rows[b]["net20"] or -999))
    early = max(rows, key=lambda b: rows[b]["net5"] if rows[b]["net5"] is not None else -999)
    e = rows[early]
    early_txt = None
    if e["net5"] is not None and e["net20"] is not None and e["net5"] - e["net20"] >= 8 and early != lead:
        early_txt = f"{e['name']}s show the biggest 5-day inflow ({e['net5']:+.0f}%), well above their 20-day figure. An early sign to watch."
    elif e["net5"] is not None and early == lead:
        early_txt = f"{e['name']}s also have the biggest 5-day inflow ({e['net5']:+.0f}%)."
    l = rows[lead]
    say = (f"{l['name']}s lead with {l['pts']} of 24 points: net money {l['net20']:+.0f}% over 20 days and {l['net5']:+.0f}% over 5 days."
           if l["net20"] is not None and l["net5"] is not None else f"{l['name']}s lead with {l['pts']} of 24 points.")
    return {"rows": [rows[b] for b in ORDER if b in rows], "lead": lead, "best": best, "say": say, "early": early_txt,
            "src": src, "mx": 24}


def sessions(c, h, l, dates, p50, n1, k=250):
    """One value per day for the 'last sessions' squares."""
    ch = c.pct_change()
    ad = ((ch > 0).sum(axis=1) - (ch < 0).sum(axis=1)).iloc[-k:]
    e21 = c.ewm(span=21, adjust=False).mean()
    a21 = ((c > e21).sum(axis=1) / c.notna().sum(axis=1).replace(0, np.nan) * 100).iloc[-k:]
    ew = ch.clip(-0.2, 0.2).mean(axis=1).iloc[-k:] * 100
    return {
        "d": [d.strftime("%d %b %y") for d in dates[-k:]],
        "rows": [
            ["Net 1-month highs", [r1(x, 0) for x in n1.iloc[-k:]], "n"],
            ["Advancers minus decliners", [r1(x, 0) for x in ad], "n"],
            ["Average stock, day %", [r1(x, 2) for x in ew], "p"],
            ["Above 21-day average (vs 50%)", [r1(x - 50, 0) if x == x else None for x in a21], "b"],
        ],
    }
