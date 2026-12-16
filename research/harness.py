"""Research harness for honest tests (Phase 2). Not used by the live site.

Point-in-time: every day uses only stocks that were liquid THAT day and only data known by that evening.
Fills: signals seen after the close of day t are bought on day t+1 with a buy-stop at the plan entry;
       if day t+1 opens above "don't buy above" (entry + 0.5 x risk) the trade is skipped;
       if it opens above the entry (but under the max) it fills at the open; else at the entry if the high reaches it.
Costs: delivery charges (STT 0.1% each side, stamp 0.015% on buys, exchange + SEBI fees with GST, Rs 15.93 DP per sale)
       plus 0.15% slippage on every buy and sell. About 0.5% round trip.
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scanner import analyze, fetch   # noqa: E402

BUY_COST = 0.001 + 0.00015 + 0.0000297 * 1.18 + 0.000001 * 1.18
SELL_COST = 0.001 + 0.0000297 * 1.18 + 0.000001 * 1.18
DP = 15.93
SLIP = 0.0015


def drop_holiday_copies(bhav):
    """NSE's archive serves the previous day's file on holidays. Drop any day whose closes are >95% identical
    to the previous day's (a real session never is)."""
    bhav = bhav.sort_values("date")
    days = sorted(bhav["date"].unique())
    prev, drop = None, []
    for d in days:
        s = bhav.loc[bhav["date"] == d].drop_duplicates("symbol").set_index("symbol")["close"]
        if prev is not None:
            com = s.index.intersection(prev.index)
            if len(com) > 500 and (s[com] == prev[com]).mean() > 0.95:
                drop.append(d)
                continue
        prev = s
    return bhav[~bhav["date"].isin(drop)], drop


def load_history(hist_dir):
    parts = []
    bdir = os.path.join(hist_dir, "bhav")
    for f in sorted(os.listdir(bdir)):
        if f.endswith(".csv.gz"):
            d = pd.read_csv(os.path.join(bdir, f))
            d["date"] = pd.Timestamp(f[:8])
            parts.append(d)
    h = pd.concat(parts, ignore_index=True)
    h = h[h["series"].isin(["EQ", "BE"])]
    return h


def load(hist_dir=None):
    bhav, idx, uni = fetch.load(os.path.join(ROOT, "data"))
    if hist_dir:
        h = load_history(hist_dir)
        h = h[h["date"] < bhav["date"].min()]
        bhav = pd.concat([h, bhav], ignore_index=True)
    bhav, dropped = drop_holiday_copies(bhav)
    load.dropped = dropped
    syms = [s for s in bhav["symbol"].unique() if not analyze.is_etf(s)]
    b = bhav[bhav["symbol"].isin(syms)]
    raw = b.sort_values(["date", "symbol"]).drop_duplicates(["date", "symbol"]).pivot(index="date", columns="symbol", values="close").sort_index()
    rprev = b.sort_values(["date", "symbol"]).drop_duplicates(["date", "symbol"]).pivot(index="date", columns="symbol", values="prev").sort_index()
    ratio = rprev / raw.ffill().shift(1)
    P = analyze.build_panels(b)
    P["_raw_close"] = raw.reindex(index=P["close"].index, columns=P["close"].columns)
    P["_prev_flag"] = ((ratio - 1).abs() > 0.03).reindex(index=P["close"].index, columns=P["close"].columns).fillna(False)
    ca = os.path.join(hist_dir or "", "corp_actions.json")
    load.ca = (0, 0)
    if hist_dir and os.path.exists(ca):
        load.ca = adjust_panels(P, corp_factors(ca))
    ind = pd.read_csv(os.path.join(ROOT, "data", "industry.csv"), dtype=str).fillna("")
    grp = dict(zip(ind["symbol"], ind["industry"]))
    return P, grp


