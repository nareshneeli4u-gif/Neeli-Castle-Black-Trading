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


def group_highs(c, h, l, syms, groups, min_n=4):
    """Which groups have stocks making fresh highs or lows, today and over the last 5 sessions.

    groups: {"industry": {sym: name}, "theme": {sym: [names]}, "sector": {sym: name}}
    New 1-month high = today's high above the highest high of the previous 21 sessions (lows the same way).
    New 52-week high = above the previous 250 sessions (only for stocks with that much history).
    """
    H, Lw, C = h[syms], l[syms], c[syms]
    p21h, p21l = H.shift(1).rolling(21, min_periods=21).max(), Lw.shift(1).rolling(21, min_periods=21).min()
    p250h, p250l = H.shift(1).rolling(250, min_periods=200).max(), Lw.shift(1).rolling(250, min_periods=200).min()
    nh1, nl1 = H > p21h, Lw < p21l
    nh52, nl52 = H > p250h, Lw < p250l
    hi52 = H.rolling(250, min_periods=120).max()
    near = (C.iloc[-1] >= hi52.iloc[-1] * 0.95)
    t_h1, t_l1, t_h52, t_l52 = nh1.iloc[-1], nl1.iloc[-1], nh52.iloc[-1], nl52.iloc[-1]
    w_h1, w_l1 = nh1.iloc[-5:].any(), nl1.iloc[-5:].any()            # made one at least once in the last 5 sessions
    p_h1, p_l1 = nh1.iloc[-10:-5].any(), nl1.iloc[-10:-5].any()      # the 5 sessions before that
    ch = C.iloc[-1] / C.iloc[-6] - 1
    out = {}
    for kind, gmap in groups.items():
        mem = {}
        for s in syms:
            g = gmap.get(s)
            for x in (g if isinstance(g, (list, tuple)) else [g]):
                if x and str(x) not in ("nan", "Other", "None"):
                    mem.setdefault(str(x), []).append(s)
        rows = []
        for g, ms in mem.items():
            n = len(ms)
            if n < min_n:
                continue
            wh, wl = int(w_h1[ms].sum()), int(w_l1[ms].sum())
            ph, pl = int(p_h1[ms].sum()), int(p_l1[ms].sum())
            hi_names = sorted([s for s in ms if t_h52.get(s, False)], key=lambda s: -ch.get(s, 0))
            hi1_names = sorted([s for s in ms if w_h1.get(s, False) and s not in hi_names], key=lambda s: -ch.get(s, 0))
            lo_names = sorted([s for s in ms if t_l52.get(s, False) or (w_l1.get(s, False))], key=lambda s: ch.get(s, 0))
            share_h, share_l = wh / n * 100, wl / n * 100
            rows.append({
                "g": g, "n": n,
                "h1": int(t_h1[ms].sum()), "h52": int(t_h52[ms].sum()), "l1": int(t_l1[ms].sum()), "l52": int(t_l52[ms].sum()),
                "wh": wh, "wl": wl, "sh": r1(share_h, 0), "sl": r1(share_l, 0),
                "net": wh - wl, "dnet": (wh - wl) - (ph - pl),
                "near": r1(near[ms].mean() * 100, 0), "r5": r1(ch[ms].median() * 100),
                "cl": bool(wh >= 3 and share_h >= 25 and wl <= max(1, wh // 4)),          # a group breaking out together
                "bd": bool(wl >= 3 and share_l >= 25 and wh <= max(1, wl // 4)),          # a group breaking down together
                "hi": hi_names[:4], "hi1": hi1_names[:4], "lo": lo_names[:4],
            })
        up = sorted([r for r in rows if r["wh"] > r["wl"]], key=lambda r: (-r["sh"], -r["wh"], -r["near"]))
        dn = sorted([r for r in rows if r["wl"] > r["wh"]], key=lambda r: (-r["sl"], -r["wl"]))
        out[kind] = {"up": up[:15], "dn": dn[:10], "nup": len(up), "ndn": len(dn), "ng": len(rows),
                     "clusters": sum(r["cl"] for r in up), "breaks": sum(r["bd"] for r in dn)}
    return out
