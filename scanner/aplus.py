"""The A+ list: market first, then sector rotation, then the leading Stage 2 stocks in the leading sectors.

Every candidate is checked against a list of reasons NOT to take the trade. Only stocks with no reason
against them make the A+ list; stocks with one reason are shown as "near misses" so you can see why.
"""
import numpy as np
import pandas as pd

from . import industry as IND
from . import rotation as RT
from . import settings as S

# risk rules (per trade, on total capital)
RISK_FULL, RISK_HALF = 1.0, 0.5          # % of capital risked per trade in a strong / mixed market
POS_MIN, POS_MAX = 10.0, 25.0            # position size limits, % of capital (rule 2: 10-25%)
MAX_APLUS = 6                            # only the very best; quality over quantity
STOP_MIN = 1.5                           # a stop tighter than this gets hit by normal noise
QUAD = {"leading": "Leading", "improving": "Improving", "weakening": "Weakening", "lagging": "Lagging"}


REGIME_LEVEL = None      # set by run.py from the exposure ladder before analyze runs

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
    if REGIME_LEVEL is not None:             # the tested exposure ladder (scanner/regime.py) decides
        mode = {100: "full", 50: "half"}.get(REGIME_LEVEL, "cash")
        if stage_now == 4 and mode == "full":
            mode = "half"                   # extra safety: never full size while the market itself is in Stage 4
    else:                                    # fallback: breadth mood
        mode = {"strength": "full", "healthy": "full", "mixed": "half", "soft": "cash", "weak": "cash"}.get(read, "half")
        if stage_now == 4 and mode == "full":
            mode = "half"
        if stage_now == 2 and mode == "cash" and (p50.iloc[-1] or 0) >= 35:
            mode = "half"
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

    # ------------------------------------------------------------ 2. rotation: sectors, industry groups, themes
    SP = RT.stock_panels(cf, P_full["high"].reindex(columns=syms), P_full["low"].reindex(columns=syms), P_full["vol"].reindex(columns=syms))
    sec_of = sector.reindex(syms)
    sec_m = {g: list(ix) for g, ix in sec_of.groupby(sec_of).groups.items() if g != "Other" and len(ix) >= 4}
    ind_of, theme_m, n_classified = IND.groups_for(syms, sector, ctx.get("ind", pd.DataFrame()), ctx.get("themes", {}))
    ind_m = {g: list(ix) for g, ix in ind_of.groupby(ind_of).groups.items() if g != "Other" and len(ix) >= 3}
    levels = {"sector": RT.level(sec_m, SP, dates), "industry": RT.level(ind_m, SP, dates), "theme": RT.level(theme_m, SP, dates)}
    focus = {"sector": RT.pick_focus(levels["sector"], 6), "industry": RT.pick_focus(levels["industry"], 10), "theme": RT.pick_focus(levels["theme"], 5)}
    for lv, rows in levels.items():
        for d in rows:
            d["focus"] = d["name"] in focus[lv]
            mem = [x for x in (sec_m if lv == "sector" else ind_m if lv == "industry" else theme_m).get(d["name"], []) if x in M.index]
            lead = M.loc[mem][M.loc[mem, "stage2"]].sort_values("rs", ascending=False) if mem else M.iloc[:0]
            d["leaders"] = list(lead.index[:3])
            d["st2"] = r1(M.loc[mem, "stage2"].mean() * 100, 0) if mem else None
    stock_themes = {}
    for t, mem in theme_m.items():
        for x in mem:
            stock_themes.setdefault(x, []).append(t)
    row_of = {lv: {d["name"]: d for d in rows} for lv, rows in levels.items()}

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
        grp = ind_of.get(sym, r["sector"])
        srow = row_of["industry"].get(grp) or row_of["sector"].get(r["sector"])
        hot_th = [t for t in stock_themes.get(sym, []) if t in focus["theme"]]
        flags = []
        def flag(key, txt):
            flags.append([key, txt])
        if grp not in focus["industry"] and not hot_th:
            flag("sector", f"{grp} is not a focus industry" + (f" (#{srow['rank']} of {len(levels['industry'])}, {QUAD.get(srow['q'], '?').lower()})" if srow else ""))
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
            "sym": sym, "name": names.get(sym, ""), "sector": r["sector"], "group": grp, "themes": stock_themes.get(sym, []), "hot": hot_th,
            "srank": srow["rank"] if srow else None, "squad": srow["q"] if srow else None, "nlv": len(levels["industry"]),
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
    REASON = {"sector": "not in a focus industry or theme", "rs": "RS under 80", "ext": "extended / chasing", "wide": "stop too wide for the size rule",
              "tight": "stop too tight", "overhead": "overhead supply", "vol": "weak breakout volume", "close": "weak close",
              "loose": "loose base", "dist": "heavy selling days", "gap": "big candle today", "climax": "late, stretched move",
              "liq": "low liquidity", "choppy": "choppy trend"}
    reasons = sorted(([REASON[k], n] for k, n in reject_count.items()), key=lambda x: -x[1])
    return {
        "cycle": cycle, "levels": levels, "focus": focus, "n_classified": n_classified,
        "group_of": {k: str(v_) for k, v_ in ind_of.items()}, "themes_of": stock_themes,
        "aplus": out[:MAX_APLUS], "more": out[MAX_APLUS:MAX_APLUS + 8], "near": near[:12], "n_cands": len(setups), "n_checked": sum(1 for s in setups if s in M.index and M.at[s, "stage2"]),
        "reasons": reasons, "rules": {"risk_full": RISK_FULL, "risk_half": RISK_HALF, "pos_min": POS_MIN, "pos_max": POS_MAX, "max_stop": r1(max_stop, 1)},
        "weeks": [d.strftime("%d %b") for d in list(cf.index[::-1][::5][:12])[::-1]],
    }
