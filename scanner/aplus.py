"""The A+ list: market first, then sector rotation, then the leading Stage 2 stocks in the leading sectors.

Every candidate is checked against a list of reasons NOT to take the trade. Only stocks with no reason
against them make the A+ list; stocks with one reason are shown as "near misses" so you can see why.
"""
import numpy as np
import pandas as pd

from . import settings as S

# risk rules (per trade, on total capital)
RISK_FULL, RISK_HALF = 1.0, 0.5          # % of capital risked per trade in a strong / mixed market
POS_MIN, POS_MAX = 10.0, 40.0            # position size limits, % of capital
MAX_APLUS = 6                            # only the very best; quality over quantity
STOP_MIN = 1.5                           # a stop tighter than this gets hit by normal noise
QUAD = {"leading": "Leading", "improving": "Improving", "weakening": "Weakening", "lagging": "Lagging"}


def r1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, d)


def _stage_series(s, look=20):
    """Weinstein stage of a price series, one value per day: 1 basing, 2 rising, 3 topping, 4 falling."""
    s50, s200 = s.rolling(50, min_periods=40).mean(), s.rolling(200, min_periods=150).mean()
    slope = s200 / s200.shift(look) - 1
    raw = pd.Series(0, index=s.index)
    raw[(s > s200) & (s50 > s200) & (slope > 0.005)] = 2
    raw[(s < s200) & (s50 < s200) & (slope < -0.005)] = 4
    out, last = [], 0
    for v_, ok in zip(raw.values, s200.notna().values):
        if not ok:
            out.append(None)
            continue
        if v_:
            last = v_
            out.append(int(v_))
        else:
            out.append(3 if last == 2 else 1 if last == 4 else 1)
    return pd.Series(out, index=s.index)


STAGE_TXT = {
    1: ("Stage 1 · basing", "The market is building a floor after a fall. Leaders start to appear but most breakouts still fail. Trade small, only the very best."),
    2: ("Stage 2 · rising", "The market is in an uptrend. This is the season for swing trading: breakouts work more often and move further."),
    3: ("Stage 3 · topping", "The uptrend is losing steam: the market is flattening out. Leaders start to break. Take profits faster and be very picky."),
    4: ("Stage 4 · falling", "The market is in a downtrend. Most breakouts fail. Protect capital; stay in cash and keep a watchlist."),
}


