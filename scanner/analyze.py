"""
Turns the price history into everything the pages show.

Plain-English summary of each idea:
  Stage 2       price above a rising 50/150/200-day average line, near its 52-week high, well above its 52-week low
  RS rating     how strong the stock has been over 3-12 months compared with every other stock (1-99)
  Linear trend  how straight and steady the last 3 months of price have been (R-squared of the price line, 0-1)
  Contraction   each pullback in the base is smaller than the one before, and the last 10 days are tight
  Pivot         the highest price of the last 40 days: the line a breakout has to clear
  Volume dry-up sellers have gone quiet: recent volume well under the 50-day average
  Pocket pivot  an up-day with more volume than any down-day of the last 10 days (quiet buying)
"""
import math
import re

import numpy as np
import pandas as pd

from . import flows as FL
from . import aplus as AX
from . import scans as SCN
from . import longterm as LT
from . import patterns as PT
from . import settings as S

ETF_RE = re.compile(r"(BEES|ETF|IETF|BETF|CASE|ADD|BETA|GROWW|LIQUID|GILT|GSEC|SDL|BOND|NIFTY|SENSEX|BANKNF|SILVER\d*$|GOLD\d*$|^MO[A-Z0-9]+$|SMALLCAP|MIDCAP|LARGECAP|SML\d|MID\d|FANG|NASDAQ|NAS100|HNGSNG|HANGSENG|B22$|PVTBAN|CONSUM\w*BEES|(50|100|150|250|500)$)")
READS = [["strength", "Broad strength"], ["healthy", "Healthy, improving"], ["mixed", "Mixed"], ["soft", "Soft"], ["weak", "Broad weakness"]]
BROAD_EXCL = ["50", "100", "150", "200", "250", "500", "Midcap", "Smallcap", "Microcap", "LargeMid", "Total", "Next", "Alpha",
              "Beta", "Quality", "Value", "Momentum", "Low Volatility", "Low-Volatility", "Equal", "Dividend", "Growth", "Shariah",
              "G-Sec", "Gsec", "Gilt", "Bond", "SDL", "Liquid", "Composite", "Debt", "Rate", "Arbitrage", "Multi", "Top ", "Free Float",
              "Sensex", "Index", "Leaders", "Quant", "Tata", "Aditya", "Mahindra", "Mahi", "Corporate", "India Corp", "Conglomerate", "Strategy", "Hedged", "Covered", "Benchmark", "Yield", "Plus", "Dollar", "Futures", "Long", "Short", "Inverse"]
STRIP = [("Nifty 50", "Nifty 50"), ("Nifty 500", "Nifty 500"), ("Nifty Midcap 100", "Midcap 100"), ("Nifty Smallcap 250", "Smallcap 250"), ("Nifty Microcap 250", "Microcap 250")]


def r1(x, d=1):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), d)


# ---------------------------------------------------------------- panels

GAPFIX = {"n": 0}          # bonus / split days fixed by the opening-gap rule in the last build_panels call


def build_panels(bhav):
    b = bhav.copy()
    b["_eq"] = (b["series"] == "EQ").astype(int)
    b = b.sort_values(["date", "symbol", "_eq"], ascending=[True, True, False]).drop_duplicates(["date", "symbol"])
    P = {k: b.pivot(index="date", columns="symbol", values=k).sort_index() for k in ["open", "high", "low", "close", "prev", "vol", "val_cr", "deliv"] if k in b.columns}
    for k in ("val_cr", "deliv"):
        if k not in P:   # older files may not carry these columns
            P[k] = P["close"] * np.nan
    # real trading days (before any filling): a halted or suspended stock must not look like a quiet, tight chart
    P["traded"] = P["close"].notna() & (P["vol"].fillna(0) > 0)
    c = P["close"]
    # Split / bonus adjustment: NSE's "previous close" already reflects the change, our stored close does not.
    ratio = P["prev"] / c.ffill().shift(1)
    f = ratio.where((ratio - 1).abs() > 0.03).where((ratio > 0.02) & (ratio < 50)).fillna(1.0)
    F = f.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    for k in ["open", "high", "low", "close"]:
        P[k] = (P[k] * F).ffill(limit=5)
    P["vol"] = (P["vol"] / F).fillna(0)
    # NSE's "previous close" is often NOT adjusted for a bonus or split, so the step above misses many. The price itself
    # gives them away: the whole jump is already there at the open (>30% down or >45% up from the last close, beyond any
    # normal price band) and the day then trades normally. A real crash opens near the old price and falls during the
    # day, so it is left alone. (Same rule as the research data; found 248 missed actions in liquid stocks, Dec 2026.)
    c = P["close"]
    pc = c.ffill().shift(1)
    og, cg = P["open"] / pc, c / pc
    near = pd.Series(c.index, index=c.index).diff().dt.days.fillna(99).values[:, None] <= 6
    with np.errstate(invalid="ignore", divide="ignore"):
        hit = (((og < 0.70) & (cg < 0.75)) | ((og > 1.45) & (cg > 1.35))) & (np.log(cg / og).abs() < 0.25) & near
    G = og.where(hit.fillna(False)).fillna(1.0)
    if (G != 1.0).any().any():
        G = G.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
        for k in ["open", "high", "low", "close"]:
            P[k] = P[k] * G
        P["vol"] = P["vol"] / G
    GAPFIX["n"] = int(hit.fillna(False).values.sum())
    # NSE files before Sep 2025 carry no turnover column: rebuild it as price x volume (matches NSE within ~1%)
    est = P["close"] * P["vol"] / 1e7
    P["val_cr"] = P["val_cr"].where(P["val_cr"] > 0, est).fillna(0)
    return P


_NSE_KIND = None


def _nse_kind():
    """NSE's own industry label per symbol (data/industry.csv): tells a real company from an ETF,
    so a stock like MOLBIO or MOBIKWIK is not hidden just because its name looks like a fund's."""
    global _NSE_KIND
    if _NSE_KIND is None:
        _NSE_KIND = {}
        try:
            import os
            p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "industry.csv")
            d = pd.read_csv(p, dtype=str).fillna("")
            for s, b, i in zip(d["symbol"], d.get("basic", ""), d.get("industry", "")):
                if b or i:
                    _NSE_KIND[s] = "fund" if re.search(r"Mutual Fund|ETF|Index Fund", b + " " + i, re.I) else "company"
        except Exception:
            pass
    return _NSE_KIND


def is_etf(sym):
    k = _nse_kind().get(sym)
    if k:
        return k == "fund"
    return bool(ETF_RE.search(sym))


