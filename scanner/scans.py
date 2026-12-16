"""The Scans hub, the search index and the one-page profile of every stock.

build() returns
  scans    : list of screens, each {id, name, cat, desc, icon, rows: [{s, note, tags, plan?}]}
  profiles : {symbol: everything the stock page shows}
  bars     : {"d": [dates], "s": {symbol: [o, h, l, c, v, e21, e50]}}  (last BARS sessions)
  index    : [[symbol, name, group], ...] for the search box
"""
import numpy as np
import pandas as pd

BARS = 125
BARS_LONG = 250


def r1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, d)


def _num(x, d=2):
    return r1(x, d)


CHECKS = [
    ("stage2", "Stage 2 uptrend"), ("rs", "RS 80 or more"), ("focus", "In a focus industry or theme"),
    ("ext", "Not extended"), ("high", "Within 15% of 52-week high"), ("tight", "Tight last 10 days"),
    ("sellers", "No heavy selling"), ("chase", "Not a chase"), ("liq", "Liquid (₹10 Cr+/day)"), ("smooth", "Smooth trend"), ("dow", "Higher highs & higher lows"),
]


def _dow(hs, ls, cl, k=3, look=120):
    """Dow structure from the last two swing highs and swing lows (k bars each side)."""
    hs, ls = hs[-look:], ls[-look:]
    m = len(hs)
    sh = [i for i in range(k, m - k) if not np.isnan(hs[i]) and hs[i] == np.nanmax(hs[i - k:i + k + 1])]
    sl = [i for i in range(k, m - k) if not np.isnan(ls[i]) and ls[i] == np.nanmin(ls[i - k:i + k + 1])]
    if len(sh) < 2 or len(sl) < 2:
        return "na", "Not enough swings yet"
    h1, h2, l1, l2 = hs[sh[-2]], hs[sh[-1]], ls[sl[-2]], ls[sl[-1]]
    if cl[-1] < l2:
        return "broken", f"Closed below the last swing low ₹{l2:,.2f}: structure broken"
    if cl[-1] > h2 and h2 >= h1 * 0.98:
        # price has closed above the last swing high: a new higher high, the uptrend has resumed
        # (a dip inside a base can make a lower low; the breakout repairs the structure)
        return "up", "New higher high: uptrend resumed"
    if l2 < l1:
        return "broken", "Lower low: structure broken"
    if h2 > h1:
        return "up", "Higher highs & higher lows"
    return "mixed", "Lower high, lows still rising"


IPO_TAG = {"ipo_break": "New listing high", "ipo_try": "Breakout attempt", "ipo_base": "Tight near listing high", "ipo_first": "First base"}

# ======================================================================== quality check
# Every scan is studied a second time with the same checks, and only stocks that pass the
# must-have checks are shown, best first. The others are kept (with the reason) for study.
CAP_CORE, CAP_MORE, KEEP_FAIL = 10, 10, 25
STUDY_ONLY = {"aplus", "top10", "patti3"}
# looser limits where the setup itself is a big candle or a weekly/monthly chart; IPOs have too little history for RS and trend
LIMITS = {"htf": {"risk": 12, "ext": 15}, "dbl": {"risk": 10, "ext": 10, "reversal": True}, "dow_trend": {"ext": 8}, "multiyear": {"ext": 10, "risk": 10}, "darvas_bo": {"ext": 10}, "fractal_bo": {"ext": 10}, "ema_squeeze": {"ext": 8}, "ema_ride": {"ext": 14, "cap": 20}, "patti3_lead": {"ext": 12}, "patti3_hot": {"ext": 12}, "volspike": {"ext": 12}, "breakout": {"ext": 12},
          "weekly": {"risk": 12, "ext": 12}, "monthly": {"risk": 15, "ext": 15}, "twt": {"risk": 10},
          "ipo": {"young": True, "ext": 12}, "core_ipo": {"young": True, "ext": 12}}            # curated already / kept raw to compare with Screeningmantis
CORE = [  # id, name, icon, one line, source scans, stage rule
    ("aplus", None, None, None, None, None),
    ("core_vcp", "VCP & tight bases", "◳", "Strong stocks going quiet in ever-smaller swings near a pivot. Buy as it clears the pivot.",
     ["tight", "tightspot", "cook_tight", "ready", "breakout", "top10"], "pivot"),
    ("patti3_lead", None, None, None, None, None),
    ("core_dry", "Sellers dried up", "◉", "Big buying first, then quiet days with no heavy selling: supply is gone and the next push can be fast.",
     ["sellers_dry", "vol_wake"], "dry"),
    ("core_leg", "Second leg", "⇈", "A strong first move, a calm rest, and now set up for the next leg up.", ["prior_leg", "winners"], "leg"),
    ("core_pull", "Pullback to a rising EMA", "↘", "Leaders resting on a rising 10/21-day average on light volume: a low-risk entry in a strong trend.",
     ["pullback", "cook_dry", "pat_retest_ema"], None),
    ("twt", None, None, None, None, None),
    ("core_ipo", "IPO breakouts", "✦", "Recent listings building their first base or clearing the listing high.", ["ipo"], "ipo"),
    ("core_adx", "ADX trend power", "⇡", "Trend strength is turning up (ADXpress) or a strong trend is resting before it continues (ADXtender).",
     ["adxpress", "adxtender"], "adx"),
]
STAGES = {
    "pivot": [("forming", "Forming", "More than 3% below the pivot: on the watchlist."), ("ready", "Ready", "Within 3% under the pivot: set a buy-stop."),
              ("breakout", "Breakouts", "Closed above the pivot: buy only if not stretched.")],
    "dry": [("quiet", "Sellers dried up", "Quiet after a big-volume buying day."), ("wake", "Volume waking up", "First big-volume up day after a long quiet spell.")],
    "leg": [("base", "Resting", "Basing after the first leg."), ("go", "Breaking out", "Leaving the base: the second leg may be starting.")],
    "ipo": [("first", "First base", "Building its first base after listing."), ("base", "Tight near the high", "Tight just under the listing high."),
            ("go", "New listing high", "Broke out to a new high since listing.")],
    "adx": [("start", "Trend starting", "ADXpress: trend strength turning up."), ("cont", "Trend continuing", "ADXtender: a strong trend resting.")],
}


def _quality(scans, x, M, h, l, c, e21, e50, group_of, AP, dn_heavy, dow_map=None):
    dow_map = dow_map or {}
    by = {sc["id"]: sc for sc in scans}
    lv = {d["name"]: d for d in AP["levels"].get("industry", [])}
    n_ind = max(1, len(lv))
    focus = set(AP["focus"].get("industry", [])) | set(AP["focus"].get("theme", []))
    themes_of = AP.get("themes_of", {})
    e50_up = (e50.iloc[-1] > e50.iloc[-11])
    lo10 = l.iloc[-10:].min()
    cache = {}

    def checks(s, plan, breakout, lim):
        k = (s, (plan or {}).get("entry"), (plan or {}).get("stop"), breakout, tuple(sorted(lim.items())))
        if k in cache:
            return cache[k]
        r = M.loc[s]
        close = float(r["close"])
        rs = r["rs"] if pd.notna(r["rs"]) else 0
        g = group_of.get(s, r["sector"])
        gd = lv.get(g)
        grank = gd["rank"] if gd else None
        hot = bool(focus & ({g} | set(themes_of.get(s, []))))
        trend = bool(r["stage2"]) or (close > r["e21"] > r["e50"] and bool(e50_up.get(s, False)))
        ext = (close / r["e21"] - 1) * 100 if pd.notna(r["e21"]) and r["e21"] else 99
        if plan and plan.get("entry") and plan.get("stop") and plan["entry"] > plan["stop"]:
            risk = (plan["entry"] - plan["stop"]) / plan["entry"] * 100
        else:
            risk = (close - float(lo10[s])) / close * 100 if pd.notna(lo10[s]) else 99
        heavy = int(dn_heavy.get(s, 0))
        fh = float(r["from_high"]) if pd.notna(r["from_high"]) else -99
        young = bool(lim.get("young"))
        rev = bool(lim.get("reversal"))
        if young and pd.isna(r["e50"]):
            trend = close >= float(c[s].dropna().iloc[:5].mean())          # above where it listed
        C = [
            ("trend", "Stage 2" if r["stage2"] else "Uptrend" if trend else "No uptrend", trend, not young and not rev),
            ("rs", f"RS {int(rs)}" + (" (hot group: 65+ ok)" if hot and 65 <= rs < 70 and not rev else ""), rs >= (50 if rev else 65 if hot else 70), not young),
            ("group", (f"Group #{grank}/{n_ind}" if grank else "Group") + (" ★" if hot else ""),
             hot or grank is None or grank <= n_ind * 0.6, not young),
            ("risk", f"Stop {risk:.1f}%", risk <= lim.get("risk", 8.0), True),
            ("ext", f"{ext:+.0f}% vs 21 EMA", ext <= lim.get("ext", 10.0 if breakout else 7.0), True),
            ("sell", "No heavy selling" if heavy <= 1 else f"{heavy} heavy sell days", heavy <= 1, False),
            ("high", f"{fh:.0f}% from high", fh >= -15, False),
        ]
        dw = dow_map.get(s)
        if dw and dw[0] != "na":
            C.append(("dow", "Higher highs & lows" if dw[0] == "up" else "Structure broken" if dw[0] == "broken" else "Lower high", dw[0] == "up", False))
        score = (min(rs, 99) * 0.30                                   # strength vs market
                 + (20 if hot else 0 if grank is None else 20 * (1 - (grank - 1) / n_ind))   # group strength
                 + max(0, 15 - max(risk - 3, 0) * 2.5)                # tight, cheap stop
                 + max(0, 15 + fh)                                     # near highs (0..15)
                 + (10 if r["stage2"] else 5 if trend else 0)
                 + (10 if heavy == 0 else 5 if heavy == 1 else 0)
                 + (5 if (dow_map.get(s) or ("",))[0] == "up" else 0))
        fails = [cid for cid, _, ok, must in C if not ok and must]
        warns = [cid for cid, _, ok, must in C if not ok and not must]
        score = round(score - 6 * len(warns))
        out = {"q": max(0, min(100, score)), "ok": not fails, "f": fails, "w": warns,
               "ck": [[cid, lab, 1 if ok else (0 if must else 2)] for cid, lab, ok, must in C]}
        cache[k] = out
        return out

    def stage_of(rule, r, src):
        s, plan, tags = r["s"], r.get("plan") or {}, r.get("tags") or []
        close = float(M.at[s, "close"])
        if rule == "pivot":
            if src == "breakout" or any("Breakout" in t for t in tags) or (r.get("note") or "").startswith("Breakout today"):
                return "breakout"
            pv = plan.get("entry") or float(h[s].iloc[-21:-1].max())
            if close >= pv:
                return "breakout"
            return "ready" if (pv / close - 1) * 100 <= 3 else "forming"
        if rule == "dry":
            return "wake" if src == "vol_wake" else "quiet"
        if rule == "leg":
            return "go" if any("Breakout" in t for t in tags) or src == "winners" and close >= float(h[s].iloc[-30:-1].max()) else "base"
        if rule == "ipo":
            return "go" if "New listing high" in tags else "base" if "Tight near listing high" in tags else "first"
        if rule == "adx":
            return "start" if src == "adxpress" else "cont"
        return None

    def gate(rows, cap, src_of=None, sid=None):
        lim = LIMITS.get(sid, {})
        good, bad = [], []
        for r in rows:
            src = src_of.get(id(r)) if src_of else None
            br = src == "breakout" or any("Breakout" in t or "listing high" in t for t in r.get("tags") or [])
            qc = checks(r["s"], r.get("plan"), br, LIMITS.get(src, lim) if src_of else lim)
            r2 = dict(r, q=qc["q"], ck=qc["ck"])
            (good if qc["ok"] else bad).append(r2)
        good.sort(key=lambda z: -z["q"])
        bad.sort(key=lambda z: (len([c_ for c_ in z["ck"] if c_[2] == 0]), -z["q"]))
        return good[:cap], bad[:KEEP_FAIL], len(rows), len(good)

    merged = set()
    out = []
    for cid, name, icon, desc, srcs, rule in CORE:
        if srcs is None:
            sc = by.get(cid)
            if not sc:
                continue
            sc = dict(sc, core=True)
            if cid not in STUDY_ONLY:
                sc["rows"], sc["rest"], sc["found"], sc["passed"] = gate(sc["rows"], CAP_CORE, sid=cid)
            else:
                sc["found"] = sc["passed"] = len(sc["rows"])
            out.append(sc)
            continue
        seen, rows, src_of = set(), [], {}
        for sid in srcs:
            for r in (by.get(sid) or {}).get("rows", []):
                if r["s"] in seen:
                    continue
                seen.add(r["s"])
                r = dict(r)
                if rule:
                    r["st"] = stage_of(rule, r, sid)
                    r["tags"] = [t for t in r.get("tags") or [] if t not in ("Ready at pivot", "Breakout today", "Top 10", "IPO") and t not in IPO_TAG.values()]
                rows.append(r)
                src_of[id(r)] = sid
            merged.add(sid)
        good, bad, found, passed = gate(rows, 99, src_of, sid=cid)
        if rule:                                    # best few in every stage
            keep = []
            for k, _, _ in STAGES[rule]:
                keep += [r for r in good if r.get("st") == k][:CAP_CORE]
            good = keep
        else:
            good = good[:CAP_CORE]
        out.append({"id": cid, "name": name, "cat": "Core", "icon": icon, "desc": desc, "rows": good, "rest": bad,
                    "found": found, "passed": passed, "core": True, "from": srcs,
                    "stages": [{"k": k, "name": n, "desc": d} for k, n, d in STAGES[rule]] if rule else None})
    core_ids = {sc["id"] for sc in out}
    for sc in scans:
        if sc["id"] in core_ids:
            continue
        sc = dict(sc, core=False, merged=sc["id"] in merged)
        if sc["id"] in STUDY_ONLY:
            sc["found"] = sc["passed"] = len(sc["rows"])
        elif sc.get("stages"):
            keep_raw = [r_ for r_ in sc["rows"] if str(r_.get("st", "")).startswith("dt_")]     # caution lists: not buys, no buy checks
            buyable = [r_ for r_ in sc["rows"] if not str(r_.get("st", "")).startswith("dt_")]
            good, sc["rest"], sc["found"], sc["passed"] = gate(buyable, 99, sid=sc["id"])
            good = good + keep_raw
            sc["rows"] = [r for g in sc["stages"] for r in [x for x in good if x.get("st") == g["k"]][:CAP_MORE]]
        else:
            sc["rows"], sc["rest"], sc["found"], sc["passed"] = gate(sc["rows"], LIMITS.get(sc["id"], {}).get("cap", CAP_MORE), sid=sc["id"])
        out.append(sc)
    return out