def ema(x, n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def build(P, grp):
    c, o, h, l, v, val, tr = (P[k] for k in ("close", "open", "high", "low", "vol", "val_cr", "traded"))
    X = {"c": c, "o": o, "h": h, "l": l, "v": v}
    # point-in-time liquidity (as the live universe rule, on each day)
    turn = val.where(tr).rolling(20, min_periods=10).mean()
    listed = tr.cumsum() > 0
    gaps10 = (listed & ~tr).astype(int).rolling(10, min_periods=1).sum()
    liq = (turn >= 5) & tr & tr.shift(1, fill_value=False) & tr.shift(2, fill_value=False) & (gaps10 <= 1) & (c >= 20)
    X["liq"], X["turn"] = liq, turn
    X["e21"], X["e50"] = ema(c, 21), ema(c, 50)
    X["s50"] = c.rolling(50, min_periods=50).mean()
    X["s150"] = c.rolling(150, min_periods=120).mean()
    X["s200"] = c.rolling(200, min_periods=150).mean()
    X["hi52"] = h.rolling(250, min_periods=120).max()
    X["lo52"] = l.rolling(250, min_periods=120).min()
    X["v50"] = v.shift(1).rolling(50, min_periods=20).mean()
    X["chg"] = (c / c.shift(1) - 1) * 100
    X["r21"] = (c / c.shift(21) - 1) * 100
    X["pivot"] = h.shift(1).rolling(20, min_periods=15).max()
    X["rng10"] = (h.rolling(10).max() / l.rolling(10).min() - 1) * 100
    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    X["rs"] = w.where(c.shift(63).notna() & liq).rank(axis=1, pct=True) * 99
    heavy_dn = (c < c.shift(1)) & (v > X["v50"] * 1.5)
    X["sellers"] = heavy_dn.astype(int).rolling(21).sum()
    # straightness: R^2 of log close over 63 days (positive slope only)
    y = np.log(c)
    n = 63
    t = pd.DataFrame(np.repeat(np.arange(len(c), dtype=float)[:, None], c.shape[1], axis=1), index=c.index, columns=c.columns)
    my, mt = y.rolling(n).mean(), t.rolling(n).mean()
    cov = (y * t).rolling(n).mean() - my * mt
    vy = y.rolling(n).var(ddof=0)
    vt = (n * n - 1) / 12.0
    with np.errstate(invalid="ignore", divide="ignore"):
        r2 = cov ** 2 / (vt * vy)
    X["r2"] = r2.where(cov > 0, 0)
    X["stage2"] = (c > X["s150"]) & (c > X["s200"]) & (X["s50"] > X["s150"]) & (X["s150"] > X["s200"]) \
        & (X["s200"] > X["s200"].shift(20)) & (c >= X["lo52"] * 1.25) & (c >= X["hi52"] * 0.75)
    # industries: focus = top 10 groups (3+ liquid stocks) by average RS, not falling over 20 days
    g = pd.Series({s: grp.get(s, "") for s in c.columns})
    rsl = X["rs"]
    gm = {}
    for name, cols in g.groupby(g).groups.items():
        if not name:
            continue
        cols = list(cols)
        sub = rsl[cols]
        cnt = sub.notna().sum(axis=1)
        gm[name] = sub.mean(axis=1).where(cnt >= 3)
    G = pd.DataFrame(gm)
    grk = G.rank(axis=1, ascending=False)
    focus_g = (grk <= 10) & (G >= G.shift(20) - 2)
    X["focus"] = pd.DataFrame({s: focus_g[g[s]] if g[s] in focus_g.columns else False for s in c.columns}).reindex(index=c.index).fillna(False).astype(bool)
    # market mode, as the live site's classic reading (breadth mood + equal-weight market stage)
    nl = liq.sum(axis=1).replace(0, np.nan)
    p50 = ((c > X["s50"]) & liq).sum(axis=1) / nl * 100
    hh = ((h > h.shift(1).rolling(21, min_periods=21).max()) & liq).sum(axis=1)
    ll = ((l < l.shift(1).rolling(21, min_periods=21).min()) & liq).sum(axis=1)
    n1 = hh - ll
    lr = np.log(c / c.shift(1)).clip(-0.2, 0.2).where(liq)
    ew = np.exp(lr.mean(axis=1).fillna(0).cumsum())
    s50e, s200e = ew.rolling(50, min_periods=40).mean(), ew.rolling(200, min_periods=150).mean()
    slope = s200e / s200e.shift(20) - 1
    raw = pd.Series(0, index=ew.index)
    raw[(ew > s200e) & (s50e > s200e) & (slope > 0.005)] = 2
    raw[(ew < s200e) & (s50e < s200e) & (slope < -0.005)] = 4
    stage, last = [], 0
    for v_ in raw.values:
        if v_:
            last = v_
        stage.append(v_ if v_ else (3 if last == 2 else 1))
    stage = pd.Series(stage, index=ew.index)
    mode = []
    for p, nn, st in zip(p50.values, n1.values, stage.values):
        if np.isnan(p):
            mode.append("half")
            continue
        rd = "strength" if p >= 65 and nn > 0 else "healthy" if p >= 55 and nn > 0 else "mixed" if p >= 40 else "soft" if p >= 30 else "weak"
        m = {"strength": "full", "healthy": "full", "mixed": "half"}.get(rd, "cash")
        if st == 4 and m == "full":
            m = "half"
        if st == 2 and m == "cash" and p >= 35:
            m = "half"
        mode.append(m)
    X["mode"] = pd.Series(mode, index=c.index)
    X["ew"] = ew
    return X


CHECKS = ["stage2", "rs80", "focus", "notext", "stopfit", "overhead", "strongbo", "tight", "sellers", "nochase", "liqsmooth"]
CHECK_NAMES = {"stage2": "Stage 2", "rs80": "RS 80+", "focus": "Focus industry", "notext": "Not extended", "stopfit": "Stop fits size rule (≤10%/5%, ≥1.5%)",
               "overhead": "No overhead supply (within 15% of high)", "strongbo": "Strong breakout (1.5× vol, upper-half close)",
               "tight": "Tight base (10-day swing < 12%)", "sellers": "No big sellers (<3 heavy down days)", "nochase": "Not a chase (≤7% today, ≤40% month)",
               "liqsmooth": "Liquid & smooth (₹10 Cr+, straightness 0.6+)"}


def candidates(X, start):
    """Every evening: setups (breakout / ready at pivot / pullback to a rising EMA) in liquid stocks, with each A+ check."""
    c, h, l, v = X["c"], X["h"], X["l"], X["v"]
    piv, e21, e50 = X["pivot"], X["e21"], X["e50"]
    bo = (c > piv) & (X["chg"] > 0)
    ready = ~bo & (c >= piv * 0.97) & (X["rng10"] <= 15)
    pb = ~bo & ~ready & (((l <= e21 * 1.015) & (c > e21) & (e21 > e21.shift(5))) | ((l <= e50 * 1.015) & (c > e50) & (e50 > e50.shift(5))))
    kind = pd.DataFrame("", index=c.index, columns=c.columns)
    kind = kind.mask(pb, "pullback").mask(ready, "ready").mask(bo, "breakout")
    setup = (kind != "") & X["liq"]
    entry = h * 1.002
    stop = l.rolling(5).min() * 0.995
    out = []
    A = {k: X[k].to_numpy() if hasattr(X[k], "to_numpy") else X[k] for k in ("c", "h", "l", "rs", "e21", "e50", "hi52", "rng10", "sellers", "chg", "r21", "turn", "r2", "v", "v50")}
    S = setup.to_numpy(bool)
    K = kind.to_numpy()
    EN, ST = entry.to_numpy(float), stop.to_numpy(float)
    ST2, FOC = X["stage2"].to_numpy(bool), X["focus"].to_numpy(bool)
    for t in range(start, len(c) - 1):
        for j in np.where(S[t])[0]:
            e_, s_ = EN[t, j], ST[t, j]
            if not (e_ > s_ > 0):
                continue
            sp = (e_ - s_) / e_ * 100
            cl, hi, lo = A["c"][t, j], A["h"][t, j], A["l"][t, j]
            kd = K[t, j]
            rng = hi - lo
            out.append((t, j, kd, e_, s_, sp, {
                "stage2": bool(ST2[t, j]),
                "rs80": bool(A["rs"][t, j] >= 80),
                "focus": bool(FOC[t, j]),
                "notext": bool(cl / A["e21"][t, j] - 1 <= 0.10 and cl / A["e50"][t, j] - 1 <= 0.25),
                "stopfit_full": bool(1.5 <= sp <= 10), "stopfit_half": bool(1.5 <= sp <= 5),
                "overhead": bool(kd == "breakout" or cl >= A["hi52"][t, j] * 0.85),
                "strongbo": bool(kd != "breakout" or (A["v"][t, j] >= 1.5 * A["v50"][t, j] and rng > 0 and (cl - lo) / rng >= 0.5)),
                "tight": bool(kd == "pullback" or A["rng10"][t, j] <= 12),
                "sellers": bool(A["sellers"][t, j] < 3),
                "nochase": bool(A["chg"][t, j] <= 7 and A["r21"][t, j] <= 40),
                "liqsmooth": bool(A["turn"][t, j] >= 10 and A["r2"][t, j] >= 0.6),
            }, float(A["rs"][t, j]) if not np.isnan(A["rs"][t, j]) else 0.0))
    return out

def corp_factors(path):
    """NSE corporate actions -> {(symbol, ex-date): price factor for days BEFORE the ex-date}.
    Bonus a:b -> b/(a+b). Face value split / consolidation From X To Y -> Y/X. Demerger / capital reduction /
    spin-off: no ratio in the text, so they are marked and sized from the ex-date price move."""
    import json, re
    rows = json.load(open(path))["rows"]
    out, seen = {}, {}
    num = r"(\d+(?:\.\d+)?)"
    for r in rows:
        s = " ".join((r.get("subject") or "").split())
        sl = s.lower()
        sym, ex = r.get("symbol"), r.get("exDate")
        if not sym or not ex or ex == "-":
            continue
        try:
            exd = pd.Timestamp(pd.to_datetime(ex, format="%d-%b-%Y"))
        except Exception:
            continue
        f = None
        m = re.search(r"bonus\s*" + num + r"\s*:\s*" + num, sl)
        if m:
            a, b = float(m.group(1)), float(m.group(2))
            f = b / (a + b)
        elif "split" in sl or "sub-division" in sl or "sub division" in sl or "consolidat" in sl:
            m = re.findall(r"(?:rs\.?|re\.?)\s*" + num, sl)
            if len(m) >= 2:
                x, y = float(m[-2]), float(m[-1])
                if "consolidat" in sl and "capital reduction" in sl and len(m) >= 3:
                    x, y = float(m[0]), float(m[-1])
                if x > 0 and y > 0:
                    f = y / x
        elif any(k in sl for k in ("demerger", "spin", "scheme of arrangement", "capital reduction", "return of capital")):
            f = "move"
        if f is not None and (f == "move" or abs(f - 1) > 0.01):
            k = (sym, exd)
            if k in out and out[k] != "move" and f != "move":
                if s not in seen.get(k, set()):
                    out[k] = out[k] * f          # split and bonus on the same day: both apply
            elif k not in out or out[k] == "move":
                out[k] = f
            seen.setdefault(k, set()).add(s)
    return out


def adjust_panels(P, factors):
    """Re-do the split / bonus adjustment with NSE's corporate actions: for each action, the first trading day on or
    after the ex-date (within 3 days) gets its factor; earlier prices are multiplied by it, volume divided.
    If the panels' own adjustment (from NSE's previous close) already caught that day, it is not applied twice."""
    c = P["close"]
    dates = c.index
    raw_c = P["_raw_close"]
    F = pd.DataFrame(1.0, index=dates, columns=c.columns)
    already = P["_prev_flag"]
    n_applied, n_skip = 0, 0
    rawchg = raw_c / raw_c.ffill().shift(1)
    for (sym, exd), f in factors.items():
        if sym not in c.columns:
            continue
        pos = dates.searchsorted(exd)
        if pos <= 0 or pos >= len(dates):
            continue
        # NSE's ex-date and the day the price actually adjusted can differ by a few days: use the day, within
        # 7 calendar days either side, with the biggest drop (if the action should cut the price)
        lo_, hi_ = dates.searchsorted(exd - pd.Timedelta(days=7)), dates.searchsorted(exd + pd.Timedelta(days=7), side="right")
        win = rawchg[sym].iloc[max(1, lo_):hi_]
        expect_drop = f == "move" or f < 0.95
        if expect_drop and win.notna().any() and win.min() < 0.8:
            pos = dates.get_loc(win.idxmin())
        elif (dates[pos] - exd).days > 4:
            continue
        if already.iloc[pos][sym]:
            n_skip += 1
            continue
        prev_c = raw_c[sym].iloc[:pos].dropna()
        cur = raw_c[sym].iloc[pos]
        if not len(prev_c) or pd.isna(cur):
            continue
        move = cur / prev_c.iloc[-1]
        if f != "move" and move < 0.8 and abs(move / f - 1) > 0.12:
            f = move                             # the stated ratio and the real price move disagree (two actions, rights...): trust the move
        if f == "move":
            if move < 0.8:                       # a demerger that visibly cut the price
                f = move
            else:
                continue
        F.iloc[pos, F.columns.get_loc(sym)] = f
        n_applied += 1
    # Actions NSE's list does not carry (old symbols, demergers, capital returns). The price itself gives them away:
    # the whole jump is already there at the open (>30% down or >45% up, beyond any normal price band) and the
    # day then trades normally. A real crash (YESBANK, DHFL, JETAIRWAYS) opens near the old price and falls
    # during the day, so it is left alone.
    raw_o = raw_c * (P["open"] / P["close"])
    pc = raw_c.ffill().shift(1)
    og, cg = raw_o / pc, raw_c / pc
    gapday = pd.Series(dates, index=dates).diff().dt.days.fillna(99).values[:, None] <= 6
    hit = (((og < 0.70) & (cg < 0.75)) | ((og > 1.45) & (cg > 1.35))) & ((np.log(cg / og)).abs() < 0.25)
    hit &= gapday & (F == 1.0) & ~already
    n_gap = 0
    for i, j in zip(*np.where(hit.fillna(False).values)):
        F.iat[i, j] = og.iat[i, j]
        n_gap += 1
    adjust_panels.gap = n_gap
    cum = F.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    for k in ("open", "high", "low", "close"):
        P[k] = P[k] * cum
    P["vol"] = P["vol"] / cum
    return n_applied, n_skip