# ---------------------------------------------------------------- helpers on panels

def ema(df, n):
    return df.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(df, n, mp=None):
    return df.rolling(n, min_periods=mp or n).mean()


def rs_rating(c, idx_row):
    """IBD-style weighted performance: last 3 months counted twice. Ranked 1-99."""
    first = c.iloc[: idx_row + 1].bfill().iloc[0]   # first price of stocks listed recently

    def ret(n):
        base = c.iloc[max(0, idx_row - n)].fillna(first)
        return c.iloc[idx_row] / base - 1
    raw = 0.4 * ret(63) + 0.2 * ret(126) + 0.2 * ret(189) + 0.2 * ret(250)
    return raw


def rank99(s):
    s = s.dropna()
    if s.empty:
        return s
    return (s.rank(pct=True) * 98 + 1).round().astype(int)


def linfit_r2(y):
    """R-squared and slope per column for a matrix (rows=time)."""
    n = y.shape[0]
    x = np.arange(n, dtype=float)
    x = x - x.mean()
    ym = y - y.mean(axis=0)
    sxy = (x[:, None] * ym).sum(axis=0)
    sxx = (x ** 2).sum()
    syy = (ym ** 2).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        r2 = sxy ** 2 / (sxx * syy)
        slope = sxy / sxx
    return r2, slope


# ---------------------------------------------------------------- main

def _nifty500_gate(idx):
    """Nifty 500 above its 50-day average? (the Tight-spot VCP market gate)"""
    try:
        ip = idx.pivot_table(index="date", columns="index", values="close").sort_index()
        s = ip["Nifty 500"].dropna()
        if len(s) < 50:
            return None
        sma = s.rolling(50).mean().iloc[-1]
        ok = bool(s.iloc[-1] > sma)
        return (ok, f"Nifty 500 {'above' if ok else 'BELOW'} its 50-day average ({s.iloc[-1]:,.0f} vs {sma:,.0f})" + ("" if ok else ": no new buys"))
    except Exception:
        return None


STD_BANDS = (2.0, 5.0, 10.0, 20.0)


def circuit_locks(bhav, bands, fno):
    """Stocks that closed locked at their price band today: up (closed at the day's high, up by the band) or
    down (closed at the low, down by the band). They cannot be bought (or sold) normally next morning."""
    d = bhav["date"].max()
    x = bhav[(bhav["date"] == d) & bhav["series"].isin(["EQ", "BE", "BZ", "SM", "ST"])].drop_duplicates("symbol")
    out = {}
    for r in x.itertuples():
        if r.symbol in fno or not (r.prev and r.prev > 0 and r.close > 0):
            continue
        chg = (r.close / r.prev - 1) * 100
        b = (bands.get(r.symbol) or {}).get("band")
        if b is None and bands:
            continue                                   # in the file with "No Band": no fixed limit
        cand = [b] if b else list(STD_BANDS)          # no band list: match the move to the nearest standard band
        for z in cand:                                 # the move must equal the band (within rounding to the tick)
            if abs(abs(chg) - z) > 0.25:
                continue
            if chg > 0 and r.close >= r.high * 0.9995:
                out[r.symbol] = {"side": "up", "band": z, "chg": round(chg, 2)}
            elif chg < 0 and r.close <= r.low * 1.0005:
                out[r.symbol] = {"side": "down", "band": z, "chg": round(chg, 2)}
            break
    return out


def drop_locked(D, locked):
    """Take circuit-locked stocks out of every buy list (search, stock pages and market breadth still see them)."""
    if not locked:
        return 0
    n = 0
    def keep(xs, key="sym"):
        nonlocal n
        if not isinstance(xs, list):
            return xs
        out = [z for z in xs if not (isinstance(z, dict) and z.get(key) in locked)]
        n += len(xs) - len(out)
        return out
    for k in ("swing", "cooking", "top10", "positional", "invest", "ipos"):
        D[k] = keep(D.get(k))
    ap = D.get("ap") or {}
    for k in ("aplus", "more", "near"):
        if k in ap:
            ap[k] = keep(ap[k])
    for sc in (D.get("sc") or {}).get("scans") or []:
        sc["rows"] = keep(sc.get("rows"), "s")
        if "rest" in sc:
            sc["rest"] = keep(sc.get("rest"), "s")
    return n