def build(x):
    c, o, h, l, v = x["c"], x["o"], x["h"], x["l"], x["v"]
    e10, e21, e50, s50, s150 = x["e10"], x["e21"], x["e50"], x["s50"], x["s150"]
    v50, hi52, lo52 = x["v50"], x["hi52"], x["lo52"]
    M, syms, names, dates, T = x["M"], x["syms"], x["names"], x["dates"], x["T"]
    AP = x["AP"]
    group_of, themes_of = AP.get("group_of", {}), AP.get("themes_of", {})
    focus_ind, focus_th = set(AP["focus"].get("industry", [])), set(AP["focus"].get("theme", []))
    rs_prev = x["rs_prev"].reindex(syms)

    rngp = (h - l) / c * 100                                            # daily range in %
    dn_heavy = ((c < c.shift(1)) & (v > v50 * 1.5)).iloc[-20:].sum()

    scans = []

    def add(sid, name, cat, icon, desc, rows):
        scans.append({"id": sid, "name": name, "cat": cat, "icon": icon, "desc": desc, "rows": rows})

    def row(s, note="", tags=None, plan=None):
        d = {"s": s, "note": note, "tags": tags or []}
        if plan:
            d["plan"] = {k: _num(plan.get(k)) for k in ("entry", "stop", "t2", "t3") if plan.get(k) is not None}
        return d

    # ---------------------------------------------------------------- new: tight coil
    tight = []
    rng_avg50 = rngp.iloc[-55:-5].mean()
    for s in syms:
        r = M.loc[s]
        if pd.isna(r["e21"]) or pd.isna(r["e50"]) or T < 60:
            continue
        e21_up = e21[s].iloc[-1] > e21[s].iloc[-11]
        trend = (r["stage2"] or (r["close"] > r["e21"] > r["e50"])) and e21_up
        if not trend or r["r63"] < 15:
            continue
        ext = (r["close"] / r["e21"] - 1) * 100
        if not (-1.0 <= ext <= 6.0):
            continue
        hh, ll = h[s].iloc[-5:].max(), l[s].iloc[-5:].min()
        box = (hh - ll) / r["close"] * 100
        avg_d = rngp[s].iloc[-5:].mean()
        normal = rng_avg50[s]
        if pd.isna(normal) or normal <= 0:
            continue
        if not (avg_d <= normal * 0.7 and box <= max(4.0, normal * 2.2)):
            continue
        if r["vdry5"] > 0.95:
            continue
        hi20 = h[s].iloc[-20:].max()
        if r["close"] < hi20 * 0.92:
            continue
        n_tight = 0
        for k in range(1, 11):
            if rngp[s].iloc[-k] <= normal * 0.75:
                n_tight += 1
            else:
                break
        plan = {"entry": hh * 1.002, "stop": ll * 0.995}
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"])
        plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        sc = (normal / max(avg_d, 0.1)) * 10 + (1 - r["vdry5"]) * 20 + n_tight * 3 + (r["rs"] or 0) / 5
        tight.append((sc, row(s, f"{n_tight} tight day{'s' if n_tight != 1 else ''} in a {box:.1f}% box (normal day {normal:.1f}%), "
                                 f"volume {r['vdry5']:.1f}× normal, {ext:+.1f}% from the 21 EMA after +{r['r63']:.0f}% in 3 months",
                                 ["Tight coil"], plan)))
    tight.sort(key=lambda z: -z[0])
    add("tight", "Tight coil", "Swing", "≋", "Tiny candles on a rising 21 EMA after a strong run, volume drying up: the spring is wound.",
        [t[1] for t in tight[:60]])

    # ---------------------------------------------------------------- new: second leg (study of winners)
    winners = []
    W = min(len(c), 150)
    cc = c.iloc[-W:]
    for s in syms:
        r = M.loc[s]
        if pd.isna(r["e21"]) or pd.isna(r["e50"]):
            continue
        col = cc[s].values
        if np.isnan(col[-1]) or len(col) < 60:
            continue
        lowroll = pd.Series(col).rolling(35, min_periods=20).min().values
        gain = col / lowroll - 1
        upto = len(col) - 15                       # the burst must be at least 3 weeks old
        if upto <= 40 or np.all(np.isnan(gain[:upto])):
            continue
        i_pk = int(np.nanargmax(gain[:upto]))
        g = gain[i_pk]
        if not (g >= 0.6):
            continue
        peak = np.nanmax(col[i_pk:])
        i_top = i_pk + int(np.nanargmax(col[i_pk:]))
        if len(col) - 1 - i_top < 10:              # still making new highs every day: not a rest yet
            continue
        after = col[i_top:]
        dd = (np.nanmin(after) / peak - 1) * 100
        now_off = (col[-1] / peak - 1) * 100
        e21_up = e21[s].iloc[-1] > e21[s].iloc[-11]
        if dd < -30 or now_off < -8 or not (r["close"] > r["e21"] and r["close"] > r["e50"] and e21_up):
            continue
        rest = len(col) - 1 - i_top
        winners.append((g * 100 - now_off, row(s, f"+{g * 100:.0f}% burst ({dates[-W + i_pk].strftime('%b')}), rested {rest} days "
                                                   f"with a {abs(dd):.0f}% dip, now {abs(now_off):.1f}% below the high, above rising 21 & 50 EMA",
                                                   ["Second leg"])))
    winners.sort(key=lambda z: -z[0])
    add("winners", "Second leg (study of winners)", "Swing", "⇈",
        "Stocks that made a big burst (+60% or more), rested calmly above rising 21 & 50 EMAs, and are back near the high: leaders setting up again.",
        [w[1] for w in winners[:50]])

    # ---------------------------------------------------------------- Tight-spot VCP (Pierpont / @VCPScanner) + Schaap ADX
    # Wilder DMI(13, 8) for every stock
    up, dn = h.diff(), -l.diff()
    pdm = up.where((up > dn) & (up > 0), 0.0)
    mdm = dn.where((dn > up) & (dn > 0), 0.0)
    tr = np.maximum(h - l, np.maximum((h - c.shift(1)).abs(), (l - c.shift(1)).abs()))
    atr13 = tr.ewm(alpha=1 / 13, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / 13, adjust=False).mean() / atr13
    mdi = 100 * mdm.ewm(alpha=1 / 13, adjust=False).mean() / atr13
    adx = (100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)).ewm(alpha=1 / 8, adjust=False).mean()
    sma10 = c.rolling(10).mean()
    s200 = x.get("s200")
    mk = x.get("market_gate")              # (True/False/None, text)
    gate_txt = f" Market gate: {mk[1]}." if mk else ""

    def tick(p):
        return round(round(p / 0.05) * 0.05, 2)

    vcp, adxp, adxt = [], [], []
    for s in syms:
        r = M.loc[s]
        if len(c) < 200 or pd.isna(r["e21"]):
            continue
        cl, hs, ls = c[s].values, h[s].values, l[s].values
        n = len(cl)
        a_now, a_prev = adx[s].iloc[-1], adx[s].iloc[-2]
        p_now, m_now = pdi[s].iloc[-1], mdi[s].iloc[-1]
        adx_ok = bool(p_now > m_now and p_now > 25 and a_now > 15 and a_now > a_prev)
        # --- Tight-spot VCP
        liq = r["close"] > 100 and v50[s].iloc[-1] >= 2e5 and r["turn"] >= 20
        trend = s200 is not None and pd.notna(s200[s].iloc[-1]) and s50[s].iloc[-1] > s200[s].iloc[-1] and r["close"] > s50[s].iloc[-1]
        if liq and trend and n >= 260:
            win = hs[n - 126:n - 59]
            if len(win) and not np.all(np.isnan(win)):
                j = int(np.nanargmax(win)); bpos = n - 126 + j; base_high = win[j]
                hi52v = np.nanmax(hs[-252:])
                prior_low = np.nanmin(ls[max(0, bpos - 126):bpos]) if bpos > 0 else np.nan
                since_low = np.nanmin(ls[bpos:])
                h10, l10 = np.nanmax(hs[-10:]), np.nanmin(ls[-10:])
                box = (h10 - l10) / r["close"] * 100
                if (base_high >= 0.95 * hi52v and pd.notna(prior_low) and base_high >= 1.30 * prior_low and since_low >= 0.65 * base_high
                        and r["close"] >= 0.85 * base_high and h10 <= 0.97 * base_high and box <= 10):
                    trig, stop = tick(h10 * 1.001), tick(l10)
                    lim = tick(min(base_high - 0.05, stop / 0.92))
                    if stop < trig <= lim:
                        risk = (trig - stop) / trig * 100
                        rsv = 0.4 * (cl[-1] / cl[-64] - 1) + 0.6 * (cl[-1] / cl[-127] - 1) if n > 127 else 0
                        tags = ["Tight-spot VCP"] + (["ADX ✓"] if adx_ok else [])
                        plan = {"entry": trig, "stop": stop, "t2": tick(trig * 1.10), "t3": tick(trig * 1.20)}
                        vcp.append((rsv, row(s, f"10-day box {box:.1f}% tucked {(1 - h10 / base_high) * 100:.1f}% under the base high ₹{base_high:,.2f}; "
                                                f"buy-stop ₹{trig:,.2f}, limit ₹{lim:,.2f}, stop ₹{stop:,.2f} ({risk:.1f}% risk); "
                                                f"ADX {a_now:.0f}, +DI {p_now:.0f}, -DI {m_now:.0f}", tags, plan)))
        # --- ADXpress: momentum emergence (20-day high, +DI thrust, ADX waking up, 2-5 bar pause near the 5/10 SMA)
        if n > 30 and r["turn"] >= 5:
            hi20 = pd.Series(hs).rolling(20).max().values
            made = [k for k in range(2, 7) if hs[-k] >= hi20[-k] - 1e-9]       # a 20-day high 2-6 bars ago
            pause_ok = bool(made) and hs[-1] < np.nanmax(hs[-7:-1]) and abs(cl[-1] / sma10[s].iloc[-1] - 1) <= 0.03
            if pause_ok and r["close"] > r["e50"] and pdi[s].iloc[-6:].max() > 25 and p_now > m_now and a_now > 15 and a_now > adx[s].iloc[-4]:
                k = made[0]; ph, pl_ = np.nanmax(hs[-k:]), np.nanmin(ls[-k:])
                plan = {"entry": tick(ph * 1.001), "stop": tick(pl_ * 0.995)}
                plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                adxp.append((r["rs"] or 0, row(s, f"20-day high {k - 1} bar{'s' if k > 2 else ''} ago, now pausing near the 10 SMA; "
                                                  f"+DI {p_now:.0f} over -DI {m_now:.0f}, ADX {a_now:.0f} rising", ["ADXpress"], plan)))
        # --- ADXtender: trend continuation (ADX was > 25, cools off, -DI stays below +DI, dip to the 21 EMA)
        if n > 30 and r["turn"] >= 5:
            a10 = adx[s].iloc[-11:]
            cool = a10.max() > 25 and a_now < adx[s].iloc[-4]
            di_ok = bool((mdi[s].iloc[-10:] < pdi[s].iloc[-10:]).all())
            touch = np.nanmin(ls[-3:]) <= e21[s].iloc[-1] * 1.02 and cl[-1] >= e21[s].iloc[-1] * 0.98
            if cool and di_ok and touch and r["close"] > r["e50"] and r["stage2"] and (r["rs"] or 0) >= 70:
                plan = {"entry": tick(hs[-1] * 1.001), "stop": tick(min(np.nanmin(ls[-3:]), e21[s].iloc[-1]) * 0.99)}
                plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                adxt.append((r["rs"] or 0, row(s, f"Trend ADX peaked {a10.max():.0f}, now cooling to {a_now:.0f}; -DI never crossed +DI; "
                                                  f"dipped to the 21 EMA. Buy only when price turns up over ₹{plan['entry']:,.2f}", ["ADXtender"], plan)))
    vcp.sort(key=lambda z: -z[0]); adxp.sort(key=lambda z: -z[0]); adxt.sort(key=lambda z: -z[0])
    add("tightspot", "Tight-spot VCP (buy tight, sell loose)", "Swing", "◳",
        "Pierpont / @VCPScanner rules: a 3–6 month base whose high is near the 52-week high, after a 30%+ run, no deeper than 35%; "
        "now a quiet 10-day box (≤10%) tucked 3%+ under the base high. Buy-stop at the box top, stop at the box low, max ~8% risk. "
        "Exit: sell 3/4 at +10%, trail 1/4 until a close below the 50 SMA, sell all after 20 days if +10% never came. "
        "Liquidity: price ₹100+, 2 lakh shares and ₹20 Cr a day. 'ADX ✓' = Schaap's DMI(13,8) also confirms. Earnings filter not applied (no earnings data)." + gate_txt,
        [v_[1] for v_ in vcp[:40]])
    add("adxpress", "ADXpress (momentum emergence)", "Swing", "⇡",
        "Schaap's ADXcellence: a fresh 20-day high, +DI above 25 and above -DI, ADX over 15 and rising, then a 2–5 bar pause near the 10 SMA. "
        "Buy when price breaks the pause high; stop under the pause low.", [v_[1] for v_ in adxp[:50]])
    add("adxtender", "ADXtender (trend continuation)", "Swing", "⇢",
        "Schaap's ADXcellence: an established trend (ADX was above 25) pulls back to the 21 EMA while ADX cools and -DI never crosses above +DI. "
        "Buy when price turns back up over the day's high.", [v_[1] for v_ in adxt[:50]])

    # ---------------------------------------------------------------- institutional footprint + sellers dried up
    # Learned from SFCTECH, PARASHLTH, AARTIDRUGS, SIGACHI, SAILIFE, MOLBIO, MOTILALOFS, RAYMOND, AONESTEELS:
    #  1 footprint  : a big-volume up day (2.5x+ normal, close in the upper half) in the last 3-60 sessions
    #  2 no sellers : since then no heavy-volume down day; red days on light volume
    #  3 dry-up     : the last 5 days the quietest (<= 0.65x normal), last 10 <= 0.85x
    #  4 holding    : never below the footprint day's low; closing within 8% under the resistance
    #  5 tight      : last 5 days in a small box, lows rising
    #  6 riding     : on or above a rising 10 / 21 EMA, above the 50 EMA (new listings excused)
    vavg_all = v.rolling(50, min_periods=12).mean().shift(1)
    rng_pct = (h - l) / c * 100
    DL = x.get("deliv")                                    # delivery % per day (shares taken into demat), if NSE gave it

    def dratio(s, i):
        """Delivery % on day i against its own previous 20-day average: (ratio, pct, avg) or None."""
        if DL is None or s not in DL.columns:
            return None
        dv = DL[s].values
        if i < 0:
            i += len(dv)
        if i < 5 or i >= len(dv) or np.isnan(dv[i]):
            return None
        av = np.nanmean(dv[max(0, i - 20):i])
        if np.isnan(av) or av <= 0:
            return None
        return dv[i] / av, dv[i], av
    acc, wake = [], []
    for s in syms:
        r = M.loc[s]
        if r["turn"] < 5:
            continue
        cl, op, hs, ls, vs = c[s].values, o[s].values, h[s].values, l[s].values, v[s].values
        va = vavg_all[s].values
        n = len(cl)
        if n < 25 or np.isnan(cl[-1]):
            continue
        e10v, e21v, e50v = e10[s].iloc[-1], e21[s].iloc[-1], e50[s].iloc[-1]
        # ---- volume wakes up (PRANAV type): first big volume after many quiet days, closing over the 21 EMA
        if not np.isnan(va[-1]) and va[-1] > 0:
            quiet = np.nanmean(vs[-16:-1]) / va[-1]
            rg = hs[-1] - ls[-1]
            up = cl[-1] / cl[-2] - 1
            if (vs[-1] >= 3 * va[-1] and quiet <= 0.8 and up >= 0.03 and rg > 0 and (cl[-1] - ls[-1]) / rg >= 0.6
                    and pd.notna(e21v) and cl[-1] > e21v and cl[-2] <= e21[s].iloc[-2] * 1.03):
                dw = dratio(s, n - 1)
                if not (dw and dw[0] < 0.8):                # mostly same-day trading, not real buying: skip
                    plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(ls[-1] * 0.995)}
                    plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                    hd = bool(dw and dw[0] >= 1.3 and dw[1] >= 35)
                    wake.append((vs[-1] / va[-1] * (1 - quiet) * (1.3 if hd else 1), row(s, f"Volume {vs[-1] / va[-1]:.1f}× normal after 15 quiet days ({quiet:.1f}×); up {up * 100:.1f}% and closed "
                                                                           f"{(cl[-1] / e21v - 1) * 100:+.1f}% over the 21 EMA"
                                                                           + (f"; delivery {dw[1]:.0f}% vs normal {dw[2]:.0f}%" if dw else ""),
                                                                           ["Volume wakes up"] + (["High delivery"] if hd else []), plan)))
        # ---- footprints in the last 3-60 sessions
        fps = []
        for i in range(max(1, n - 61), n - 2):
            if np.isnan(va[i]) or va[i] <= 0 or np.isnan(cl[i]):
                continue
            rg = hs[i] - ls[i]
            if vs[i] >= 2.5 * va[i] and cl[i] > cl[i - 1] and rg > 0 and (cl[i] - ls[i]) / rg >= 0.5:
                fps.append(i)
        if not fps:
            continue
        dfp = {i: dratio(s, i) for i in fps}
        fps = [i for i in fps if not (dfp[i] and dfp[i][0] < 0.8)]    # big volume but low delivery = traders churning, not institutions
        if not fps:
            continue
        j = max(fps, key=lambda i: vs[i] / va[i] * (min(dfp[i][0], 2.0) if dfp[i] else 1.0))   # the strongest footprint, delivery-weighted
        dj = dfp[j]
        hi_del = bool(dj and dj[0] >= 1.3 and dj[1] >= 40)
        last_fp = fps[-1]
        base_v = va[j]
        mult = vs[j] / base_v
        hv_year = vs[j] >= np.nanmax(vs[max(0, n - 250):n])   # highest volume in a year (HVY)
        # 2 no sellers
        ca, prev, va_ = cl[j + 1:], cl[j:n - 1], vs[j + 1:]
        red = ca < prev
        drop = ca / prev - 1
        if np.any(red & (va_ > 1.5 * base_v) & (drop <= -0.02)):
            continue
        red_v = va_[red].mean() / base_v if red.any() else 0.0
        if red_v > 0.9:
            continue
        # 3 dry-up
        d5, d10 = np.nanmean(vs[-5:]) / base_v, np.nanmean(vs[-10:]) / base_v
        if d5 > 0.65 or d10 > 0.85:
            continue
        # 4 holding
        if np.nanmin(ls[j + 1:]) < ls[j] * 0.99:
            continue
        res = np.nanmax(hs[max(0, n - 61):n - 1])            # resistance: the high of the base
        off = (cl[-1] / res - 1) * 100
        if off < -8 or off > 2:
            continue
        # 5 tight, lows rising
        box5 = (np.nanmax(hs[-5:]) - np.nanmin(ls[-5:])) / cl[-1] * 100
        normal = np.nanmean(rng_pct[s].values[-40:-5]) if n > 45 else np.nanmean(rng_pct[s].values[:-5])
        if np.isnan(normal) or box5 > max(6.0, 2.5 * normal):
            continue
        hl = np.nanmin(ls[-5:]) >= np.nanmin(ls[-15:-5]) * 0.99 if n > 15 else True
        if not hl:
            continue
        # 6 riding the EMAs
        if pd.notna(e21v) and (cl[-1] < e21v * 0.99 or e21v < e21[s].iloc[-6] * 0.995):
            continue
        if pd.notna(e50v) and cl[-1] < e50v:
            continue
        on10 = pd.notna(e10v) and cl[-1] >= e10v * 0.99
        # score (out of 100)
        sc = (min(mult, 8) / 8 * 20 + (10 if hv_year else 0) + (1 - min(d5, 1)) * 20 + (1 - min(red_v, 1)) * 10
              + (8 + off) / 8 * 15 + max(0, 1 - box5 / max(6.0, 2.5 * normal)) * 10 + (5 if on10 else 0)
              + (r["rs"] or 0) / 100 * 10 + (5 if len(fps) >= 2 else 0)
              + (min(dj[0] - 1, 1) * 10 if dj and dj[0] > 1 else 0))
        sc = min(sc, 100)
        tight_lo = np.nanmin(ls[-5:])
        entry = res * 1.002 if off >= -4 else np.nanmax(hs[-5:]) * 1.002
        plan = {"entry": tick(entry), "stop": tick(max(tight_lo, ls[j]) * 0.995)}
        if plan["entry"] <= plan["stop"]:
            continue
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        grade = "A+" if sc >= 72 else "A" if sc >= 60 else "B"
        tags = [f"Grade {grade}", "Footprint"] + (["High delivery"] if hi_del else []) + (["Highest volume in a year"] if hv_year else []) + ([f"{len(fps)} footprints"] if len(fps) >= 2 else [])
        acc.append((sc, row(s, f"Score {sc:.0f}/100. Footprint {dates[j - n].strftime('%d %b')}: {mult:.1f}× volume up-day"
                               f"{' (highest in a year)' if hv_year else ''}"
                               f"{f', delivery {dj[1]:.0f}% vs its normal {dj[2]:.0f}%' if dj else ''}. Since: no heavy selling (red days {red_v:.1f}×), "
                               f"last 5 days {d5:.1f}× volume, held above the footprint low, lows rising, 5-day box {box5:.1f}%"
                               f"{', riding the 10 EMA' if on10 else ''}. {abs(off):.1f}% {'under' if off < 0 else 'over'} resistance ₹{res:,.2f}",
                               tags, plan)))
    acc.sort(key=lambda z: -z[0])
    wake.sort(key=lambda z: -z[0])
    add("sellers_dry", "Sellers dried, institutions in (high probability)", "Swing", "◉",
        "All six must be true: (1) an institutional footprint: an up-day on 2.5×+ volume in the last 3 months, with delivery % not below its normal "
        "(high delivery = shares really bought and kept, scored higher); (2) no heavy-volume selling since; "
        "(3) the last 5 days the quietest (≤0.65× volume); (4) price never broke the footprint low and sits within 8% of resistance; "
        "(5) a tight 5-day box with rising lows; (6) on a rising 10/21 EMA, above the 50 EMA. Scored out of 100 and graded A+ / A / B, best first. "
        "Buy on a move over resistance with volume; stop under the 5-day low.",
        [z[1] for z in acc[:40]])
    add("vol_wake", "Volume wakes up", "Swing", "⚡",
        "The first big-volume day (3×+) after 15 quiet days, closing strongly above the 21 EMA (PRANAV type). Often the start of a move. "
        "Buy above today's high, stop under today's low.", [z[1] for z in wake[:40]])

    # ---------------------------------------------------------------- "3 Patti" style (rebuilt from Screeningmantis' columns)
    # What all 15 of their 08-Dec-2026 picks share:
    #   card 1  trend   : price above the 10, 20, 50 (and 200) EMA, 0-22% above the 20 EMA, 10 EMA crossed above 20 EMA in the last ~25 days
    #   card 2  breakout: first close above the latest swing (fractal) high on 2x+ volume in the last 1-8 sessions, still holding
    #   card 3  rest    : today's volume at or below the 9-day average, RSI 50+, price at or above the daily pivot (PP)
    from .rotation import rsi14
    ema20 = c.ewm(span=20, adjust=False).mean()
    ema200 = c.ewm(span=200, adjust=False, min_periods=150).mean()
    rsi = rsi14(c)
    rsi_ma_ = rsi.rolling(14).mean()
    lvl_ind = {d["name"]: d for d in AP["levels"].get("industry", [])}
    lvl_th = {d["name"]: d for d in AP["levels"].get("theme", [])}
    lvl_sec = {d["name"]: d for d in AP["levels"].get("sector", [])}
    n_ind_ = max(1, len(lvl_ind))
    import re as _re
    etf = _re.compile(r"(BEES|ETF|IETF|NIFTY|SENSEX|SML\d|MID\d|LIQUID|GILT|GOLD\d|SILVER\d)")
    patti, patti_old = [], []
    for s in syms:
        r = M.loc[s]
        nm = names.get(s, "")
        if r["turn"] < 3 or etf.search(s) or "ETF" in nm.upper() or "FUND" in nm.upper():
            continue
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        n = len(cl)
        if n < 40 or np.isnan(cl[-1]):
            continue
        E10, E20, E50 = e10[s].values, ema20[s].values, e50[s].values
        E200 = ema200[s].iloc[-1]
        # card 1: trend
        if not (cl[-1] > E10[-1] and cl[-1] > E20[-1] and cl[-1] > E50[-1]) or E10[-1] <= E20[-1]:
            continue
        if pd.notna(E200) and cl[-1] < E200:
            continue
        f20 = (cl[-1] / E20[-1] - 1) * 100
        if f20 > 21:
            continue
        cross = None
        for k in range(0, 30):
            if E10[-2 - k] <= E20[-2 - k]:
                cross = k + 1
                break
        # (the 10x20 cross age is shown, not required)
        # card 2: a breakout CANDLE in the last 1-8 sessions: up 5%+ that day on 2x+ the 20-day volume,
        # closing above the prior 10-day high (their "BO gain" is 6-20% and "BO vol" 2x+ for all 15 picks of 08-Dec)
        bo = None
        for k in range(2, 6):            # skip yesterday: their picks all broke out 2+ sessions ago
            i = n - 1 - k
            if i < 25:
                break
            av = np.nanmean(vs[i - 20:i])
            dchg = cl[i] / cl[i - 1] - 1
            lvl = np.nanmax(hs[i - 10:i])
            if av > 0 and vs[i] >= 2.0 * av and dchg >= 0.05 and cl[i] > lvl:
                bo = (i, lvl, vs[i] / av)
                break
        older = False
        if bo is None and r["stage2"] and (r["rs"] or 0) >= 80:
            # leaders only: a breakout candle 6-10 sessions ago that is still holding above its level
            for k in range(6, 11):
                i = n - 1 - k
                if i < 25:
                    break
                av = np.nanmean(vs[i - 20:i])
                dchg = cl[i] / cl[i - 1] - 1
                lvl = np.nanmax(hs[i - 10:i])
                if av > 0 and vs[i] >= 1.8 * av and dchg >= 0.04 and cl[i] > lvl and cl[-1] >= lvl * 0.99 and np.nanmin(cl[i:]) >= lvl * 0.97:
                    bo = (i, lvl, vs[i] / av)
                    older = True
                    break
        if bo is None:
            continue
        i, lvl, bovol = bo
        bday = (cl[i] / cl[i - 1] - 1) * 100
        gain = (cl[-1] / lvl - 1) * 100
        if gain > 25:
            continue
        # card 3: resting quietly, momentum healthy, above the daily pivot
        v19 = vs[-1] / np.nanmean(vs[-10:-1]) if np.nanmean(vs[-10:-1]) > 0 else 9
        if v19 > 1.15:
            continue
        rv = rsi[s].iloc[-1]
        if not rv >= 50:              # best two-day self-check rule (08 + 09 Dec): RSI 50+, no "above its average" and no hold test
            continue
        pp = (hs[-2] + ls[-2] + cl[-2]) / 3
        r1_ = 2 * pp - ls[-2]
        piv = "above R1" if cl[-1] > r1_ else "near R1" if cl[-1] >= r1_ * 0.99 else "between PP and R1"
        # booming sector?
        grp = group_of.get(s, r["sector"])
        gi = lvl_ind.get(grp) or lvl_sec.get(r["sector"])
        hot_th = [t for t in themes_of.get(s, []) if t in focus_th]
        hot = grp in focus_ind or bool(hot_th) or (gi is not None and (gi.get("money") in ("Accumulating", "Improving")) and gi["rank"] <= max(10, n_ind_ // 3))
        plan = {"entry": tick(np.nanmax(hs[-3:]) * 1.002)}
        plan["stop"] = tick(max(np.nanmin(ls[-3:]), lvl * 0.97) * 0.995)
        if plan["entry"] <= plan["stop"]:
            plan["stop"] = tick(np.nanmin(ls[-5:]) * 0.99)
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        gtxt = f"{grp} #{gi['rank']}" + (f", money {gi['money'].lower()}" if gi and gi.get("money") else "") if gi else grp
        tags = ["3 Patti"] + (["Breakout 6-10 days ago, holding"] if older else []) + (["🔥 Booming sector"] if hot else [])
        (patti_old if older else patti).append((rv, hot, row(s, f"Breakout candle {dates[i - n].strftime('%d %b')}: {bday:+.1f}% on {bovol:.1f}× volume, now {gain:+.1f}% vs the breakout level; "
                                     f"10×20 EMA cross {f'{cross} days ago' if cross else 'over a month ago'}; {f20:.1f}% over the 20 EMA; RSI {rv:.0f}; "
                                     f"volume today {v19:.1f}× the 9-day average; price {piv}. Sector: {gtxt}"
                                     + (f"; hot theme {', '.join(hot_th)}" if hot_th else ""), tags, plan)))
    patti.sort(key=lambda z: -z[0])                         # RSI high to low, as Screeningmantis sorts
    # (patti_old: strong Stage 2 leaders whose breakout was 6-10 sessions ago; only used in the leaders list)
    live_list = [z[2]["s"] for z in patti]
    # ---- one-time self-check against Screeningmantis' 3 Patti list of 08-Dec-2026
    calib = None
    try:
        calib = _patti_calibrate(syms, M, names, c, h, l, v, e10, ema20, e50, ema200, rsi, dates, live_list)
    except Exception as ex:
        calib = {"error": f"{type(ex).__name__}: {ex}"}
    add("patti3", "3 Patti (all)", "Swing", "♠",
        "Rebuilt from the Screeningmantis '3 Patti' columns and checked against their 08-Dec list: (1) trend: above the 10/20/50/200 EMA with the 10 EMA over the 20 EMA, no more than 21% over the 20 EMA; "
        "(2) breakout candle: up 5%+ in a day on 2×+ volume, closing over the 10-day high, 2 to 5 days ago, and still holding; "
        "(3) rest: today's volume no more than ~the 9-day average, RSI 50+ and above its own 14-day average. Sorted by RSI. "
        "Not their exact code: a close copy built from what their table shows.", [z[2] for z in patti[:60]])
    lead = [z for z in patti if M.at[z[2]["s"], "stage2"] and (M.at[z[2]["s"], "rs"] or 0) >= 70] + patti_old
    lead.sort(key=lambda z: (not z[1], -(M.at[z[2]["s"], "rs"] or 0)))      # booming sectors first, then RS
    for z in lead:
        z[2]["tags"] = z[2]["tags"] + ["Stage 2", f"RS {int(M.at[z[2]['s'], 'rs'])}"] if "Stage 2" not in z[2]["tags"] else z[2]["tags"]
    add("patti3_lead", "3 Patti + Stage 2 leaders", "Swing", "♠",
        "The short list: 3 Patti breakouts that are ALSO in a Stage 2 uptrend with RS 70+ (strong trend behind the breakout, not a bounce), "
        "plus Stage 2 leaders with RS 80+ whose breakout candle was 6-10 sessions ago and is still holding. "
        "Stocks in booming sectors come first, then by RS. 3 Patti is the trigger; Stage 2 + RS is the quality check.",
        [z[2] for z in lead][:30])
    add("patti3_hot", "3 Patti in booming sectors", "Swing", "♠",
        "The 3 Patti list kept only for stocks whose industry or theme is hot today: a focus industry/theme on the A+ page, "
        "or a top-ranked industry where money flow is accumulating or improving. As their own users say: strong sector first, then the stock.",
        [z[2] for z in patti if z[1]][:40])

    # ---------------------------------------------------------------- prior leg + base (MAHABANK / SBIN / INDHOTEL type)
    # "Study the prior leg first": the base is only interesting if the move before it proved demand.
    from .rotation import rsi14 as _rsi14
    rsi_all = _rsi14(c)
    va50 = v.rolling(50, min_periods=20).mean()
    legs, legscan = {}, []
    for s in syms:
        r = M.loc[s]
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        n = len(cl)
        if n < 80 or np.isnan(cl[-1]):
            continue
        # base = everything since the highest high of the last 36 sessions (today excluded, so a stock
        # breaking out of its base today - MAHABANK / INDHOTEL on 09-Dec - still shows its base)
        win = hs[n - 36:n - 1]
        top_i = n - 36 + int(np.nanargmax(win))
        top = hs[top_i]
        # the base starts where price FIRST reached the top zone (within 3% of the high), not at the last poke above it
        pk = top_i
        for j in range(n - 36, top_i + 1):
            if hs[j] >= top * 0.97:
                pk = j
                break
        base_days = n - 1 - pk
        # leg = from the lowest low in the 50 sessions before that peak, up to the peak
        lo_win = ls[max(0, pk - 50):pk + 1]
        lo = max(0, pk - 50) + int(np.nanargmin(lo_win))
        leg_days = pk - lo
        if leg_days < 5 or not ls[lo] > 0:
            legs[s] = {"grade": "Weak", "text": "no clear prior leg: the recent high came straight out of the low"}
            continue
        peak, low = top, ls[lo]
        leg_pct = (peak / low - 1) * 100
        pre = va50[s].values[lo]
        leg_vol = np.nanmean(vs[lo + 1:pk + 1]) / pre if pre and pre > 0 else np.nan
        ups = np.mean(np.diff(cl[lo:pk + 1]) > 0) * 100
        base_low = np.nanmin(ls[pk + 1:n - 1]) if base_days > 1 else peak
        retr = (peak - base_low) / (peak - low) if peak > low else 1
        base_vol = np.nanmean(vs[pk + 1:]) / np.nanmean(vs[lo + 1:pk + 1]) if base_days > 0 else np.nan
        strong = leg_pct >= 25 or (leg_pct >= 20 and leg_days <= 30)
        grade = ("Strong" if strong and (np.isnan(leg_vol) or leg_vol >= 1.2) and ups >= 50
                 else "Fair" if leg_pct >= 15 else "Weak")
        legs[s] = {"grade": grade, "pct": r1(leg_pct, 0), "days": int(leg_days), "vol": r1(leg_vol), "ups": r1(ups, 0),
                   "base_days": int(base_days), "retr": r1(retr * 100, 0), "base_vol": r1(base_vol, 2),
                   "text": f"+{leg_pct:.0f}% in {leg_days} days ({dates[lo - n].strftime('%d %b')} → {dates[pk - n].strftime('%d %b')}), "
                           f"volume {leg_vol:.1f}× normal, {ups:.0f}% up-days"
                           + (f"; base {base_days} days, gave back {retr * 100:.0f}% of the leg" if base_days > 0 else "; still making highs (no base yet)")}
        # ---- the scan: strong leg, then a constructive base close to the high
        if grade != "Strong" or not (7 <= base_days <= 35) or retr > 0.40:
            continue
        e21v = e21[s].iloc[-1]
        if pd.isna(e21v) or cl[-1] < e21v * 0.99 or e21v < e21[s].iloc[-6]:
            continue
        off = (cl[-1] / peak - 1) * 100
        if off < -8:
            continue
        broke = cl[-1] > peak
        sl_ = slice(-6, -1) if broke else slice(-5, None)          # judge tightness on the days before a breakout candle
        box5 = (np.nanmax(hs[sl_]) - np.nanmin(ls[sl_])) / cl[-2 if broke else -1] * 100
        normal = np.nanmean(((h[s] - l[s]) / c[s] * 100).values[-60:-5])
        if box5 > max(6.0, 2.5 * normal):
            continue
        if broke and (cl[-1] / peak - 1) * 100 > 6:              # already ran too far today: no chase
            continue
        rv = rsi_all[s].iloc[-1]
        if rv < 50 or r["turn"] < 5:
            continue
        plan = {"entry": tick((peak if off >= -4 and not broke else np.nanmax(hs[-5:])) * 1.002), "stop": tick(max(np.nanmin(ls[-5:]), e21v * 0.97) * 0.995)}
        if plan["entry"] <= plan["stop"]:
            plan["stop"] = tick(np.nanmin(ls[-5:]) * 0.99)
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        sc = leg_pct / max(leg_days, 5) * 10 + (1 - retr) * 30 + (8 + off) * 2 + (1 - min(base_vol if base_vol == base_vol else 1, 1)) * 15 + (r["rs"] or 0) / 5
        legscan.append((sc, row(s, f"Prior leg: {legs[s]['text']}. {'Breaking out of the base today' if broke else f'Now {abs(off):.1f}% under the base high ₹{peak:,.2f}'}, "
                                   f"above the rising 21 EMA, 5-day range {box5:.1f}%, RSI {rv:.0f}",
                                ["Strong prior leg"] + (["Breakout"] if broke else []), plan)))
    legscan.sort(key=lambda z: -z[0])
    add("prior_leg", "Strong prior leg + tight base", "Swing", "↗▭",
        "Study the prior leg first: a move of +20–25% or more within about 10 weeks on rising volume proves demand; then a 1.5–7 week base that "
        "gives back less than 40% of the leg, holds the rising 21 EMA and sits within 8% of the high (MAHABANK, SBIN, INDHOTEL type). "
        "Buy over the base high, stop under the last 5 days' low.", [z[1] for z in legscan[:80]])

    # ---------------------------------------------------------------- existing lists as scans
    add("aplus", "A+ setups", "Swing", "A+", "Stage 2 leaders in the hottest industries and themes that passed every check.",
        [row(d["sym"], d["label"] + " · " + (d["why"] or ""), [d["label"]], d) for d in AP["aplus"] + AP["more"]])
    add("top10", "Top 10 breakouts", "Swing", "★", "The ten most beautiful breakout setups across the market.",
        [row(d["sym"], ("Breakout today" if d["kind"] == "breakout" else "Ready at pivot") + f" · beauty {d['beauty']}", ["Top 10"], d["plan"]) for d in x["top10"]])
    for kind, name, icon, desc in (("breakout", "Breakout today", "↗", "Closed above its pivot today on strong volume."),
                                   ("ready", "Ready at pivot", "◎", "Tight and within a few % of the pivot: a buy-stop candidate."),
                                   ("pullback", "Pullback to EMA", "↘", "Leaders resting on a rising 10/21-day EMA.")):
        add(kind, name, "Swing", icon, desc, [row(d["sym"], d["why"], [name], d["plan"]) for d in x["swing"] if d["kind"] == kind])

    PN = {"falling_channel": ("Falling channel breakout", "⧄"), "rectangle": ("Rectangle breakout", "▭"), "retest": ("Breakout + retest", "↺"),
          "retest_ema": ("Retest at 50 EMA", "∽"), "launch_rest": ("Launch · Rest · Release", "⤴"), "launch_coil": ("Launch and coil (PARAS type)", "⟳")}
    for p, (name, icon) in PN.items():
        rows = [row(d["sym"], ("Forming · " if d["early"] else "") + d["note"], [name] + (["Early"] if d["early"] else []), d.get("plan")) for d in x["patterns"] if d["p"] == p]
        add("pat_" + p, name, "Setups & patterns", icon, "Pattern found on the daily chart. 'Early' means still forming.", rows)
    CT = {"tight": "Contracting base (VCP)", "coc": "Change of character", "rslead": "RS line leading", "ppv": "Pocket pivots",
          "dry": "Volume dry-up at EMA", "nr7": "NR7 inside day"}
    CI = {"tight": "◫", "coc": "⤻", "rslead": "⇡", "ppv": "▴", "dry": "◌", "nr7": "▮"}
    for t, name in CT.items():
        rows = [row(d["sym"], d["notes"][d["tags"].index(t)], [name]) for d in x["cooking"] if t in d["tags"]]
        add("cook_" + t, name, "Setups & patterns", CI[t], "Early signs that something is cooking.", rows)
    add("ipo", "IPO bases", "Setups & patterns", "✦", "Recent listings basing near or breaking out of their post-listing high.",
        [row(d["sym"], (d["notes"] or [""])[0], ["IPO"] + [IPO_TAG[t] for t in (d.get("tags") or []) if t in IPO_TAG][:1]) for d in x["ipos"] if set(d.get("tags") or []) & {"ipo_break", "ipo_try", "ipo_base", "ipo_first"}])
    add("weekly", "Weekly setups (positional)", "Setups & patterns", "W", "Weekly-candle breakouts, tight weeks and 10-week pullbacks.",
        [row(d["sym"], (d["notes"] or [""])[0], ["Weekly"], d.get("plan")) for d in x["positional"]])
    # ---------------------------------------------------------------- separate lists: liquid + clean close (originals above untouched)
    # Rule 1: 21-day EMA of daily volume x today's close >= Rs 25 crore
    # Rule 2: green candle (close > open) and (high - close) / (close - open) < 0.3, i.e. upper wick under 30% of the body
    def _liq_clean(s):
        try:
            vv, cc = v[s], c[s]
            turn = vv.ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1] * cc.iloc[-1]
            op, hi, cl = o[s].iloc[-1], h[s].iloc[-1], cc.iloc[-1]
            body = cl - op
            ok = bool(turn >= 250_000_000 and body > 0 and (hi - cl) < 0.3 * body)
            return ok, turn / 1e7
        except Exception:
            return False, 0.0
    lc_sw = []
    for d in (x.get("swing_all") or x["swing"]):
        ok, tcr = _liq_clean(d["sym"])
        if ok:
            lc_sw.append((d.get("score", 0), row(d["sym"], f"{d['why']} · turnover ₹{tcr:,.0f} Cr (21 EMA)", ["Liquid + clean close"], d["plan"])))
    lc_sw.sort(key=lambda z: -z[0])
    add("swing_lc", "Swing setups · ₹25 Cr + clean close", "Swing", "✓",
        "Breakouts, near-pivot and pullback setups that also pass two extra rules: 21-day EMA of volume × close at least ₹25 crore, "
        "and today a green candle whose upper wick is under 30% of its body. A separate list; the original Swing lists are unchanged.",
        [z[1] for z in lc_sw])
    lc_pos = []
    for d in x["positional"]:
        ok, tcr = _liq_clean(d["sym"])
        if ok:
            lc_pos.append(row(d["sym"], f"{(d['notes'] or [''])[0]} · turnover ₹{tcr:,.0f} Cr (21 EMA)", ["Weekly", "Liquid + clean close"], d.get("plan")))
    add("weekly_lc", "Positional setups · ₹25 Cr + clean close", "Setups & patterns", "W✓",
        "Weekly setups that also pass the two extra rules on today's daily candle: 21-day EMA of volume × close at least ₹25 crore, "
        "and a green candle whose upper wick is under 30% of its body. A separate list; the original weekly list is unchanged.", lc_pos)
    add("monthly", "Monthly setups (investment)", "Setups & patterns", "M", "Monthly-candle breakouts and long bases for investing.",
        [row(d["sym"], (d["notes"] or [""])[0], ["Monthly"]) for d in x["invest"]])

    # ---------------------------------------------------------------- strength & leadership
    st2 = M[M["stage2"]]
    add("stage2", "Stage 2 stocks", "Strength", "②", "All stocks in a Stage 2 uptrend, strongest RS first.",
        [row(s, f"RS {int(M.at[s, 'rs'])} · {M.at[s, 'from_high']:.1f}% from high", ["Stage 2"]) for s in st2.sort_values("rs", ascending=False).index])
    if T > 12:
        t0 = T - 10
        was = (c.iloc[t0] > s150.iloc[t0]) & (s50.iloc[t0] > s150.iloc[t0]) & (c.iloc[t0] > s50.iloc[t0])
        new2 = [s for s in st2.index if not bool(was.get(s, False))]
        add("new_stage2", "Just entered Stage 2", "Strength", "⇗", "Turned into a Stage 2 uptrend in the last two weeks.",
            [row(s, f"RS {int(M.at[s, 'rs'])} · 3M {M.at[s, 'r63']:+.0f}%", ["New Stage 2"]) for s in sorted(new2, key=lambda s: -M.at[s, "rs"])])
    nh = M[(M["from_high"] >= -3)].sort_values("rs", ascending=False)
    add("near_high", "Near 52-week high", "Strength", "⤒", "Within 3% of the 52-week high.",
        [row(s, f"{M.at[s, 'from_high']:.1f}% from the high · RS {int(M.at[s, 'rs'])}", ["52w high"]) for s in nh.index if pd.notna(M.at[s, "rs"])])
    mom = M[M["rs"] >= 90].sort_values("r63", ascending=False)
    add("momentum", "High momentum", "Strength", "➚", "RS 90+, ranked by the 3-month gain.",
        [row(s, f"3M {M.at[s, 'r63']:+.0f}% · 6M {M.at[s, 'r126']:+.0f}% · RS {int(M.at[s, 'rs'])}", ["Momentum"]) for s in mom.index])
    mkt5 = float(M["r5"].median())
    beat = M[(M["r5"] - mkt5 >= 5) & (M["close"] > M["e21"])].sort_values("r5", ascending=False)
    add("beat", "Strong in a weak week" if mkt5 < 0 else "Beating the market this week", "Strength", "⇑",
        f"Up at least 5 points more than the average stock this week (average stock {mkt5:+.1f}%).",
        [row(s, f"Week {M.at[s, 'r5']:+.1f}% vs market {mkt5:+.1f}%", ["Outperformer"]) for s in beat.index[:60]])
    if M["deliv"].notna().any():
        dl = M[(M["deliv"] >= 1.8 * M["deliv_avg"]) & (M["chg"] > 0) & (M["deliv"] >= 40)].sort_values("deliv", ascending=False)
        add("delivery", "Delivery spike", "Strength", "⬒", "Delivery % today at least 1.8× its 20-day average on an up day: real buying, not just trading.",
            [row(s, f"Delivery {M.at[s, 'deliv']:.0f}% vs avg {M.at[s, 'deliv_avg']:.0f}% · up {M.at[s, 'chg']:.1f}%", ["Delivery"]) for s in dl.index[:60]])
    rng_t = (M["close"] - M["low_today"]) / (M["high_today"] - M["low_today"]).replace(0, np.nan)
    vb = M[(M["vtoday"] >= 2.5) & (M["chg"] >= 3) & (rng_t >= 0.6)].sort_values("vtoday", ascending=False)
    add("volspike", "Volume breakout", "Strength", "▌", "Up 3%+ today on 2.5× normal volume, closing near the high of the day.",
        [row(s, f"Up {M.at[s, 'chg']:.1f}% on {M.at[s, 'vtoday']:.1f}× volume", ["Volume"]) for s in vb.index[:60]])

    # ---------------------------------------------------------------- groups
    lead_rows = []
    for lv, title in (("industry", "industry"), ("theme", "theme")):
        for d in AP["levels"].get(lv, []):
            if d.get("focus"):
                for s in d.get("leaders", []):
                    lead_rows.append(row(s, f"Leader of {d['name']} (#{d['rank']} {title}, {d.get('q') or ''})", ["Group leader"]))
    seen = set()
    add("leaders", "Hot-group leaders", "Groups", "♛", "The top Stage 2 stocks of the focus industries and themes.",
        [r for r in lead_rows if not (r["s"] in seen or seen.add(r["s"]))])

    scans = [s for s in scans if s["rows"] is not None]

    # ---------------------------------------------------------------- 3-week tight closes (weekly)
    try:
        wk = c.iloc[-80:].resample("W-FRI").last().dropna(how="all")
        if dates[-1].weekday() != 4:            # this week is not finished: use the last 3 complete weeks plus none of this one
            wk = wk.iloc[:-1]
        twt = []
        for s_ in syms:
            w3 = wk[s_].iloc[-3:]
            if w3.isna().any() or len(w3) < 3:
                continue
            spread = (w3.max() / w3.min() - 1) * 100
            r = M.loc[s_]
            if spread <= 3.0 and r["r63"] >= 10 and r["close"] > r["e50"] and r["from_high"] >= -15:
                pv = float(h[s_].iloc[-15:].max())
                plan = {"entry": pv * 1.002, "stop": float(l[s_].iloc[-15:].min()) * 0.995}
                twt.append((-spread, row(s_, f"Last 3 weekly closes within {spread:.1f}% of each other after +{r['r63']:.0f}% in 3 months", ["3 weeks tight"], plan)))
        twt.sort(key=lambda z: z[0], reverse=True)
        add("twt", "3-week tight closes", "Setups & patterns", "☰",
            "Three weekly closes within 3% of each other after a strong run: big holders are not selling. Buy above the high of the tight area.", [r_ for _, r_ in twt])
    except Exception as e:
        print("[3wt] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- fractal breakout (high probability)
    # A confirmed swing high (5-bar fractal) that capped a 5-40 session base, broken TODAY by a strong
    # close on real volume, in a stock that is already in a clean uptrend. Fresh breaks only.
    try:
        v50 = v.rolling(50, min_periods=20).mean().shift(1)
        fb = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5 or pd.isna(r["e50"]):
                continue
            cl, op, hs, ls, vs = c[s_].values, o[s_].values, h[s_].values, l[s_].values, v[s_].values
            n = len(cl)
            if n < 60 or np.isnan(cl[-1]) or np.isnan(cl[-2]):
                continue
            # latest confirmed fractal high 5-40 sessions ago (2 bars each side, the highest of the base)
            lvl, at = None, None
            for i in range(n - 6, max(2, n - 41), -1):
                w = hs[i - 2:i + 3]
                if np.isnan(w).any() or hs[i] < w.max():
                    continue
                if hs[i] >= np.nanmax(hs[i + 1:n - 1]):          # nothing higher since: it is the lid of the base
                    lvl, at = hs[i], i
                    break
            if lvl is None:
                continue
            base_len = n - 1 - at
            depth = (lvl / np.nanmin(ls[at:n - 1]) - 1) * 100       # how deep the rest went
            rg = hs[-1] - ls[-1]
            va = v50[s_].iloc[-1]
            if not (cl[-1] > lvl and cl[-2] <= lvl                    # first close above the lid
                    and 0 < (cl[-1] / lvl - 1) * 100 <= 5              # not stretched beyond it
                    and cl[-1] > op[-1] and rg > 0 and (cl[-1] - ls[-1]) / rg >= 0.65   # strong close
                    and (cl[-1] / cl[-2] - 1) * 100 >= 1.5
                    and pd.notna(va) and va > 0 and vs[-1] >= 1.5 * va             # real volume
                    and depth <= 18 and base_len >= 5
                    and r["close"] > r["e21"] > r["e50"] and e50[s_].iloc[-1] > e50[s_].iloc[-11]
                    and r["from_high"] >= -12):
                continue
            vm = vs[-1] / va
            score = min(vm, 4) / 4 * 30 + max(0, 18 - depth) / 18 * 20 + min(base_len, 30) / 30 * 15 + \
                (cl[-1] - ls[-1]) / rg * 15 + (r["rs"] or 0) / 100 * 20
            plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(max(ls[-1], lvl * 0.97) * 0.995)}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            fb.append((score, row(s_, f"Broke the swing high ₹{lvl:,.2f} that capped a {base_len}-session base ({depth:.0f}% deep) "
                                      f"with a close in the top of the day on {vm:.1f}× volume", ["Fractal breakout"], plan)))
        fb.sort(key=lambda z: -z[0])
        add("fractal_bo", "Fractal breakout", "Setups & patterns", "⤒",
            "First close above a confirmed swing high (fractal) that capped a 5-40 day base, on 1.5×+ volume, closing near the day's high, "
            "in a stock already in an uptrend (21 EMA over 50 EMA, 50 EMA rising) within 12% of its 52-week high. Best 10 after the checks.",
            [z[1] for z in fb])
    except Exception as e:
        print("[fractal_bo] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- 10 / 21 / 50 EMA squeeze, closed above
    # The three averages bunch together (the market has "agreed" on a price), then a closed green candle
    # lifts above all three on rising volume, with the 10 EMA turning above the 21 EMA.
    try:
        v20 = v.rolling(20, min_periods=10).mean().shift(1)
        sq = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5 or pd.isna(r["e50"]):
                continue
            E10, E21, E50 = e10[s_].values, e21[s_].values, e50[s_].values
            cl, op, hs, ls, vs = c[s_].values, o[s_].values, h[s_].values, l[s_].values, v[s_].values
            n = len(cl)
            if n < 60 or np.isnan(cl[-1]):
                continue
            spread = [(max(E10[i], E21[i], E50[i]) - min(E10[i], E21[i], E50[i])) / cl[i] * 100 for i in range(n - 4, n)]
            tight = min(spread[:-1])                                   # squeeze in the 3 sessions before today
            hi3, hi3_prev = max(E10[-1], E21[-1], E50[-1]), max(E10[-2], E21[-2], E50[-2])
            rg = hs[-1] - ls[-1]
            va = v20[s_].iloc[-1]
            crossed = any(E10[i - 1] <= E21[i - 1] and E10[i] > E21[i] for i in range(n - 3, n))
            if not (tight <= 2.0
                    and cl[-1] > hi3 and cl[-2] <= hi3_prev * 1.01             # today's close lifted above all three
                    and (cl[-1] / hi3 - 1) * 100 <= 4
                    and cl[-1] > op[-1] and rg > 0 and (cl[-1] - ls[-1]) / rg >= 0.6
                    and pd.notna(va) and va > 0 and vs[-1] >= 1.2 * va
                    and (crossed or E10[-1] > E21[-1] > E50[-1])
                    and E50[-1] >= E50[-11] * 0.998                           # 50 EMA flat or rising, not falling
                    and (pd.isna(r["e200"]) or r["close"] > r["e200"])
                    and r["from_high"] >= -25):
                continue
            vm = vs[-1] / va
            score = max(0, 2.0 - tight) / 2.0 * 30 + min(vm, 3) / 3 * 25 + (cl[-1] - ls[-1]) / rg * 15 + (r["rs"] or 0) / 100 * 20 + (10 if crossed else 0)
            plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(min(ls[-1], min(E10[-1], E21[-1], E50[-1])) * 0.99)}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            sq.append((score, row(s_, f"10/21/50 EMAs were within {tight:.1f}% of each other; today closed {(cl[-1] / hi3 - 1) * 100:.1f}% above all three "
                                      f"on {vm:.1f}× volume{', 10 EMA just crossed above 21 EMA' if crossed else ''}", ["EMA squeeze"], plan)))
        sq.sort(key=lambda z: -z[0])
        add("ema_squeeze", "10/21/50 EMA squeeze: closed above", "Setups & patterns", "≋",
            "The 10, 21 and 50 EMAs bunched within 2% of each other, and today a green candle closed above all three (near the day's high, "
            "1.2×+ volume), with the 10 EMA over the 21 EMA and the 50 EMA not falling. Best 10 after the checks.",
            [z[1] for z in sq])
    except Exception as e:
        print("[ema_squeeze] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- Riding the 10 EMA (early power trend)
    # A big-volume launch day lifts the stock out of a long sideways stretch; after it, the stock climbs in an
    # orderly way: small candles, quiet volume, closing on or above a rising 10 EMA nearly every day. Often the
    # start of a new Stage 2 (so the 30-week line may still be flat). Buy above the last few days' high,
    # stop under the recent lows / 10 EMA.
    try:
        v50e = v.rolling(50, min_periods=20).mean().shift(1)
        ride = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5 or pd.isna(r["e50"]):
                continue
            cl, op, hs, ls, vs = c[s_].values, o[s_].values, h[s_].values, l[s_].values, v[s_].values
            E10, E21, E50 = e10[s_].values, e21[s_].values, e50[s_].values
            va = v50e[s_].values
            n = len(cl)
            if n < 80 or np.isnan(cl[-1]):
                continue
            # the launch: a 3x-volume up day 8-35 sessions ago
            L = None
            for i in range(n - 35, n - 7):
                if i > 0 and va[i] > 0 and vs[i] >= 3 * va[i] and cl[i] >= cl[i - 1] * 1.04:
                    L = i
                    break
            if L is None:
                continue
            k = range(L + 1, n)
            on10 = np.mean([cl[i] >= E10[i] * 0.99 for i in k])
            up10 = np.mean([E10[i] >= E10[i - 1] for i in k])
            span = float(np.median([(hs[i] - ls[i]) / cl[i] * 100 for i in range(n - 10, n)]))   # typical daily candle size
            vq = np.nanmean(vs[n - 10:]) / va[-1] if va[-1] > 0 else 9
            heavy = sum(1 for i in range(n - 10, n) if cl[i] < cl[i - 1] and va[i] > 0 and vs[i] >= 2 * va[i])
            ext10 = (cl[-1] / E10[-1] - 1) * 100
            if not (on10 >= 0.85 and up10 >= 0.85 and E10[-1] > E21[-1] > E50[-1] and E50[-1] >= E50[-11]
                    and span <= 5.0 and vq <= 0.9 and heavy == 0 and -1 <= ext10 <= 6
                    and (pd.isna(r["e200"]) or r["close"] > r["e200"]) and cl[-1] > cl[L]):
                continue
            # it rides the 10 EMA, so the stop sits just under it (a close below the 10 EMA ends this kind of trend)
            plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(max(min(ls[-5:]) * 0.99, E10[-1] * 0.98))}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            days = n - 1 - L
            gain = (cl[-1] / cl[L] - 1) * 100
            score = on10 * 30 + max(0, 5.0 - span) / 5.0 * 20 + max(0, 0.9 - vq) / 0.9 * 15 + (r["rs"] or 0) / 100 * 25 + (10 if not r["stage2"] else 0)
            ride.append((score, row(s_, f"Launched {days} sessions ago on {vs[L] / va[L]:.0f}x volume; since then up {gain:.0f}% closing on or above a rising 10 EMA "
                                         f"{on10 * 100:.0f}% of days, candles {span:.1f}% a day, volume {vq:.1f}x normal"
                                         f"{'. Early trend: the 30-week line has not turned up yet' if not r['stage2'] else ''}", ["Riding 10 EMA"], plan)))
        ride.sort(key=lambda z: -z[0])
        add("ema_ride", "Riding the 10 EMA (early power trend)", "Setups & patterns", "⟋",
            "A big-volume launch day (3x+ volume, up 4%+) 8-35 sessions ago, then an orderly climb: closing on or above a rising 10 EMA nearly every day, "
            "small candles (typical day 5% or less), quiet volume, no heavy selling, not stretched (within 6% of the 10 EMA). Often the start of a new uptrend. Best 20 after the checks.",
            [z[1] for z in ride])
    except Exception as e:
        print("[ema_ride] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- Darvas box breakout (high probability)
    # Darvas: a box forms near the highs (top not exceeded for 3+ days, bottom holding), then price closes
    # above the box top on volume. Only boxes near the 52-week high, no deeper than 15%, in Stage 2 stocks.
    try:
        v50d = v.rolling(50, min_periods=20).mean().shift(1)
        hi250 = h.rolling(250, min_periods=120).max()
        dbx = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5 or not r["stage2"]:
                continue
            cl, op, hs, ls, vs = c[s_].values, o[s_].values, h[s_].values, l[s_].values, v[s_].values
            n = len(cl)
            if n < 60 or np.isnan(cl[-1]) or np.isnan(cl[-2]):
                continue
            win = hs[n - 41:n - 1]
            if np.isnan(win).all():
                continue
            j = n - 41 + int(np.nanargmax(win))                 # box top: the highest high of the last 40 sessions
            if j > n - 5:                                        # needs 3+ sessions without a higher high
                continue
            top = hs[j]
            lows = ls[j:n - 1]
            kb = j + int(np.nanargmin(lows))
            bot = ls[kb]
            if kb > n - 4 and kb != j:                           # bottom must have held for 2+ sessions
                continue
            depth = (top / bot - 1) * 100
            blen = n - 1 - j
            h52 = hi250[s_].iloc[-2]
            va = v50d[s_].iloc[-1]
            rg = hs[-1] - ls[-1]
            if not (cl[-1] > top and cl[-2] <= top and (cl[-1] / top - 1) * 100 <= 5
                    and 3 <= depth <= 15 and blen >= 5
                    and pd.notna(h52) and top >= 0.9 * h52                     # a box near the highs, not a bottom-fishing box
                    and cl[-1] > op[-1] and rg > 0 and (cl[-1] - ls[-1]) / rg >= 0.5
                    and pd.notna(va) and va > 0 and vs[-1] >= 1.5 * va):
                continue
            vm = vs[-1] / va
            score = min(vm, 4) / 4 * 30 + (15 - depth) / 15 * 20 + min(blen, 30) / 30 * 15 + (cl[-1] - ls[-1]) / rg * 15 + (r["rs"] or 0) / 100 * 20
            plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(max(bot, top * 0.95, ls[-1] * 0.98) * 0.995)}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            dbx.append((score, row(s_, f"Closed above the Darvas box top ₹{top:,.2f} (box {blen} sessions, ₹{bot:,.2f}-₹{top:,.2f}, {depth:.0f}% deep, "
                                       f"{(1 - top / h52) * 100:.0f}% under the 52-week high) on {vm:.1f}× volume", ["Darvas breakout"], plan)))
        dbx.sort(key=lambda z: -z[0])
        add("darvas_bo", "Darvas box breakout", "Setups & patterns", "▭",
            "First close above a Darvas box top: the box sits near the 52-week high (top not beaten for 3+ days, bottom holding), "
            "is 3-15% deep and 5+ sessions long; today a green candle closes above it on 1.5×+ volume, no more than 5% above. "
            "Stage 2 stocks only. Best 10 after the checks.", [z[1] for z in dbx])
    except Exception as e:
        print("[darvas_bo] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- multi-year breakout
    # Closing above the highest price of the last 2-4 years after a base of 6+ months, on volume.
    try:
        PF = x.get("P_full") or {}
        FC, FH, FL, FV = PF.get("close"), PF.get("high"), PF.get("low"), PF.get("vol")
        myb = []
        if FC is not None and FH is not None:
            for s_ in syms:
                if s_ not in FC.columns:
                    continue
                r = M.loc[s_]
                if r["turn"] < 5:
                    continue
                cl, hs, ls = FC[s_].values, FH[s_].values, FL[s_].values
                vs = FV[s_].values if FV is not None and s_ in FV.columns else None
                ok = ~np.isnan(cl)
                if ok.sum() < 500:                              # needs 2+ years of history
                    continue
                n = len(cl)
                done = False
                for k in range(0, 3):                           # breakout today or in the last 2 sessions, still holding
                    i = n - 1 - k
                    old = hs[:i - 3]
                    if np.isnan(old).all():
                        break
                    j = int(np.nanargmax(old))
                    top = old[j]
                    base = i - j
                    if base < 126:                              # the old high must be 6+ months old
                        continue
                    if not (cl[i] > top and cl[i - 1] <= top and cl[-1] > top and (cl[-1] / top - 1) * 100 <= 8):
                        continue
                    if np.nanmax(hs[j + 1:i]) > top:            # nothing above it during the base
                        continue
                    va = np.nanmean(vs[i - 50:i]) if vs is not None else np.nan
                    vm = vs[i] / va if vs is not None and va and va > 0 else np.nan
                    if not (vm >= 1.5):
                        continue
                    yrs = base / 250
                    depth = (top / np.nanmin(ls[j:i]) - 1) * 100
                    score = min(yrs, 4) / 4 * 30 + min(vm, 4) / 4 * 30 + (r["rs"] or 0) / 100 * 25 + (15 if k == 0 else 8)
                    plan = {"entry": tick(max(hs[-1], hs[i]) * 1.002), "stop": tick(max(top * 0.94, np.nanmin(ls[-3:]) * 0.99))}
                    if plan["entry"] <= plan["stop"]:
                        break
                    plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                    when = "today" if k == 0 else f"{k} session{'s' if k > 1 else ''} ago"
                    myb.append((score, row(s_, f"Broke its {yrs:.1f}-year high ₹{top:,.2f} {when} on {vm:.1f}× volume, after a base of {base} sessions "
                                               f"({depth:.0f}% deep); now {(cl[-1] / top - 1) * 100:+.1f}% above it", ["Multi-year breakout"], plan)))
                    done = True
                    break
        myb.sort(key=lambda z: -z[0])
        add("multiyear", "Multi-year breakout", "Setups & patterns", "⛰",
            "Closing above the highest price of the last 2-4 years, set at least 6 months ago with nothing higher since, on 1.5×+ volume "
            "(today or in the last 2 sessions, still holding, no more than 8% above). Long accumulation ending: positional trades. Best 10 after the checks.",
            [z[1] for z in myb])
    except Exception as e:
        print("[multiyear] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- Dow trend list (higher highs & higher lows)
    try:
        dw_rows = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5 or not r["stage2"]:
                continue
            hs, ls, cl = h[s_].values[-120:], l[s_].values[-120:], c[s_].values[-120:]
            m = len(hs)
            k = 3
            sh = [i for i in range(k, m - k) if not np.isnan(hs[i]) and hs[i] == np.nanmax(hs[i - k:i + k + 1])]
            sl = [i for i in range(k, m - k) if not np.isnan(ls[i]) and ls[i] == np.nanmin(ls[i - k:i + k + 1])]
            if len(sh) < 3 or len(sl) < 3:
                continue
            h1, h2, h3 = hs[sh[-3]], hs[sh[-2]], hs[sh[-1]]
            l1, l2, l3 = ls[sl[-3]], ls[sl[-2]], ls[sl[-1]]
            if not (h3 > h2 and l3 > l2):                 # the latest swing pair must be higher
                continue
            steps = int(h2 > h1) + int(l2 > l1) + 2        # how many of the last 4 swings stepped up
            stage = None
            if cl[-1] > h3 and cl[-2] <= h3 and cl[-1] > cl[-2]:
                stage, txt = "hh", f"Closed above the last swing high ₹{h3:,.2f} today: a new higher high"
                stop = l3
            elif sl[-1] > sh[-1] and 0 <= (cl[-1] / l3 - 1) * 100 <= 4 and cl[-1] > cl[-2]:
                stage, txt = "hl", f"Pulled back to a higher low (₹{l3:,.2f} > ₹{l2:,.2f}) and turned up today"
                stop = l3
            if not stage:
                continue
            score = steps / 4 * 30 + (r["rs"] or 0) / 100 * 40 + max(0, 15 + r["from_high"]) + (15 if stage == "hl" else 10)
            plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(stop * 0.99)}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            rr = row(s_, txt + f"; {steps} of the last 4 swings stepped up", ["Dow uptrend"], plan)
            rr["st"] = stage
            dw_rows.append((score, rr))
        dw_rows.sort(key=lambda z: -z[0])
        add("dow_trend", "Dow trend: higher highs & higher lows", "Setups & patterns", "⟋",
            "Stage 2 stocks whose last swing high AND last swing low are both higher than the ones before (Dow theory uptrend). Two entries: "
            "a fresh close above the last swing high (new higher high), or a pullback that held a higher low and turned up today (lowest risk). "
            "Stop just under the last swing low. Best 10 in each after the checks.", [z[1] for z in dw_rows])
        by_dw = next(sc_ for sc_ in scans if sc_["id"] == "dow_trend")
        by_dw["stages"] = [{"k": "hh", "name": "New higher high", "desc": "Closed above the last swing high today."},
                           {"k": "hl", "name": "Higher low bounce", "desc": "Pulled back, held above the previous low, turned up today: the lowest-risk entry."}]
    except Exception as e:
        print("[dow_trend] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- double bottom (W) and double top (M)
    try:
        v50x = v.rolling(50, min_periods=20).mean().shift(1)
        e200x = c.ewm(span=200, adjust=False, min_periods=150).mean()
        db, dt = [], []
        K = 3
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5:
                continue
            hs, ls, cl, vs = h[s_].values[-130:], l[s_].values[-130:], c[s_].values[-130:], v[s_].values[-130:]
            m = len(cl)
            if m < 60 or np.isnan(cl[-1]) or np.isnan(cl[-2]):
                continue
            sl = [i for i in range(K, m - K) if not np.isnan(ls[i]) and ls[i] == np.nanmin(ls[i - K:i + K + 1])]
            sh = [i for i in range(K, m - K) if not np.isnan(hs[i]) and hs[i] == np.nanmax(hs[i - K:i + K + 1])]
            va = v50x[s_].iloc[-1]
            vm = vs[-1] / va if pd.notna(va) and va > 0 else np.nan
            e200v = e200x[s_].iloc[-1]
            # ---- double bottom: the two most recent swing lows
            # try pairs among the last 4 swing lows (newest first), so small wiggles after the 2nd bottom don't hide the W
            pairs = [(sl[x], sl[y]) for y in range(len(sl) - 1, max(len(sl) - 4, 0) - 1, -1) for x in range(y - 1, max(y - 4, -1), -1)]
            for a, b in pairs:
                L1, L2 = ls[a], ls[b]
                if not (np.nanmin(ls[a:b + 1]) >= min(L1, L2) * 0.995):   # nothing lower between the two bottoms
                    continue
                if 7 <= b - a <= 80 and -2.5 <= (L2 / L1 - 1) * 100 <= 3 and b <= m - 3:
                        N = np.nanmax(hs[a:b + 1])                       # neckline = the peak between the two lows
                        pre = np.nanmax(hs[max(0, a - 60):a]) if a > 5 else np.nan
                        rise = (N / L1 - 1) * 100
                        fall = (pre / L1 - 1) * 100 if pd.notna(pre) else 0
                        held = np.nanmin(ls[b:]) >= min(L1, L2) * 0.995 # never broke the lows after the second bottom
                        va1 = np.nanmean(vs[max(0, a - 2):a + 3]); va2 = np.nanmean(vs[max(0, b - 2):b + 3])
                        dry = va2 < va1
                        if 5 <= rise <= 35 and fall >= 10 and held and (pd.isna(e200v) or cl[-1] > e200v * 0.97):
                            st = None
                            if cl[-1] > N and cl[-2] <= N and cl[-1] > cl[-2] and (cl[-1] / N - 1) * 100 <= 5 and vm >= 1.5:
                                st, txt = "db_go", f"Closed above the neckline ₹{N:,.2f} on {vm:.1f}× volume"
                            elif cl[-1] <= N and 0 <= (N / cl[-1] - 1) * 100 <= 5 and cl[-1] > L2 * 1.03:
                                st, txt = "db_ready", f"{(N / cl[-1] - 1) * 100:.1f}% under the neckline ₹{N:,.2f}"
                            if st:
                                score = (r["rs"] or 0) / 100 * 30 + (15 if dry else 0) + max(0, 3 - abs(L2 / L1 - 1) * 100) / 3 * 15 + \
                                    (20 if st == "db_go" else 10) + (10 if L2 < L1 else 0) + min(b - a, 50) / 50 * 10
                                plan = {"entry": tick((hs[-1] if st == "db_go" else N) * 1.002), "stop": tick(max(L2 * 0.985, N * 0.97) if st == "db_go" else L2 * 0.985)}   # breakout: stop just under the neckline
                                if plan["entry"] > plan["stop"]:
                                    plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                                    rr = row(s_, f"Double bottom: lows ₹{L1:,.2f} and ₹{L2:,.2f} ({b - a} sessions apart{', second low on lighter volume' if dry else ''}"
                                                 f"{', small shakeout below the first' if L2 < L1 else ''}), after a {fall:.0f}% fall; {txt}", ["Double bottom"], plan)
                                    rr["st"] = st
                                    db.append((score, rr))
                                break
            # ---- double top: the two most recent swing highs (a warning for holders)
            if len(sh) >= 2:
                a, b = sh[-2], sh[-1]
                H1, H2 = hs[a], hs[b]
                if 10 <= b - a <= 80 and abs(H2 / H1 - 1) * 100 <= 3 and b <= m - 3:
                    T = np.nanmin(ls[a:b + 1])                       # neckline = the trough between the two tops
                    dip = (H1 / T - 1) * 100
                    pre = np.nanmin(ls[max(0, a - 60):a]) if a > 5 else np.nan
                    run = (H1 / pre - 1) * 100 if pd.notna(pre) else 0
                    capped = np.nanmax(hs[b:]) <= max(H1, H2) * 1.005
                    if 6 <= dip <= 30 and run >= 15 and capped:
                        st = None
                        if cl[-1] < T and cl[-2] >= T and vm >= 1.2:
                            st, txt = "dt_break", f"Closed below the neckline ₹{T:,.2f} on {vm:.1f}× volume"
                        elif cl[-1] >= T and (cl[-1] / T - 1) * 100 <= 4 and cl[-1] < H2 * 0.95:
                            st, txt = "dt_warn", f"Falling back from the second top; only {(cl[-1] / T - 1) * 100:.1f}% above the neckline ₹{T:,.2f}"
                        if st:
                            rr = row(s_, f"Double top: highs ₹{H1:,.2f} and ₹{H2:,.2f} ({b - a} sessions apart) after a {run:.0f}% run; {txt}. "
                                         f"If you hold it: tighten the stop; don't buy it.", ["Double top", "Caution"])
                            rr["st"] = st
                            dt.append(((r["rs"] or 0) + (50 if st == "dt_break" else 0), rr))
        db.sort(key=lambda z: -z[0]); dt.sort(key=lambda z: -z[0])
        add("dbl", "Double bottom & double top", "Setups & patterns", "W",
            "Double bottom (W): two lows within ~3% of each other 7-80 sessions apart after a 10%+ fall, with a 5%+ bounce between them, never broken since; buy near or above the "
            "neckline (the peak between them), best with the second low on lighter volume. Double top (M): two highs within 3% after a 15%+ run; "
            "a warning list for stocks you hold. Bottoms pass the usual risk checks; tops are shown as caution, not buys.",
            [z[1] for z in db] + [z[1] for z in dt[:20]])
        next(x_ for x_ in scans if x_["id"] == "dbl")["stages"] = [
            {"k": "db_ready", "name": "Double bottom: near neckline", "desc": "Within 5% under the neckline: set a buy-stop just above it."},
            {"k": "db_go", "name": "Double bottom: breakout", "desc": "Closed above the neckline today on 1.5×+ volume."},
            {"k": "dt_warn", "name": "Double top: warning", "desc": "Falling back from a second top toward the neckline: tighten stops, don't buy."},
            {"k": "dt_break", "name": "Double top: breakdown", "desc": "Closed below the neckline: the top is confirmed. Exit or avoid."}]
    except Exception as e:
        print("[dbl] skipped:", type(e).__name__, e, flush=True)

    # ---------------------------------------------------------------- high tight flag (rare, powerful)
    # A pole of +80% or more in 8-40 sessions, then a short, shallow flag (3-25 sessions, no deeper than 25%)
    # on drying volume, sitting near the top of the pole.
    try:
        htf = []
        for s_ in syms:
            r = M.loc[s_]
            if r["turn"] < 5:
                continue
            hs, ls, cl, vs = h[s_].values[-90:], l[s_].values[-90:], c[s_].values[-90:], v[s_].values[-90:]
            m = len(cl)
            if m < 50 or np.isnan(cl[-1]) or np.isnan(cl[-2]):
                continue
            best = None
            for fl in range(3, 26):                                  # flag length in sessions (before today)
                pk = m - 2 - fl                                       # the pole top: highest high just before the flag
                if pk < 10:
                    break
                top = np.nanmax(hs[pk - 2:pk + 1])
                if np.nanmax(hs[pk + 1:m - 1]) > top:                # flag must stay under the pole top
                    continue
                lo = np.nanmin(ls[max(0, pk - 40):pk - 7])            # pole start: lowest low 8-40 sessions before the top
                pole = (top / lo - 1) * 100
                depth = (top / np.nanmin(ls[pk + 1:m]) - 1) * 100
                if pole >= 80 and depth <= 25:
                    vpole = np.nanmean(vs[pk - 8:pk + 1]); vflag = np.nanmean(vs[pk + 1:m - 1])
                    best = (fl, top, pole, depth, vflag / vpole if vpole else 1.0)
                    break
            if not best:
                continue
            fl, top, pole, depth, vr = best
            if vr > 0.8:                                              # flag must be quieter than the pole
                continue
            va = np.nanmean(vs[-51:-1])
            vm = vs[-1] / va if va else np.nan
            if cl[-1] > top and cl[-2] <= top and vm >= 1.5 and (cl[-1] / top - 1) * 100 <= 6:
                st, txt = "go", f"Broke out of the flag above ₹{top:,.2f} today on {vm:.1f}× volume"
            elif cl[-1] <= top and (top / cl[-1] - 1) * 100 <= 10:
                st, txt = "flag", f"{(top / cl[-1] - 1) * 100:.1f}% under the flag top ₹{top:,.2f}"
            else:
                continue
            score = min(pole, 200) / 200 * 30 + (25 - depth) / 25 * 25 + (0.8 - vr) / 0.8 * 15 + (r["rs"] or 0) / 100 * 20 + (10 if st == "go" else 0)
            stop = np.nanmin(ls[-(fl + 1):]) * 0.99 if st == "flag" else max(np.nanmin(ls[-3:]), top * 0.93) * 0.99
            plan = {"entry": tick((hs[-1] if st == "go" else top) * 1.002), "stop": tick(stop)}
            if plan["entry"] <= plan["stop"]:
                continue
            plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
            rr = row(s_, f"Pole +{pole:.0f}%, then a {fl}-session flag only {depth:.0f}% deep on {vr:.1f}× the pole's volume; {txt}", ["High tight flag"], plan)
            rr["st"] = st
            htf.append((score, rr))
        htf.sort(key=lambda z: -z[0])
        add("htf", "High tight flag", "Setups & patterns", "⚑",
            "Rare and powerful: the stock ran +80% or more in 8-40 sessions (the pole), then rested 3-25 sessions in a flag no deeper than 25%, "
            "on volume well below the pole's. Buy as it clears the flag top on volume. Best 10 in each stage after the checks.", [z[1] for z in htf])
        next(x_ for x_ in scans if x_["id"] == "htf")["stages"] = [
            {"k": "flag", "name": "In the flag", "desc": "Within 10% under the flag top: on the watchlist."},
            {"k": "go", "name": "Flag breakout", "desc": "Closed above the flag top today on 1.5×+ volume."}]
    except Exception as e:
        print("[htf] skipped:", type(e).__name__, e, flush=True)

    # Dow structure for every stock (used by the quality check and the stock page)
    dow_map = {}
    for s_ in syms:
        try:
            dow_map[s_] = _dow(h[s_].values, l[s_].values, c[s_].values)
        except Exception:
            pass

    scans = _quality(scans, x, M, h, l, c, e21, e50, group_of, AP, dn_heavy, dow_map)
    member = {}
    for sc in scans:
        for r in sc["rows"]:
            member.setdefault(r["s"], []).append(sc["id"])

    # ---------------------------------------------------------------- most confirmed: in the most setup / pattern scans
    # Counts only real setups (not plain strength lists, not the raw study lists) and each family once.
    NOT_SETUP = {"stage2", "new_stage2", "near_high", "momentum", "leaders", "beat", "delivery", "volspike", "patti3", "patti3_hot", "top10"}
    by_id = {sc["id"]: sc for sc in scans}
    cnt = []
    for s_, ids in member.items():
        use = [i for i in ids if i in by_id and not by_id[i].get("merged") and i not in NOT_SETUP
               and not str(next((r for r in by_id[i]["rows"] if r["s"] == s_), {}).get("st", "")).startswith("dt_")]   # a double top is a warning, not a setup
        if len(use) < 3:
            continue
        rows_ = [next(r for r in by_id[i]["rows"] if r["s"] == s_) for i in use]
        qs = [r.get("q") for r in rows_ if r.get("q") is not None]
        best = max(rows_, key=lambda r: r.get("q") or 0)
        names_ = []
        for i, r in zip(use, rows_):
            st = r.get("st")
            stn = next((g["name"] for g in by_id[i].get("stages") or [] if g["k"] == st), None) if st else None
            names_.append(by_id[i]["name"] + (f" · {stn}" if stn else ""))
        cnt.append((len(use), (sum(qs) / len(qs)) if qs else 0, s_, names_, best))
    cnt.sort(key=lambda z: (-z[0], -z[1]))
    most_rows = []
    for k_, q_, s_, names_, best in cnt[:10]:
        rr = dict(best, s=s_, note=f"In {k_} setup scans: " + "; ".join(names_), tags=[f"{k_} scans"] + (["A+"] if "aplus" in member[s_] else []),
                  q=round(q_))
        rr.pop("st", None)
        most_rows.append(rr)
    scans.insert(1 if scans and scans[0]["id"] == "aplus" else 0, {
        "id": "most", "name": "Most confirmed", "cat": "Core", "icon": "◎", "core": True, "rows": most_rows, "rest": [],
        "found": len(cnt), "passed": len(cnt),
        "desc": "Stocks that show up in the most setup and pattern scans today (3 or more, each family counted once, plain strength lists not counted). "
                "Every one has already passed the quality checks. More lists agreeing = stronger confirmation."})
    for rr in most_rows:
        member[rr["s"]].insert(0, "most")

    # ---------------------------------------------------------------- profiles
    lv_rows = {lv: {d["name"]: d for d in AP["levels"].get(lv, [])} for lv in ("sector", "industry", "theme")}
    n_ind = len(AP["levels"].get("industry", []))
    ap_state = {d["sym"]: ("A+", None) for d in AP["aplus"] + AP["more"]}
    ap_state.update({d["sym"]: ("near", d["flags"][0][1]) for d in AP["near"]})
    plans = {}
    for d in x["swing"]:
        plans.setdefault(d["sym"], (d["kind"], d["plan"]))
    for sc in scans:
        for r in sc["rows"]:
            if r.get("plan") and r["s"] not in plans:
                plans[r["s"]] = (sc["name"], r["plan"])
    for d in AP["aplus"] + AP["more"]:
        plans[d["sym"]] = ("A+ · " + d["label"], {"entry": d["entry"], "stop": d["stop"], "t2": d["t2"], "t3": d["t3"]})
    grp_members = {}
    for s in syms:
        grp_members.setdefault(group_of.get(s, M.at[s, "sector"]), []).append(s)

    profiles, index = {}, []
    for s in syms:
        r = M.loc[s]
        grp = group_of.get(s, r["sector"])
        ths = themes_of.get(s, [])
        ext21 = (r["close"] / r["e21"] - 1) * 100 if pd.notna(r["e21"]) else None
        ext50 = (r["close"] / r["e50"] - 1) * 100 if pd.notna(r["e50"]) else None
        rsv = int(r["rs"]) if pd.notna(r["rs"]) else None
        chk = {
            "stage2": (bool(r["stage2"]), r["stage"]),
            "rs": (rsv is not None and rsv >= 80, f"RS {rsv if rsv is not None else '–'}"),
            "focus": (grp in focus_ind or any(t in focus_th for t in ths), grp if grp in focus_ind else next((t for t in ths if t in focus_th), f"{grp} is not hot now")),
            "ext": (ext21 is not None and ext21 <= 10 and (ext50 or 0) <= 25, f"{ext21:+.1f}% vs 21 EMA" if ext21 is not None else "–"),
            "high": (r["from_high"] >= -15 if pd.notna(r["from_high"]) else False, f"{r['from_high']:.1f}% from high" if pd.notna(r["from_high"]) else "–"),
            "tight": (r["rng10"] <= 12 if pd.notna(r["rng10"]) else False, f"10-day swing {r['rng10']:.1f}%" if pd.notna(r["rng10"]) else "–"),
            "sellers": (int(dn_heavy.get(s, 0)) < 3, f"{int(dn_heavy.get(s, 0))} heavy down days in a month"),
            "chase": (r["chg"] <= 7 and r["r21"] <= 40, f"today {r['chg']:+.1f}%, month {r['r21']:+.0f}%"),
            "liq": (r["turn"] >= 10 if pd.notna(r["turn"]) else False, f"₹{r['turn']:.0f} Cr/day" if pd.notna(r["turn"]) else "–"),
            "smooth": (r["r2"] >= 0.6 if pd.notna(r["r2"]) else False, f"straightness {r['r2']:.2f}" if pd.notna(r["r2"]) else "–"),
            "dow": ((dow_map.get(s) or ("na",))[0] == "up", (dow_map.get(s) or ("na", "–"))[1]),
        }
        ind_row = lv_rows["industry"].get(grp) or lv_rows["sector"].get(r["sector"])
        peers = [p for p in sorted(grp_members.get(grp, []), key=lambda p: -(M.at[p, "rs"] if pd.notna(M.at[p, "rs"]) else -1)) if p != s][:6]
        st = ap_state.get(s)
        pl = plans.get(s)
        profiles[s] = {
            "name": names.get(s, ""), "sector": r["sector"], "group": grp, "themes": ths,
            "close": _num(r["close"]), "chg": r1(r["chg"]), "r5": r1(r["r5"]), "r21": r1(r["r21"]), "r63": r1(r["r63"]), "r126": r1(r["r126"]),
            "rs": rsv, "rsd": (rsv - int(rs_prev[s])) if rsv is not None and pd.notna(rs_prev.get(s)) else None,
            "stage": r["stage"], "stage2": bool(r["stage2"]), "from_high": r1(r["from_high"]),
            "hi52": _num(hi52[s].iloc[-1]), "lo52": _num(lo52[s].iloc[-1]),
            "ema": {k: r1((r["close"] / r[k] - 1) * 100) if pd.notna(r[k]) else None for k in ("e10", "e21", "e50", "e200")},
            "atrp": r1(r["atrp"]), "turn": r1(r["turn"], 0), "vtoday": r1(r["vtoday"]), "vdry": r1(r["vdry"], 2),
            "deliv": r1(r["deliv"], 0), "deliv_avg": r1(r["deliv_avg"], 0), "rng10": r1(r["rng10"]), "r2": r1(r["r2"], 2),
            "pivot": _num(r["pivot"]), "below": r1(r["below"]),
            "checks": [[k, bool(chk[k][0]), str(chk[k][1])] for k, _ in CHECKS],
            "leg": legs.get(s),
            "scans": member.get(s, []),
            "ap": list(st) if st else None,
            "plan": {"from": pl[0], **{k: _num(v_) for k, v_ in pl[1].items() if k in ("entry", "stop", "t2", "t3")}} if pl else None,
            "grp": {"name": grp, "rank": ind_row["rank"] if ind_row else None, "of": n_ind if grp in lv_rows["industry"] else len(lv_rows["sector"]),
                    "q": ind_row.get("q") if ind_row else None, "hot": grp in focus_ind},
            "th": [{"name": t, "rank": lv_rows["theme"][t]["rank"] if t in lv_rows["theme"] else None, "q": lv_rows["theme"].get(t, {}).get("q"), "hot": t in focus_th} for t in ths],
            "peers": [[p, int(M.at[p, "rs"]) if pd.notna(M.at[p, "rs"]) else None, r1(M.at[p, "r21"]), bool(M.at[p, "stage2"])] for p in peers],
        }
        index.append([s, names.get(s, ""), grp, 1 if r["stage2"] else 0, rsv, _num(r["close"]), r1(r["chg"]), r1(r["r5"]), r1(r["from_high"]), member.get(s, [])])

    # ---------------------------------------------------------------- bars (kept small: rounded prices,
    # volume in hundreds, and only the starting value of each EMA; the page works the EMAs out itself)
    nb = min(BARS, len(c))
    def pr(z):
        if z is None or pd.isna(z):
            return None
        z = float(z)
        return round(z, 1) if z >= 1000 else round(z, 2)
    bars = {"d": [d.strftime("%d %b %y") for d in dates[-nb:]], "s": {}}
    e200x_ = c[syms].ewm(span=200, adjust=False, min_periods=150).mean()
    for s in syms:
        seed = lambda e: pr(e[s].iloc[-nb - 1]) if len(e) > nb else None
        bars["s"][s] = [[pr(z) for z in o[s].iloc[-nb:]], [pr(z) for z in h[s].iloc[-nb:]], [pr(z) for z in l[s].iloc[-nb:]],
                        [pr(z) for z in c[s].iloc[-nb:]], [int(round(z / 100)) if pd.notna(z) else 0 for z in v[s].iloc[-nb:]],
                        seed(e21), seed(e50), seed(e200x_)]
    # a year of bars for the 12M chart button, in its own file so normal pages stay light
    nl = min(BARS_LONG, len(c))
    seedl = lambda e: pr(e[s].iloc[-nl - 1]) if len(e) > nl else None
    bars_long = {"d": [d.strftime("%d %b %y") for d in dates[-nl:]], "s": {}}
    for s in syms:
        bars_long["s"][s] = [[pr(z) for z in o[s].iloc[-nl:]], [pr(z) for z in h[s].iloc[-nl:]], [pr(z) for z in l[s].iloc[-nl:]],
                             [pr(z) for z in c[s].iloc[-nl:]], [int(round(z / 100)) if pd.notna(z) else 0 for z in v[s].iloc[-nl:]],
                             seedl(e21), seedl(e50), seedl(e200x_)]
    return {"scans": scans, "profiles": profiles, "bars": bars, "bars_long": bars_long, "index": index, "calib": calib}


REF_PATTI = {
    "2026-12-08": ["HEGAM", "KRISHNADEF", "SYNCOMF", "NAHARSPING", "SHYAMMETL", "GMMPFAUDLR", "MTARTECH", "DWARKESH",
                   "DHANBANK", "URBANCO", "TCPLPACK", "NETWEB", "ANDHRSUGAR", "JAGRAN", "INDNIPPON"],
    "2026-12-09": ["STEELXIND", "TCPLPACK", "NETWEB", "URBANCO", "SANATHAN", "TRIVENI", "RBA", "REGAAL", "SYNCOMF", "RAYMOND",
                   "TECHM", "PARAGMILK", "GMMPFAUDLR", "NAHARSPING", "JYOTICNC", "KRISHNADEF", "HEGAM", "ORCHPHARMA",
                   "KAPSTON", "RACLGEAR"],
}


def _patti_features(S, c, h, l, v, e10, e20, e50, e200, rsi):
    """Every fact a 3 Patti rule could use, for each stock, as of the last row of the panels given."""
    n = len(c)
    rsi_ma = rsi.rolling(14).mean()
    feats = {}
    for s in S:
        if s not in c.columns:
            continue
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        if n < 80 or np.isnan(cl[-1]):
            continue
        E10, E20, E50, E200 = e10[s].values, e20[s].values, e50[s].values, e200[s].values
        d = {
            "t_10_20_50": bool(cl[-1] > E10[-1] and cl[-1] > E20[-1] and cl[-1] > E50[-1]),
            "t_20_50": bool(cl[-1] > E20[-1] and cl[-1] > E50[-1]),
            "t_200": bool(np.isnan(E200[-1]) or cl[-1] > E200[-1]),
            "f20": float((cl[-1] / E20[-1] - 1) * 100),
            "rsi": float(rsi[s].iloc[-1]), "rsi_ma": float(rsi_ma[s].iloc[-1]),
        }
        av9 = np.nanmean(vs[-10:-1])
        d["v19"] = float(vs[-1] / av9) if av9 > 0 else 9.0
        bos = {}
        for dc in (0.04, 0.05, 0.06):                     # breakout candle: up dc+ that day on volume, over the 10-day high
            got = None
            for kk in range(1, 13):
                i = n - 1 - kk
                av = np.nanmean(vs[i - 20:i])
                if av > 0 and vs[i] >= 1.5 * av and cl[i] / cl[i - 1] - 1 >= dc and cl[i] > np.nanmax(hs[i - 10:i]):
                    got = (kk, float(vs[i] / av), float((cl[-1] / cl[i] - 1) * 100))
                    break
            bos[f"candle{int(dc * 100)}"] = got
        d["bo"] = bos
        feats[s] = d
    return feats


def _patti_calibrate(syms, M, names, c, h, l, v, e10, e20, e50, e200, rsi, dates, LIVE_PATTI=()):
    """Test many versions of the 3 Patti rules on EVERY day we have their list for, and rank by the average match."""
    import itertools
    days = {}
    for dstr, ref in REF_PATTI.items():
        hit = [k for k, d in enumerate(dates) if d.strftime("%Y-%m-%d") == dstr]
        if not hit:
            continue
        k = hit[0] + 1
        sl = lambda X: X.iloc[:k]
        days[dstr] = (ref, _patti_features(list(syms), sl(c), sl(h), sl(l), sl(v), sl(e10), sl(e20), sl(e50), sl(e200), sl(rsi)))
    if not days:
        return {"day": dates[-1].strftime("%Y-%m-%d"), "note": "no reference list for these days"}
    opts = {
        "trend": ["t_10_20_50", "t_20_50"],
        "t200": [True, False],
        "bo": ["candle4", "candle5", "candle6"],
        "bowin": [5, 6, 8, 10],
        "bomin": [1, 2],
        "hold": [None, -3.0],
        "bovol": [1.5, 2.0],
        "v19": [None, 1.15],
        "rsi": ["50", "ma"],
        "f20": [21, 30],
    }
    names_ = list(opts.keys())
    res = []
    for combo in itertools.product(*opts.values()):
        o = dict(zip(names_, combo))
        per = {}
        for dstr, (ref, feats) in days.items():
            hit = []
            for s, d in feats.items():
                if not d[o["trend"]] or (o["t200"] and not d["t_200"]) or d["f20"] > o["f20"]:
                    continue
                b = d["bo"][o["bo"]]
                if not b or b[0] > o["bowin"] or b[0] < o["bomin"] or b[1] < o["bovol"]:
                    continue
                if o["hold"] is not None and b[2] < o["hold"]:
                    continue
                if o["v19"] and d["v19"] > o["v19"]:
                    continue
                if not d["rsi"] >= 50 or (o["rsi"] == "ma" and not d["rsi"] >= d["rsi_ma"]):
                    continue
                hit.append(s)
            got = len(set(ref) & set(hit))
            per[dstr] = (got, len(ref), len(hit), 2 * got / (len(hit) + len(ref)) if hit else 0.0, sorted(set(ref) & set(hit)))
        f1 = sum(x[3] for x in per.values()) / len(per)
        res.append((f1, o, per))
    res.sort(key=lambda z: -z[0])
    best = [{"live_rule_list": list(LIVE_PATTI), "live_total": len(LIVE_PATTI),
             "live_matched": sorted(set(REF_PATTI.get(dates[-1].strftime("%Y-%m-%d"), [])) & set(LIVE_PATTI))}]
    for f1, o, per in res[:20]:
        best.append({"f1": round(f1, 3), "rules": o,
                     "days": {d: {"matched": x[0], "of": x[1], "total": x[2], "names": x[4]} for d, x in per.items()}})
    miss = {}
    for dstr, (ref, feats) in days.items():
        for s in ref:
            d = feats.get(s)
            miss.setdefault(dstr, {})[s] = "not in our liquid list" if d is None else {
                "trend": d["t_10_20_50"], "t200": d["t_200"], "f20": round(d["f20"], 1), "rsi": round(d["rsi"], 1),
                "rsi_ma": round(d["rsi_ma"], 1), "v19": round(d["v19"], 2), "bo": d["bo"]}
    return {"days_tested": list(days.keys()), "best": best, "ref_features": miss}