def build(ctx):
    c, h, l, v = ctx["c"], ctx["h"], ctx["l"], ctx["v"]
    e21, e50, v50 = ctx["e21"], ctx["e50"], ctx["v50"]
    M, syms, sector, names = ctx["M"], ctx["syms"], ctx["sector"], ctx["names"]
    T, dates = ctx["T"], ctx["dates"]
    reads = ctx["reads"]
    P_full = ctx["P_full"]

    # ------------------------------------------------------------ 1. market cycle
    cf = P_full["close"].reindex(columns=syms)
    lr = np.log(cf / cf.shift(1)).clip(-0.2, 0.2)
    ew = np.exp(lr.mean(axis=1).fillna(0).cumsum())                      # equal-weight market of all liquid stocks
    st_ew = _stage_series(ew)
    s200f = cf.rolling(200, min_periods=150).mean()
    p200 = ((cf > s200f).sum(axis=1) / s200f.notna().sum(axis=1).replace(0, np.nan) * 100)
    s50f = cf.rolling(50, min_periods=40).mean()
    p50 = ((cf > s50f).sum(axis=1) / s50f.notna().sum(axis=1).replace(0, np.nan) * 100)
    stage_now = st_ew.iloc[-1]
    if stage_now is None or pd.isna(stage_now):
        stage_now = 2 if (p50.iloc[-1] or 0) >= 55 else 4 if (p50.iloc[-1] or 0) < 35 else 1
    stage_now = int(stage_now)
    # how long in this stage
    run = 0
    for x in st_ew.values[::-1]:
        if x == stage_now:
            run += 1
        else:
            break
    # Nifty 50 and size leadership from the NSE index files (if present)
    nifty_stage, size = None, []
    idx = ctx.get("idx")
    if idx is not None and len(idx):
        ip = idx.pivot_table(index="date", columns="index", values="close").sort_index()
        if "Nifty 50" in ip.columns and ip["Nifty 50"].notna().sum() >= 160:
            ns = _stage_series(ip["Nifty 50"].dropna()).iloc[-1]
            nifty_stage = int(ns) if ns is not None and not pd.isna(ns) else None
        for full, short in (("Nifty 50", "Large caps (Nifty 50)"), ("Nifty Midcap 150", "Mid caps (Midcap 150)"),
                            ("Nifty Smallcap 250", "Small caps (Smallcap 250)"), ("Nifty Microcap 250", "Micro caps (Microcap 250)")):
            if full in ip.columns:
                s = ip[full].dropna()
                if len(s) > 63:
                    size.append({"name": short, "r21": r1((s.iloc[-1] / s.iloc[-22] - 1) * 100), "r63": r1((s.iloc[-1] / s.iloc[-64] - 1) * 100)})
    size.sort(key=lambda d: -(d["r63"] or -999))

    read = reads[T] or "mixed"
    mode = {"strength": "full", "healthy": "full", "mixed": "half", "soft": "cash", "weak": "cash"}.get(read, "half")
    if stage_now == 4 and mode == "full":
        mode = "half"                       # breadth bounce inside a falling market: stay careful
    if stage_now == 2 and mode == "cash" and (p50.iloc[-1] or 0) >= 35:
        mode = "half"                       # a dip inside an uptrend: keep trading, but small
    risk = {"full": RISK_FULL, "half": RISK_HALF, "cash": 0.0}[mode]
    p50n, p50ago = r1(p50.iloc[-1], 0), r1(p50.iloc[-21], 0) if len(p50) > 21 else None
    p200n = r1(p200.iloc[-1], 0)
    hist_n = min(250, len(st_ew))
    cycle = {
        "stage": stage_now, "stage_txt": STAGE_TXT[stage_now][0], "stage_say": STAGE_TXT[stage_now][1], "days": run,
        "nifty_stage": nifty_stage, "nifty_txt": STAGE_TXT[nifty_stage][0] if nifty_stage else None,
        "p50": p50n, "p50_ago": p50ago, "p200": p200n, "read": read, "mode": mode, "risk": risk,
        "ew_r21": r1((ew.iloc[-1] / ew.iloc[-22] - 1) * 100) if len(ew) > 22 else None,
        "ew_r63": r1((ew.iloc[-1] / ew.iloc[-64] - 1) * 100) if len(ew) > 64 else None,
        "size": size,
        "hist": {"d": [d.strftime("%d %b %y") for d in st_ew.index[-hist_n:]], "s": [None if x is None or pd.isna(x) else int(x) for x in st_ew.values[-hist_n:]],
                 "p200": [r1(x, 0) for x in p200.values[-hist_n:]]},
    }
    trend = "improving" if p50ago is not None and p50n is not None and p50n > p50ago + 5 else "worsening" if p50ago is not None and p50n is not None and p50n < p50ago - 5 else "steady"
    cycle["breadth_trend"] = trend

    # ------------------------------------------------------------ 2. sector rotation
    lr_d = np.log(c / c.shift(1)).clip(-0.2, 0.2)
    sec_of = sector.reindex(lr_d.columns)
    counts = sec_of.value_counts()
    good = [s for s, n in counts.items() if n >= 4 and s != "Other"]
    sec_lr = lr_d.T.groupby(sec_of).mean().T[good]
    mkt_lr = lr_d.mean(axis=1)
    rel = np.exp(sec_lr.sub(mkt_lr, axis=0).fillna(0).cumsum())          # sector vs market
    ratio = 100 * rel / rel.rolling(63, min_periods=40).mean()           # >100: beating the market lately
    mom = 100 * ratio / ratio.shift(10)                                  # >100: getting stronger
    sector_stats = ctx["sector_stats"]
    weeks = [T - 5 * k for k in range(11, -1, -1) if T - 5 * k > 60]
    rank_hist = {}
    for t in weeks:
        st = sector_stats(t)
        for i, s in enumerate(st.index):
            rank_hist.setdefault(s, {})[t] = i + 1
    secs = ctx["secs"]
    rot = []
    for i, (s, row) in enumerate(secs.iterrows()):
        if s not in ratio.columns:
            continue
        rr, mm = ratio[s].iloc[-1], mom[s].iloc[-1]
        if pd.isna(rr) or pd.isna(mm):
            continue
        q = "leading" if rr >= 100 and mm >= 100 else "weakening" if rr >= 100 else "improving" if mm >= 100 else "lagging"
        trail = [[r1(ratio[s].iloc[t], 2), r1(mom[s].iloc[t], 2)] for t in range(max(0, T - 35), T + 1, 5)]
        ranks = [rank_hist.get(s, {}).get(t) for t in weeks]
        r4 = rank_hist.get(s, {}).get(T - 20)
        bonus = {"leading": 20, "improving": 10, "weakening": -5, "lagging": -30}[q]
        heat = float(row["score"]) + bonus + float(row["st2"]) * 0.2
        rot.append({"name": s, "rank": i + 1, "score": int(row["score"]), "q": q, "ratio": r1(rr, 1), "mom": r1(mm, 1), "trail": trail,
                    "ranks": ranks, "r4": r4, "n": int(row["n"]), "r21": r1(row["r21"]), "r63": r1(row["r63"]), "st2": r1(row["st2"], 0),
                    "nh": r1(row["nh"], 0), "heat": heat})
    rot.sort(key=lambda d: -d["heat"])
    focus = [d["name"] for d in rot if d["q"] in ("leading", "improving") or (d["q"] == "weakening" and d["score"] >= 85)][:6]
    for d in rot:
        d["focus"] = d["name"] in focus
    rotating_in = [d["name"] for d in rot if d["r4"] and d["rank"] <= 12 and d["r4"] - d["rank"] >= 8][:6]
    rotating_out = [d["name"] for d in rot if d["r4"] and d["r4"] <= 7 and (d["rank"] > 12 or d["q"] in ("weakening", "lagging"))][:6]

    # ------------------------------------------------------------ 3. candidates
    # heavy-volume down days in the last 20 sessions (sellers at work)
    dn_heavy = ((c < c.shift(1)) & (v > v50 * 1.5)).iloc[-20:].sum()
    setups = {}
    def add(sym, kind, label, plan, why, prio, pat=None, lines=None):
        old = setups.get(sym)
        if old and old["prio"] <= prio:
            return
        setups[sym] = {"kind": kind, "label": label, "plan": plan, "why": why, "prio": prio, "pat": pat, "lines": lines or []}
    for cd in ctx["cands"]:
        add(cd["sym"], cd["kind"], "Breakout today" if cd["kind"] == "breakout" else "Ready at pivot", cd["plan"],
            next((x[2] for x in cd["checks"] if x[0].startswith("Tight")), ""), 0 if cd["kind"] == "breakout" else 2)
    for sw in ctx["swing_all"]:
        if sw["kind"] == "pullback":
            add(sw["sym"], "pullback", "Pullback to EMA", sw["plan"], sw["why"], 3)
    PN = {"falling_channel": "Falling channel breakout", "rectangle": "Rectangle breakout", "retest": "Breakout + retest",
          "retest_ema": "Retest at 50 EMA", "launch_rest": "Launch · Rest · Release", "launch_coil": "Launch and coil"}
    for p in ctx["pats"]:
        if p["early"]:
            continue
        add(p["sym"], "pattern", PN.get(p["p"], p["p"]), p["plan"], p["note"], 1, p["p"], p["lines"])

    out, near, reject_count = [], [], {}
    max_stop = risk * 100 / POS_MIN if risk else RISK_HALF * 100 / POS_MIN
    for sym, st in setups.items():
        if sym not in M.index:
            continue
        r = M.loc[sym]
        if not r["stage2"]:
            continue
        p = st["plan"]
        entry, stop = float(p["entry"]), float(p["stop"])
        if not entry > stop > 0:
            continue
        stop_pct = (entry - stop) / entry * 100
        srow = next((d for d in rot if d["name"] == r["sector"]), None)
        flags = []
        def flag(key, txt):
            flags.append([key, txt])
        if r["sector"] not in focus:
            flag("sector", f"{r['sector']} is not a focus sector" + (f" (#{srow['rank']}, {QUAD[srow['q']].lower()})" if srow else ""))
        if pd.isna(r["rs"]) or r["rs"] < 80:
            flag("rs", f"RS only {int(r['rs']) if pd.notna(r['rs']) else '–'} (A+ needs 80 or more)")
        ext21 = (r["close"] / r["e21"] - 1) * 100
        ext50 = (r["close"] / r["e50"] - 1) * 100
        if ext21 > 10 or ext50 > 25:
            flag("ext", f"Extended: {ext21:.0f}% above the 21 EMA, {ext50:.0f}% above the 50 EMA. Buying here is chasing")
        if stop_pct > max_stop:
            flag("wide", f"Stop is {stop_pct:.1f}% away. With {risk or RISK_HALF:g}% risk the position would be under {POS_MIN:.0f}% of capital")
        if stop_pct < STOP_MIN:
            flag("tight", f"Stop only {stop_pct:.1f}% away: normal daily noise can hit it")
        if st["kind"] in ("ready", "pullback") and r["from_high"] < -15:
            flag("overhead", f"{abs(r['from_high']):.0f}% below its 52-week high: old buyers will sell on the way up")
        if st["kind"] == "breakout":
            rng = r["high_today"] - r["low_today"]
            if r["vtoday"] < S.BREAKOUT_VOL_X:
                flag("vol", f"Breakout volume only {r['vtoday']:.1f}× normal (want {S.BREAKOUT_VOL_X}× or more)")
            if rng > 0 and (r["close"] - r["low_today"]) / rng < 0.5:
                flag("close", "Closed in the lower half of the day's range: sellers pushed back")
        if st["kind"] in ("ready", "breakout") and r["rng10"] > 12:
            flag("loose", f"Loose base: last 10 days swung {r['rng10']:.0f}% (want tight, under 12%)")
        if dn_heavy.get(sym, 0) >= 3:
            flag("dist", f"{int(dn_heavy[sym])} heavy-volume down days in the last month: big sellers present")
        if r["chg"] > 7:
            flag("gap", f"Up {r['chg']:.1f}% today: wait for a calm day, don't chase a big candle")
        if r["r21"] > 40:
            flag("climax", f"Up {r['r21']:.0f}% in a month: late, stretched move")
        if r["turn"] < 10:
            flag("liq", f"Low trading value: ₹{r['turn']:.0f} Cr a day (want ₹10 Cr+)")
        if r["r2"] < 0.6:
            flag("choppy", f"Choppy trend: straightness {r['r2']:.2f} (want 0.60+)")
        for k, _ in flags:
            reject_count[k] = reject_count.get(k, 0) + 1
        quality = (float(r["score"]) + (10 if st["kind"] in ("breakout", "pattern") else 5 if st["kind"] == "ready" else 0)
                   + (8 if srow and srow["q"] == "leading" else 4 if srow and srow["q"] == "improving" else 0)
                   + ((r["rs"] - 80) / 4 if pd.notna(r["rs"]) else 0))
        rec = {
            "sym": sym, "name": names.get(sym, ""), "sector": r["sector"], "srank": srow["rank"] if srow else None, "squad": srow["q"] if srow else None,
            "kind": st["kind"], "label": st["label"], "why": st["why"], "pat": st["pat"], "lines": st["lines"],
            "close": r1(r["close"], 2), "chg": r1(r["chg"]), "rs": int(r["rs"]) if pd.notna(r["rs"]) else None,
            "from_high": r1(r["from_high"]), "rng10": r1(r["rng10"]), "vdry": r1(r["vdry"], 2), "vtoday": r1(r["vtoday"], 1),
            "r2": r1(r["r2"], 2), "r21": r1(r["r21"]), "r63": r1(r["r63"]), "ext21": r1(ext21), "turn": r1(r["turn"], 0),
            "entry": r1(entry, 2), "stop": r1(stop, 2), "stop_pct": r1(stop_pct, 1),
            "t2": r1(entry + 2 * (entry - stop), 2), "t3": r1(entry + 3 * (entry - stop), 2),
            "flags": flags, "q": int(round(min(100, max(0, quality)))), "qs": float(quality),
        }
        if not flags:
            out.append(rec)
        elif len(flags) == 1:
            near.append(rec)
    out.sort(key=lambda d: -d["qs"])
    near.sort(key=lambda d: (d["flags"][0][0] == "sector", -d["qs"]))
    REASON = {"sector": "not in a focus sector", "rs": "RS under 80", "ext": "extended / chasing", "wide": "stop too wide for the size rule",
              "tight": "stop too tight", "overhead": "overhead supply", "vol": "weak breakout volume", "close": "weak close",
              "loose": "loose base", "dist": "heavy selling days", "gap": "big candle today", "climax": "late, stretched move",
              "liq": "low liquidity", "choppy": "choppy trend"}
    reasons = sorted(([REASON[k], n] for k, n in reject_count.items()), key=lambda x: -x[1])
    return {
        "cycle": cycle, "rotation": rot, "focus": focus, "rot_in": rotating_in, "rot_out": rotating_out,
        "aplus": out[:MAX_APLUS], "more": out[MAX_APLUS:MAX_APLUS + 8], "near": near[:12], "n_cands": len(setups), "n_checked": sum(1 for s in setups if s in M.index and M.at[s, "stage2"]),
        "reasons": reasons, "rules": {"risk_full": RISK_FULL, "risk_half": RISK_HALF, "pos_min": POS_MIN, "pos_max": POS_MAX, "max_stop": r1(max_stop, 1)},
        "weeks": [dates[t].strftime("%d %b") for t in weeks],
    }