def analyze(bhav, idx, uni, ind=None, themes=None, size_map=None, bands=None, fno=None):
    P_full = build_panels(bhav)
    P = {k: x.iloc[-S.HISTORY_DAYS:] for k, x in P_full.items()}   # daily work uses the last ~15 months
    c, h, l, o, v, val = P["close"], P["high"], P["low"], P["open"], P["vol"], P["val_cr"]
    dates = c.index
    T = len(dates) - 1
    last = dates[-1]

    # sector map
    sec = dict(zip(uni["symbol"], uni["industry"])) if len(uni) else {}
    names = dict(zip(uni["symbol"], uni["company"])) if len(uni) else {}

    # liquid universe (today)
    # liquid universe needs REAL trades: all of the last 3 sessions, and at most 1 missing day in the last 10
    # (since listing). Forward-filled flat days from a halt or suspension are not allowed to pass as a tight setup.
    tr = P["traded"]
    traded = tr.iloc[-3:].all()
    listed = tr.cumsum() > 0
    gaps10 = (listed & ~tr).iloc[-10:].sum()
    turn20 = val.iloc[-20:].replace(0, np.nan).mean()   # days it traded (new listings have few)
    syms = [s for s in c.columns if traded.get(s, False) and gaps10.get(s, 0) <= 1 and turn20.get(s, 0) >= S.MIN_TURNOVER_CR
            and c[s].iloc[-1] >= S.MIN_PRICE and (s in sec or not is_etf(s))]
    halted = [s for s in c.columns if turn20.get(s, 0) >= S.MIN_TURNOVER_CR and not (traded.get(s, False) and gaps10.get(s, 0) <= 1)
              and c[s].notna().iloc[-1]]
    c, h, l, o, v, val = c[syms], h[syms], l[syms], o[syms], v[syms], val[syms]
    sector = pd.Series({s: sec.get(s, "Other") for s in syms})

    e10, e21, e50, e200 = ema(c, 10), ema(c, 21), ema(c, 50), ema(c, 200)
    s50, s150, s200 = sma(c, 50), sma(c, 150, 120), sma(c, 200, 150)
    hi52, lo52 = h.rolling(250, min_periods=60).max(), l.rolling(250, min_periods=60).min()
    cprev = c.shift(1)
    tr = np.fmax(np.fmax(h - l, (h - cprev).abs()), (l - cprev).abs())
    atr14 = tr.rolling(14, min_periods=10).mean()
    v50 = v.shift(1).rolling(50, min_periods=20).mean()

    # ---------- market read history (one value per day)
    p50 = ((c > s50).sum(axis=1) / s50.notna().sum(axis=1).replace(0, np.nan) * 100)
    def net_highs(n):
        hh = (h > h.shift(1).rolling(n, min_periods=n).max()).sum(axis=1)
        ll = (l < l.shift(1).rolling(n, min_periods=n).min()).sum(axis=1)
        valid = h.shift(1).rolling(n, min_periods=n).max().notna().sum(axis=1) > len(syms) * 0.5
        return hh.where(valid), ll.where(valid)
    h1, l1 = net_highs(21)
    h6, l6 = net_highs(126)
    h52, l52 = net_highs(250)
    n1 = h1 - l1

    def read_of(p, n):
        if p is None or (isinstance(p, float) and math.isnan(p)):
            return None
        n = 0 if n is None or (isinstance(n, float) and math.isnan(n)) else n
        if p >= 65 and n > 0:
            return "strength"
        if p >= 55 and n > 0:
            return "healthy"
        if p >= 40:
            return "mixed"
        if p >= 30:
            return "soft"
        return "weak"
    reads = [read_of(r1(p50.iloc[i]), n1.iloc[i]) if s50.iloc[i].notna().sum() > 50 else None for i in range(len(dates))]

    # ---------- per-stock measures for the last day
    L = lambda df: df.iloc[-1]
    close = L(c)
    ret = lambda n: (close / c.iloc[max(0, T - n)] - 1) * 100
    rs_raw = rs_rating(c, T)
    rs = rank99(rs_raw).reindex(syms)

    # RS line vs Nifty 500 (or the median stock if the index file is missing)
    bench = None
    if len(idx):
        ip = idx.pivot_table(index="date", columns="index", values="close").reindex(dates).ffill()
        for name in ["Nifty 500", "NIFTY 500", "Nifty 50"]:
            if name in ip.columns and ip[name].notna().sum() > 60:
                bench = ip[name]
                break
    if bench is None:
        bench = (c / c.iloc[0]).median(axis=1)
    rsl = c.div(bench, axis=0)
    rsl_high = L(rsl) >= rsl.iloc[-63:].max() * 0.998
    price_off_63 = (close / h.iloc[-63:].max() - 1) * 100

    pivot = h.iloc[-S.PIVOT_LOOKBACK - 1:-1].max()
    below_pivot = (1 - close / pivot) * 100          # positive = under the pivot
    rng10 = (h.iloc[-10:].max() - l.iloc[-10:].min()) / close * 100
    rng5 = (h.iloc[-5:].max() - l.iloc[-5:].min()) / close * 100
    seg = [((h.iloc[a:b].max() - l.iloc[a:b].min()) / h.iloc[a:b].max() * 100) for a, b in [(-60, -40), (-40, -20), (-20, None)]]
    contracting = (seg[0] > seg[1] * 1.15) & (seg[1] > seg[2] * 1.15)   # each swing clearly smaller
    atr_ratio = atr14.iloc[-1] / atr14.iloc[-50:].mean()
    vdry = v.iloc[-10:].mean() / L(v50)
    vdry5 = v.iloc[-5:].mean() / L(v50)
    vtoday = L(v) / L(v50)

    up = c > cprev
    down_v = v.where(~up)
    max_down10 = down_v.shift(1).rolling(10, min_periods=5).max()
    ppv = up & (v > max_down10)
    ppv15 = ppv.iloc[-15:].sum()

    Y = np.log(c.iloc[-63:].values)
    r2, slope = linfit_r2(Y)
    r2 = pd.Series(r2, index=syms)
    slope = pd.Series(slope, index=syms)
    above21 = (c.iloc[-40:] > e21.iloc[-40:]).mean()

    rising200 = L(s200) > s200.iloc[-22] if T >= 22 else pd.Series(False, index=syms)
    stage2 = ((close > L(s150)) & (close > L(s200).fillna(L(s150))) & (L(s50) > L(s150)) & (L(s150) > L(s200).fillna(L(s150) * 0.99))
              & (rising200 | L(s200).isna()) & (close > L(s50)) & (close >= L(lo52) * 1.25) & (close >= L(hi52) * 0.75))
    s150_slope = (L(s150) / s150.iloc[-22] - 1) * 100
    stage = pd.Series("Stage 1/3 (sideways)", index=syms)
    stage[(close < L(s150)) & (s150_slope < -0.5)] = "Stage 4 (falling)"
    stage[stage2] = "Stage 2 (rising)"
    stage[L(s150).isna()] = "New listing"

    stack = (close > L(e10)).astype(int) + (L(e10) > L(e21)).astype(int) + (L(e21) > L(e50)).astype(int) + (L(e50) > L(e200)).astype(int) + (close > L(e200)).astype(int)
    from_high = (close / L(hi52) - 1) * 100
    day_range = L(h) - L(l)
    nr7 = (day_range <= (h - l).iloc[-7:].min()) & (L(h) <= h.iloc[-2]) & (L(l) >= l.iloc[-2])
    deliv_now = P["deliv"][syms].iloc[-1]
    deliv_avg = P["deliv"][syms].iloc[-21:-1].mean()

    M = pd.DataFrame({
        "sym": syms, "sector": sector, "close": close, "chg": ret(1), "r5": ret(5), "r21": ret(21), "r63": ret(63), "r126": ret(126),
        "rs": rs, "stage2": stage2, "stage": stage, "from_high": from_high, "pivot": pivot, "below": below_pivot,
        "rng10": rng10, "rng5": rng5, "contract": contracting, "atr_ratio": atr_ratio, "vdry": vdry, "vdry5": vdry5, "vtoday": vtoday,
        "ppv15": ppv15, "ppv_today": L(ppv), "r2": r2.where(slope > 0, 0), "above21": above21, "stack": stack,
        "e10": L(e10), "e21": L(e21), "e50": L(e50), "e200": L(e200), "turn": turn20[syms], "rsl_high": rsl_high,
        "off63": price_off_63, "nr7": nr7, "atrp": atr14.iloc[-1] / close * 100, "deliv": deliv_now, "deliv_avg": deliv_avg,
        "low_today": L(l), "high_today": L(h), "open_today": L(o), "prev_close": c.iloc[-2],
    }, index=syms)

    # ---------- sectors (industry groups)
    def sector_stats(t):
        ct = c.iloc[t]
        st2 = (ct > s50.iloc[t]) & (s50.iloc[t] > s150.iloc[t]) & (ct > s150.iloc[t])
        df = pd.DataFrame({
            "sector": sector, "r21": (ct / c.iloc[max(0, t - 21)] - 1) * 100, "r63": (ct / c.iloc[max(0, t - 63)] - 1) * 100,
            "r5": (ct / c.iloc[max(0, t - 5)] - 1) * 100, "r1": (ct / c.iloc[t - 1] - 1) * 100,
            "st2": st2, "a50": ct > e50.iloc[t], "nh": ct >= hi52.iloc[t] * 0.9, "rs": rank99(rs_rating(c, t)).reindex(syms),
        })
        g = df[df["sector"] != "Other"].groupby("sector")
        out = pd.DataFrame({"n": g.size(), "r1": g["r1"].median(), "r5": g["r5"].median(), "r21": g["r21"].median(), "r63": g["r63"].median(),
                            "st2": g["st2"].mean() * 100, "a50": g["a50"].mean() * 100, "nh": g["nh"].mean() * 100, "rs": g["rs"].mean()})
        out = out[out["n"] >= 4]
        comp = (out["r21"].rank(pct=True) * .25 + out["r63"].rank(pct=True) * .25 + out["st2"].rank(pct=True) * .2
                + out["nh"].rank(pct=True) * .15 + out["rs"].rank(pct=True) * .15)
        out["score"] = (comp.rank(pct=True) * 100).round().astype(int)
        return out.sort_values(["score", "rs"], ascending=False)
    secs = sector_stats(T)
    prev_secs = sector_stats(max(T - 5, 0))
    prev_rank = {s: i + 1 for i, s in enumerate(prev_secs.index)}
    top_secs = list(secs.index[: S.TOP_SECTORS])

    # ---------- setups
    M["top_sector"] = M["sector"].isin(top_secs)
    M["sector_rank"] = M["sector"].map({s: i + 1 for i, s in enumerate(secs.index)})
    def nz(x):
        return 0 if x is None or pd.isna(x) else x

    def score(r):
        sc = nz(r.rs) / 99 * 25
        sc += 15 if r.top_sector else (8 if nz(r.sector_rank) and r.sector_rank <= 15 else 0)
        sc += max(0, min(15, (12 - r.rng10) / 8 * 15)) if pd.notna(r.rng10) else 0
        sc += max(0, min(10, (1.2 - r.vdry) / 0.6 * 10)) if pd.notna(r.vdry) else 0
        sc += nz(r.r2) * 15
        sc += r.stack * 2
        sc += max(0, min(10, (25 + r.from_high) / 25 * 10)) if pd.notna(r.from_high) else 0
        return int(round(min(100, sc)))
    M["score"] = [score(r) for r in M.itertuples()]

    def plan(r, kind):
        if kind == "breakout":
            entry, stop = r.high_today * 1.002, r.low_today * 0.995
        elif kind == "pullback":
            entry, stop = r.high_today * 1.002, l[r.sym].iloc[-3:].min() * 0.995
        else:
            entry, stop = r.pivot * 1.002, l[r.sym].iloc[-5:].min() * 0.995
        risk = (entry - stop) / entry * 100
        return {"entry": r1(entry, 2), "stop": r1(stop, 2), "risk": r1(risk, 1), "t2": r1(entry + 2 * (entry - stop), 2), "t3": r1(entry + 3 * (entry - stop), 2),
                "wide": bool(risk > S.MAX_RISK_PCT)}

    swing = []
    lead = M[(M["stage2"]) & (M["rs"] >= S.MIN_RS)]
    for r in lead.itertuples():
        kinds, why = [], []
        broke = r.close > r.pivot and r.prev_close <= r.pivot * 1.005
        if broke and r.vtoday >= S.BREAKOUT_VOL_X and (r.close - r.low_today) >= 0.6 * max(r.high_today - r.low_today, 1e-9):
            kinds.append("breakout")
            why.append(f"Closed above the {S.PIVOT_LOOKBACK}-day high (₹{r.pivot:,.2f}) on {r.vtoday:.1f}x normal volume")
        elif 0 <= r.below <= S.NEAR_PIVOT_PCT and r.rng10 <= S.TIGHT_RANGE_PCT and r.close > r.e21:
            kinds.append("ready")
            why.append(f"{r.below:.1f}% under its pivot ₹{r.pivot:,.2f}; last 10 days moved only {r.rng10:.1f}%")
        touched = [n for n, e in (("10", r.e10), ("21", r.e21), ("50", r.e50)) if r.low_today <= e * (1 + S.PULLBACK_TOUCH_PCT / 100) and r.close >= e * 0.995]
        if not kinds and touched and r.r63 >= 20 and r.vdry5 < 1.0 and r.close >= r.open_today:
            kinds.append("pullback")
            why.append(f"Pulled back to the {touched[0]}-day EMA and held it, on lighter volume")
        if not kinds:
            continue
        k = kinds[0]
        swing.append({"kind": k, "why": why[0], "plan": plan(r, k), **row_out(r, names)})
    swing.sort(key=lambda x: ({"breakout": 0, "ready": 1, "pullback": 2}[x["kind"]], -x["score"]))
    # keep the best of each kind
    out_sw, cnt = [], {}
    for s in sorted(swing, key=lambda x: -x["score"]):
        cnt[s["kind"]] = cnt.get(s["kind"], 0) + 1
        if len(out_sw) < S.MAX_SWING:
            out_sw.append(s)
    swing_syms = {s["sym"] for s in out_sw}

    # ---------- Top 10: the most complete breakout setups in the whole market
    sec_rank = {s: i + 1 for i, s in enumerate(secs.index)}
    cands = []
    for r in M[(M["stage2"]) & (M["rs"] >= S.MIN_RS)].itertuples():
        broke = r.close > r.pivot and r.prev_close <= r.pivot * 1.005 and r.vtoday >= S.BREAKOUT_VOL_X
        if not (broke or 0 <= r.below <= 6):
            continue
        kind = "breakout" if broke else "ready"
        p = plan(r, kind)
        b = nz(r.rs) / 99 * 20
        srank = sec_rank.get(r.sector, 99)
        b += 12 if srank <= S.TOP_SECTORS else 6 if srank <= 12 else 0
        b += max(0, min(15, (12 - r.rng10) / 8 * 15)) + (5 if r.contract else 0)
        b += 15 if broke or r.below <= 3 else 8
        b += (6 if r.vdry <= 0.8 else 3 if r.vdry <= 1 else 0) + min(4, 2 * r.ppv15)
        b += nz(r.r2) * 12 + r.stack * 1.2
        b += 5 if r.from_high >= -5 else 3 if r.from_high >= -15 else 0
        if p["wide"]:
            b -= 10
        above = [n for n, e in (("10", r.e10), ("21", r.e21), ("50", r.e50)) if r.close > e]
        vol_ok = broke or r.vdry <= 0.9 or r.ppv15 >= 1
        checks = [
            ["Leading sector", srank <= S.TOP_SECTORS, f"{r.sector} is #{srank} of {len(secs)} sectors" if srank < 99 else "sector not ranked"],
            ["Stage 2", True, f"above rising 50/150/200-day lines, {abs(r.from_high):.1f}% from 52-week high"],
            ["Linear price structure", nz(r.r2) >= 0.75, f"trend straightness {nz(r.r2):.2f} (1.00 = perfectly straight)"],
            ["Tight contraction near pivot", r.rng10 <= S.TIGHT_RANGE_PCT and (broke or r.below <= 6),
             (f"broke out of a {r.rng10:.1f}% range" if broke else f"last 10 days moved {r.rng10:.1f}%, {r.below:.1f}% under pivot ₹{r.pivot:,.2f}") + (", swings shrinking" if r.contract else "")],
            ["Volume near key levels", bool(vol_ok),
             f"breakout volume {r.vtoday:.1f}x average" if broke else f"volume {r.vdry:.2f}x average (quiet)" + (f", {int(r.ppv15)} pocket pivot{'s' if r.ppv15 != 1 else ''}" if r.ppv15 else "")],
            ["Above key EMAs", len(above) == 3, ("above the " + "/".join(above) + "-day EMA") if above else "below the 10/21/50-day EMAs"],
        ]
        cands.append({"kind": kind, "plan": p, "beauty": int(round(max(0, min(100, b)))), "checks": checks,
                      "met": sum(1 for c in checks if c[1]), **row_out(r, names)})
    cands.sort(key=lambda x: (-x["met"], -x["beauty"]))
    top10, per_sec = [], {}
    for cd in cands:
        if per_sec.get(cd["sector"], 0) >= 2:
            continue
        per_sec[cd["sector"]] = per_sec.get(cd["sector"], 0) + 1
        top10.append(cd)
        if len(top10) == 10:
            break

    # ---------- cooking (early setups)
    cook = []
    lo_hist = l
    for r in M[(M["rs"] >= 50)].itertuples():
        if r.sym in swing_syms:
            continue
        tags = []
        if r.stage2 and S.NEAR_PIVOT_PCT < r.below <= S.COOKING_MAX_BELOW_PIVOT and r.contract and r.vdry < 0.9 and r.rs >= 60:
            tags.append(("tight", f"Base is tightening: swings of {seg[0][r.sym]:.0f}% → {seg[1][r.sym]:.0f}% → {seg[2][r.sym]:.0f}%, volume quieter"))
        if T > 70:
            was_weak = c[r.sym].iloc[-60] < s150[r.sym].iloc[-60] if pd.notna(s150[r.sym].iloc[-60]) else False
            e50_up = e50[r.sym].iloc[-1] > e50[r.sym].iloc[-11]
            hl = lo_hist[r.sym].iloc[-20:].min() > lo_hist[r.sym].iloc[-40:-20].min()
            if was_weak and e50_up and hl and r.close > r.e50 and r.close > r.e21:
                tags.append(("coc", "Change of character: back above a rising 50-day EMA, making higher lows after a fall"))
        if r.rsl_high and r.off63 <= -3 and r.rs >= 60:
            tags.append(("rslead", f"RS line at a 3-month high while price is still {abs(r.off63):.0f}% below its high"))
        if r.ppv15 >= 2 and r.below <= 12 and r.close > r.e21:
            tags.append(("ppv", f"{int(r.ppv15)} pocket pivots (quiet buying days) in the last 15 sessions"))
        if r.stage2 and r.vdry5 <= 0.6 and any(abs(r.close / e - 1) <= 0.03 and r.close >= e * 0.995 for e in (r.e21, r.e50)):
            tags.append(("dry", f"Resting on its 21/50-day EMA with volume dried up to {r.vdry5:.1f}x normal"))
        if r.nr7 and r.stage2 and r.below <= 10:
            tags.append(("nr7", "Narrowest day of the last 7, inside yesterday's range: price is coiling"))
        if not tags:
            continue
        cook.append({"tags": [t[0] for t in tags], "notes": [t[1] for t in tags],
                     "watch": f"Watch for a close above ₹{r.pivot:,.2f} on strong volume" if r.below > 0 else "Watch for a tight pause near the high",
                     **row_out(r, names)})
    cook.sort(key=lambda x: (-len(x["tags"]), -x["score"]))
    cook = cook[: S.MAX_COOKING]

    # ---------- new listings (IPOs) seen inside our history window
    first_pos = pd.Series(dates.get_indexer(c.notna().idxmax()), index=syms)
    fund = re.compile(r"(NIF|NIFTY|BEES|ETF|IETF|SENSEX|NEXT50|MID150|SML250|GOLD|SILVER|LIQUID|BANKN|PSUBNK|ITBEES|MOM\d*|ALPHA\d*)$")
    ipo_syms = [x for x in syms if first_pos[x] > 5 and T - first_pos[x] >= 3 and not is_etf(x) and not fund.search(x)]
    ipos = []
    for x in ipo_syms:
        fp = int(first_pos[x])
        cc, hh, ll, oo, vv = c[x].iloc[fp:], h[x].iloc[fp:], l[x].iloc[fp:], o[x].iloc[fp:], v[x].iloc[fp:]
        days = len(cc)
        list_px = oo.iloc[0] if pd.notna(oo.iloc[0]) else cc.iloc[0]
        hi_since = hh.iloc[:-1].max() if days > 1 else hh.iloc[0]
        lo_since = ll.min()
        cl = cc.iloc[-1]
        e10x = cc.ewm(span=10, adjust=False).mean().iloc[-1]
        e21x = cc.ewm(span=21, adjust=False).mean().iloc[-1]
        vavg = vv.iloc[3:-1].mean() if days > 8 else vv.iloc[:-1].mean()
        vt = vv.iloc[-1] / vavg if vavg and vavg > 0 else None
        rng = (hh.iloc[-10:].max() - ll.iloc[-10:].min()) / cl * 100
        # the base before today: a wide breakout-attempt day must not knock a tight base off the list
        rng_prev = (hh.iloc[-11:-1].max() - ll.iloc[-11:-1].min()) / cc.iloc[-2] * 100 if days >= 12 else rng
        depth = (1 - lo_since / hh.max()) * 100
        below_hi = (1 - cl / hi_since) * 100
        tags = []
        if cl > hi_since and vt and vt >= S.BREAKOUT_VOL_X and days >= 8:
            tags.append(("ipo_break", f"Closed at a new high since listing on {vt:.1f}x its usual volume"))
        elif hh.iloc[-1] > hi_since and cl <= hi_since and vt and vt >= 1.5 and days >= 15 and min(rng, rng_prev) <= 12:
            tags.append(("ipo_try", f"Pushed above its high since listing (₹{hi_since:,.2f}) today on {vt:.1f}x volume but closed {below_hi:.1f}% under it. "
                                    f"Watch for a close above ₹{hi_since:,.2f}"))
        elif 0 <= below_hi <= 8 and min(rng, rng_prev) <= 12 and days >= 15:
            tags.append(("ipo_base", f"Only {below_hi:.1f}% under its high since listing, the base before today moved {rng_prev:.1f}%"))
        if days >= 25 and 12 <= depth <= 45 and cl > e21x and below_hi > 8:
            tags.append(("ipo_first", f"Building its first base: fell {depth:.0f}% after listing, now back above its 21-day EMA"))
        if cl > list_px * 1.0 and not tags and cl > e21x:
            tags.append(("ipo_above", "Holding above its listing price and its 21-day EMA"))
        sc = 0
        sc += max(0, 30 - max(below_hi, 0) * 1.5)
        sc += 20 if cl > list_px else 0
        sc += max(0, min(20, (15 - rng) / 10 * 20))
        sc += 15 if cl > e21x else 0
        sc += 15 if cl > e10x else 0
        ipos.append({
            "sym": x, "name": names.get(x, ""), "sector": sector[x], "top": sector[x] in top_secs, "listed": dates[fp].strftime("%d %b %Y"),
            "days": days, "list_px": r1(list_px, 2), "close": r1(cl, 2), "chg": r1(M.at[x, "chg"]), "since": r1((cl / list_px - 1) * 100),
            "hi_since": r1(hi_since, 2), "below_hi": r1(below_hi), "depth": r1(depth, 0), "rng10": r1(rng), "vtoday": r1(vt, 1) if vt else None,
            "above": [n for n, e in (("10", e10x), ("21", e21x)) if cl > e], "rs": int(M.at[x, "rs"]) if pd.notna(M.at[x, "rs"]) else None,
            "tags": [t[0] for t in tags], "notes": [t[1] for t in tags], "score": int(round(min(100, sc))), "turn": r1(M.at[x, "turn"], 0),
            "pivot": r1(hi_since, 2),
        })
    ipos.sort(key=lambda d: (0 if d["tags"] and d["tags"][0] in ("ipo_break", "ipo_try", "ipo_base") else 1, -d["score"]))

    # ---------- chart patterns (falling channel, retest, rectangle, launch and coil)
    nb = S.CHART_BARS
    start = T - nb + 1
    def to_chart(ln):
        i0, y0, i1, y1, kind = ln
        j0, j1 = i0 - start, i1 - start
        if j1 <= 0:
            return None
        if j0 < 0:
            y0 = y0 + (y1 - y0) * (0 - j0) / (j1 - j0) if j1 != j0 else y0
            j0 = 0
        return [int(j0), r1(y0, 2), int(j1), r1(y1, 2), kind]
    v50_last, e50v = L(v50), e50
    pats = []
    for x in syms:
        try:
            hs = PT.detect(o[x].values, h[x].values, l[x].values, c[x].values, v[x].values, e50v[x].values, v50_last[x], M.at[x, "atrp"])
        except Exception:
            continue
        r = M.loc[x]
        for hit in hs:
            e_, s_ = float(hit["entry"]), float(hit["stop"])
            if not (e_ > s_ > 0):
                continue
            risk = (e_ - s_) / e_ * 100
            tg = hit.get("target") or e_ + 2 * (e_ - s_)
            pats.append({"p": hit["p"], "early": hit["early"], "note": hit["note"],
                         "plan": {"entry": r1(e_, 2), "stop": r1(s_, 2), "risk": r1(risk, 1), "target": r1(tg, 2), "t2": r1(e_ + 2 * (e_ - s_), 2),
                                  "wide": bool(risk > S.MAX_RISK_PCT)},
                         "lines": [z for z in (to_chart(ln) for ln in hit["lines"]) if z],
                         "above200": bool(pd.notna(r["e200"]) and r["close"] > r["e200"]),
                         **row_out(next(M.loc[[x]].itertuples()), names)})
    # best first inside each pattern: confirmed before early, then stocks above the 200 EMA, then score
    pats.sort(key=lambda d: (d["p"], d["early"], not d["above200"], -d["score"]))
    kept, per = [], {}
    for d in pats:
        key = (d["p"], d["early"])
        per[key] = per.get(key, 0) + 1
        if per[key] <= 20:
            kept.append(d)
    pats = kept

    # ---------- Stage 2 table
    st2 = M[M["stage2"]].sort_values(["rs", "score"], ascending=False).head(S.MAX_STAGE2_TABLE)
    stage2_rows = [row_out(r, names) for r in st2.itertuples()]

    # ---------- A+ list: market cycle, sector rotation, reasons not to trade
    try:
        AP = AX.build({"c": c, "h": h, "l": l, "v": v, "e21": e21, "e50": e50, "v50": v50, "M": M, "syms": syms, "sector": sector,
                   "names": names, "T": T, "dates": dates, "reads": reads, "P_full": P_full, "idx": idx, "sector_stats": sector_stats,
                   "secs": secs, "cands": cands, "swing_all": swing, "pats": pats,
                   "ind": ind if ind is not None else pd.DataFrame(), "themes": themes or {}})
    except Exception as e:      # a problem here must never stop the rest of the site from updating
        import traceback
        traceback.print_exc()
        AP = {"cycle": {"mode": "half", "stage": 1, "stage_txt": "unknown", "stage_say": f"Could not work out the cycle today ({type(e).__name__}).", "hist": {"d": [], "s": [], "p200": []}},
              "levels": {"sector": [], "industry": [], "theme": []}, "focus": {"sector": [], "industry": [], "theme": []}, "n_classified": 0, "aplus": [], "more": [], "near": [], "n_cands": 0, "n_checked": 0, "reasons": [], "rules": {}, "weeks": []}

    # ---------- charts for listed stocks
    want = [d["sym"] for d in AP["aplus"] + AP["more"] + AP["near"]] + [d["sym"] for d in pats] + [s["sym"] for s in top10] + [s["sym"] for s in out_sw] + [s["sym"] for s in cook] + [r["sym"] for r in stage2_rows[:40]] + [d["sym"] for d in ipos]
    ipo_pv = {d["sym"]: d["hi_since"] for d in ipos}
    nb = S.CHART_BARS
    charts = {}
    for s in dict.fromkeys(want):
        charts[s] = {
            "o": [r1(x, 2) for x in o[s].iloc[-nb:]], "h": [r1(x, 2) for x in h[s].iloc[-nb:]], "l": [r1(x, 2) for x in l[s].iloc[-nb:]],
            "c": [r1(x, 2) for x in c[s].iloc[-nb:]], "v": [int(x) if pd.notna(x) else 0 for x in v[s].iloc[-nb:]],
            "e10": [r1(x, 2) for x in e10[s].iloc[-nb:]], "e21": [r1(x, 2) for x in e21[s].iloc[-nb:]], "e50": [r1(x, 2) for x in e50[s].iloc[-nb:]],
            "pv": ipo_pv.get(s, r1(M.at[s, "pivot"], 2)),
        }

    # ---------- leading sectors with their best stocks
    lead_secs = []
    for i, sname in enumerate(top_secs):
        row = secs.loc[sname]
        mem = M[M["sector"] == sname].sort_values(["stage2", "rs"], ascending=False)
        lead_secs.append({
            "name": sname, "rank": i + 1, "score": int(row["score"]), "was": prev_rank.get(sname), "n": int(row["n"]),
            "r1": r1(row["r1"]), "r5": r1(row["r5"]), "r21": r1(row["r21"]), "r63": r1(row["r63"]), "st2": r1(row["st2"], 0),
            "nh": r1(row["nh"], 0), "setups": sum(1 for s in out_sw if s["sector"] == sname),
            "stocks": [{"sym": r.sym, "rs": int(r.rs) if pd.notna(r.rs) else None, "r5": r1(r.r5), "from_high": r1(r.from_high), "stage2": bool(r.stage2),
                        "chg": r1(r.chg), "r21": r1(r.r21), "turn": r1(r.turn, 0), "name": names.get(r.sym, "")} for r in mem.head(5).itertuples()],
        })
    sec_rows = [{"name": n, "rank": i + 1, "was": prev_rank.get(n), "score": int(r["score"]), "n": int(r["n"]), "r1": r1(r["r1"]), "r5": r1(r["r5"]),
                 "r21": r1(r["r21"]), "r63": r1(r["r63"]), "st2": r1(r["st2"], 0), "a50": r1(r["a50"], 0), "nh": r1(r["nh"], 0), "rs": r1(r["rs"], 0)}
                for i, (n, r) in enumerate(secs.iterrows())]

    # ---------- NSE sector indices
    idx_rows, strip = [], []
    if len(idx):
        ip = idx.pivot_table(index="date", columns="index", values="close").sort_index()
        def iret(s, n):
            ss = s.dropna()
            return None if len(ss) <= n else r1((ss.iloc[-1] / ss.iloc[-1 - n] - 1) * 100)
        for full, short in STRIP:
            if full in ip.columns:
                strip.append({"name": short, "chg": iret(ip[full], 1), "r21": iret(ip[full], 21),
                              "d": ip[full].dropna().index[-1].strftime("%Y-%m-%d") if ip[full].notna().any() else None})
        rows = []
        for name in ip.columns:
            s = ip[name].dropna()
            if len(s) < 30 or any(w.lower() in name.lower() for w in BROAD_EXCL) or not name.lower().startswith("nifty"):
                continue
            rows.append({"name": name.replace("Nifty ", "").replace("NIFTY ", ""), "r1": iret(s, 1), "r5": iret(s, 5), "r21": iret(s, 21), "r63": iret(s, 63),
                         "r250": iret(s, 250), "off": r1((s.iloc[-1] / s.iloc[-250:].max() - 1) * 100)})
        if rows:
            df = pd.DataFrame(rows)
            comp = df["r21"].rank(pct=True).fillna(0) * .35 + df["r63"].rank(pct=True).fillna(0) * .35 + df["r5"].rank(pct=True).fillna(0) * .1 + df["off"].rank(pct=True).fillna(0) * .2
            df["score"] = (comp.rank(pct=True) * 100).round().astype(int)
            idx_rows = df.sort_values("score", ascending=False).to_dict("records")

    # ---------- market read text
    t = T
    pp = r1(p50.iloc[t], 0)
    today = {"p50": pp, "h1": int(h1.iloc[t] or 0), "l1": int(l1.iloc[t] or 0), "h6": int(h6.iloc[t] or 0) if pd.notna(h6.iloc[t]) else None,
             "l6": int(l6.iloc[t] or 0) if pd.notna(l6.iloc[t]) else None, "h52": int(h52.iloc[t]) if pd.notna(h52.iloc[t]) else None,
             "l52": int(l52.iloc[t]) if pd.notna(l52.iloc[t]) else None}
    yday = {"n1": r1(n1.iloc[t - 1], 0), "n6": r1((h6 - l6).iloc[t - 1], 0), "n52": r1((h52 - l52).iloc[t - 1], 0)}
    adv = int((M["chg"] > 0).sum()); dec = int((M["chg"] < 0).sum())
    read = reads[t] or "mixed"
    parts = [f"{pp:.0f}% of stocks are above their 50-day average." if pp is not None else ""]
    parts.append(f"{today['h1']} stocks made a one-month high and {today['l1']} made a one-month low.")
    if today["h6"] is not None:
        parts.append(f"Six-month highs {today['h6']}, six-month lows {today['l6']}.")
    if top_secs:
        parts.append(f"{top_secs[0]} is the strongest group" + (f", ahead of {top_secs[1]} and {top_secs[2]}." if len(top_secs) > 2 else "."))
    n50 = next((s for s in strip if s["name"] == "Nifty 50"), None)
    lede = " ".join(p for p in parts if p)

    LONG = LT.analyze_long(P_full, syms, M, names, top_secs)

    # ---------- scans hub, search index and stock profiles
    try:
        SC = SCN.build({"c": c, "o": o, "h": h, "l": l, "v": v, "e10": e10, "e21": e21, "e50": e50, "s50": s50, "s150": s150,
                        "v50": v50, "hi52": hi52, "lo52": lo52, "M": M, "syms": syms, "names": names, "dates": dates, "T": T, "AP": AP,
                        "rs_prev": rank99(rs_rating(c, max(T - 5, 0))), "top10": top10, "swing": out_sw, "swing_all": swing, "patterns": pats,
                        "cooking": cook, "ipos": ipos, "positional": LONG["positional"], "invest": LONG["invest"], "P_full": P_full,
                        "s200": s200, "market_gate": _nifty500_gate(idx),
                        "deliv": P["deliv"].reindex(index=c.index, columns=syms) if "deliv" in P else None})
    except Exception:
        import traceback
        traceback.print_exc()
        SC = {"scans": [], "profiles": {}, "bars": {"d": [], "s": {}}, "index": []}
    try:
        GH = FL.group_highs(c, h, l, syms, {"industry": AP.get("group_of", {}), "theme": AP.get("themes_of", {}),
                                            "sector": {s: M.at[s, "sector"] for s in syms if s in M.index}})
    except Exception as e:
        print("[group highs] skipped:", type(e).__name__, e, flush=True)
        GH = None
    AP.pop("group_of", None)
    AP.pop("themes_of", None)

    try:                                            # company size for the Screener page (NSE index lists)
        bk, _ = FL.buckets(syms, size_map or {}, turn20.reindex(syms))
        for s_, p_ in (SC.get("profiles") or {}).items():
            p_["size"] = bk.get(s_, "Micro")
        for lst in (LONG.get("positional") or [], LONG.get("invest") or []):   # weekly / monthly lists: size sub-sections
            for d_ in lst:
                d_["size"] = bk.get(d_.get("sym"), "Micro")
    except Exception as e:
        print("[size] skipped:", type(e).__name__, e, flush=True)
    try:
        flows = FL.money_by_size(c, val, syms, size_map or {}, turn20.reindex(syms))
    except Exception as e:
        print("[flows] skipped:", type(e).__name__, e, flush=True)
        flows = None
    try:
        sess = FL.sessions(c, h, l, dates, p50, n1)
    except Exception as e:
        print("[sessions] skipped:", type(e).__name__, e, flush=True)
        sess = None

    VERD = {"strength": "full", "healthy": "full", "mixed": "half", "soft": "cash", "weak": "cash"}
    verdict = {"now": VERD.get(read, "half"), "last": [VERD.get(x) if x else None for x in reads[-10:]]}

    # ---------- price bands (circuit limits): show the band, flag tight ones, drop locked stocks from buy lists
    bands = bands or {}
    try:
        locked = {k: v_ for k, v_ in circuit_locks(bhav, bands, fno or set()).items() if k in set(syms)}
    except Exception as e:
        print("[bands] lock check skipped:", type(e).__name__, e, flush=True)
        locked = {}
    bmap = {}
    for s_ in syms:
        bi = bands.get(s_)
        if bi and ((bi["band"] is not None and bi["band"] < 20) or bi["rem"]):
            bmap[s_] = [bi["band"], bi["rem"]]
    for s_, p_ in (SC.get("profiles") or {}).items():
        bi = bands.get(s_)
        p_["band"] = None if (fno and s_ in fno) else (bi or {}).get("band")
        p_["brem"] = (bi or {}).get("rem", "")
        if s_ in locked:
            p_["locked"] = locked[s_]

    return {
        "bands": bmap, "circuit": [{"sym": k, **v_} for k, v_ in sorted(locked.items(), key=lambda kv: -abs(kv[1]["chg"]))],
        "bands_ok": bool(bands),
        "ap": AP, "sc": SC, "flows": flows, "sessions": sess, "ghl": GH, "verdict": verdict, "ipos": ipos, "positional": LONG["positional"], "invest": LONG["invest"], "charts_w": LONG["charts_w"],
        "charts_m": LONG["charts_m"], "weeks": LONG["weeks"], "months": LONG["months"], "top10": top10, "top10_pool": len(cands), "patterns": pats,
        "asof": last.strftime("%Y-%m-%d"), "asof_txt": last.strftime("%d %b %Y"), "n": len(syms), "adv": adv, "dec": dec,
        "read": read, "reads": READS, "lede": lede, "today": today, "yday": yday, "strip": strip, "halted": sorted(halted)[:80],
        "hist": {"dates": [d.strftime("%d/%m/%y") for d in dates], "read": reads, "p50": [r1(x, 1) for x in p50], "n1": [r1(x, 0) for x in n1],
                 "n6": [r1(x, 0) for x in (h6 - l6)], "n52": [r1(x, 0) for x in (h52 - l52)]},
        "lead": lead_secs, "sectors": sec_rows, "indices": idx_rows, "top_secs": top_secs,
        "swing": out_sw, "swing_counts": cnt, "cooking": cook, "stage2": stage2_rows, "charts": charts,
        "chart_dates": [d.strftime("%d %b") for d in dates[-S.CHART_BARS:]],
        "counts": {"stage2": int(M["stage2"].sum()), "leaders": int(len(lead))},
    }


def row_out(r, names):
    return {
        "sym": r.sym, "name": names.get(r.sym, ""), "sector": r.sector, "top": bool(r.top_sector), "close": r1(r.close, 2), "chg": r1(r.chg),
        "r5": r1(r.r5), "r21": r1(r.r21), "r63": r1(r.r63), "rs": int(r.rs) if pd.notna(r.rs) else None, "stage": r.stage, "stage2": bool(r.stage2),
        "from_high": r1(r.from_high), "pivot": r1(r.pivot, 2), "below": r1(r.below), "rng10": r1(r.rng10), "vdry": r1(r.vdry, 2), "vtoday": r1(r.vtoday, 1),
        "r2": r1(r.r2, 2), "stack": int(r.stack), "turn": r1(r.turn, 0), "score": int(r.score), "ppv15": int(r.ppv15), "contract": bool(r.contract),
        "deliv": r1(r.deliv, 0), "deliv_avg": r1(r.deliv_avg, 0), "above": [n for n, e in (("10", r.e10), ("21", r.e21), ("50", r.e50), ("200", r.e200)) if pd.notna(e) and r.close > e],
    }
