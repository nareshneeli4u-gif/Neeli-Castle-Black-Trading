"""
Backtest of the Top 10 breakout list, 2019 to today, with money rotated through 10 slots.

    python -m scanner.backtest                    download what is missing, run, write docs/backtest.html
    python -m scanner.backtest --offline          use only data already held
    python -m scanner.backtest --sample           run on the fake sample data (for testing)

Rules (the "main" strategy):
  * Every evening the Top 10 is picked exactly as on the dashboard: Stage 2, RS 70+, at or near the pivot,
    ranked by the six checks, at most 2 per sector.
  * Capital is split into 10 slots. Each morning every empty slot buys the best-ranked stock from the previous
    evening's Top 10 that is not already held. Slot size = 1/10 of the total account value, so profits roll on.
  * Buy price = today's open + 0.7% (a safe stand-in for the highest price between 9:15 and 9:16).
  * Stop loss = the setup's stop. If a day's low touches it, the stock is sold at the stop (or at the open if it
    opened below), minus 0.5% slippage.
  * Momentum exit: from the second day on, if the stock closes below its 21-day EMA it is sold at the close
    minus 0.5% (a stand-in for the lowest price between 3:15 and 3:16).
  * All charges of a delivery trade: STT 0.1% each side, stamp duty 0.015% on buys, exchange and SEBI fees with GST,
    and Rs 15.93 DP charge per sale. Zero brokerage (as at most discount brokers for delivery).
Two variants are run beside it: a faster exit (close below the 10-day EMA), and the main rules with no new buys
on days when fewer than 40% of stocks are above their 50-day average (a weak market).
"""
import argparse
import datetime as dt
import gzip
import io
import json
import math
import os
import time
import zipfile

import numpy as np
import pandas as pd

from . import fetch, render, settings as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

ENTRY_SLIP, EXIT_SLIP, STOP_SLIP = 0.007, 0.005, 0.005
BUY_COST = 0.001 + 0.00015 + 0.0000297 * 1.18 + 0.000001 * 1.18
SELL_COST = 0.001 + 0.0000297 * 1.18 + 0.000001 * 1.18
DP_CHARGE = 15.93
SLOTS = 10


def log(*a):
    print("[backtest]", *a, flush=True)


# ------------------------------------------------------------------ data

def _py(x):
    """numpy numbers -> plain Python numbers, for writing JSON."""
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, np.ndarray):
        return x.tolist()
    return str(x)


def parse_old_cm(raw):
    """cmDDMONYYYYbhav.csv.zip (the format NSE used until July 2024)."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    df = fetch._clean_cols(pd.read_csv(z.open(z.namelist()[0])))
    df = df[df["SERIES"].isin(S.SERIES)]
    return pd.DataFrame({"symbol": df["SYMBOL"], "series": df["SERIES"], "open": df["OPEN"], "high": df["HIGH"], "low": df["LOW"],
                         "close": df["CLOSE"], "prev": df["PREVCLOSE"], "vol": df["TOTTRDQTY"], "val_cr": df["TOTTRDVAL"] / 1e7})


def download_history(bt_dir, start, end):
    """Fetch every trading day from start to end that is not already held in data/bhav or data_bt/bhav."""
    net = fetch.Net()
    have = set()
    for d_ in (os.path.join(ROOT, "data", "bhav"), os.path.join(bt_dir, "bhav")):
        if os.path.isdir(d_):
            have |= {f[:8] for f in os.listdir(d_) if f.endswith(".csv.gz")}
    os.makedirs(os.path.join(bt_dir, "bhav"), exist_ok=True)
    miss_path = os.path.join(bt_dir, "missing.txt")
    missing = set(open(miss_path).read().split()) if os.path.exists(miss_path) else set()
    d, got, blocked = start, 0, 0
    while d <= end:
        key = d.strftime("%Y%m%d")
        if d.weekday() < 5 and key not in have and key not in missing:
            ddmmyyyy = d.strftime("%d%m%Y")
            urls = []
            if d < dt.date(2024, 7, 8):
                path = f"/content/historical/EQUITIES/{d.year}/{MON[d.month - 1]}/cm{d.strftime('%d')}{MON[d.month - 1]}{d.year}bhav.csv.zip"
                urls.append(("old", fetch.BASE + path))
                urls.append(("old", "https://archives.nseindia.com" + path))   # NSE's second server
            else:
                urls.append(("udiff", f"{fetch.BASE}/content/cm/BhavCopy_NSE_CM_0_0_0_{key}_F_0000.csv.zip"))
            urls.append(("full", f"{fetch.BASE}/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"))
            df, statuses = None, []
            for kind, u in urls:
                raw = net.get(u, tries=2)
                statuses.append(net.status)
                if raw:
                    try:
                        df = {"old": parse_old_cm, "udiff": fetch.parse_udiff, "full": fetch.parse_full_bhav}[kind](raw)
                    except Exception as e:
                        log("could not read", u, type(e).__name__)
                        df = None
                    if df is not None and not df.empty:
                        break
            if df is not None and not df.empty:
                df = df[["symbol", "series", "open", "high", "low", "close", "prev", "vol", "val_cr"]]
                with gzip.open(os.path.join(bt_dir, "bhav", key + ".csv.gz"), "wt") as f:
                    df.to_csv(f, index=False)
                got += 1
                blocked = 0
                if got % 100 == 0:
                    log("downloaded", got, "days, now at", key)
            elif d.year >= 2017 and len(missing) % 100 == 99:
                log("no file for", key, "statuses", statuses)
            elif all(s == 404 for s in statuses):
                missing.add(key)
            else:
                blocked += 1
                if blocked >= 8:
                    log("NSE is refusing downloads right now; continuing with what is held")
                    break
            time.sleep(0.3)
        d += dt.timedelta(days=1)
    with open(miss_path, "w") as f:
        f.write("\n".join(sorted(missing)))
    return got


def load_all(dirs, start):
    parts = []
    seen = set()
    for d_ in dirs:
        if not os.path.isdir(d_):
            continue
        for f in sorted(os.listdir(d_)):
            if not f.endswith(".csv.gz") or f[:8] in seen or f[:8] < start.strftime("%Y%m%d"):
                continue
            seen.add(f[:8])
            df = pd.read_csv(os.path.join(d_, f), usecols=lambda c: c in {"symbol", "series", "open", "high", "low", "close", "prev", "vol", "val_cr"})
            df["date"] = pd.Timestamp(f[:8])
            parts.append(df)
    b = pd.concat(parts, ignore_index=True)
    # drop "stale" days: a file that repeats the previous day's prices (NSE sometimes serves one on holidays)
    cp = b[b["series"] == "EQ"].pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index()
    same = (cp == cp.shift(1)).sum(axis=1) / cp.notna().sum(axis=1).clip(lower=1)
    stale = list(same[same > 0.9].index)
    if stale:
        log(f"dropping {len(stale)} days that repeat the previous day's prices, e.g. {[d.strftime('%Y-%m-%d') for d in stale[:5]]}")
        b = b[~b["date"].isin(stale)]
    yc = b.drop_duplicates("date")["date"].dt.year.value_counts().sort_index()
    log("trading days per year:", ", ".join(f"{y}: {n}" for y, n in yc.items()))
    est = b["vol"] * b["close"] / 1e7          # older slim files have no traded value: estimate it
    b["val_cr"] = b["val_cr"].fillna(est) if "val_cr" in b else est
    return b


# ------------------------------------------------------------------ signals

def build(bhav, uni):
    from .analyze import build_panels, is_etf
    P = build_panels(bhav)
    c, h, l, o, v, val = (P[k].astype("float32") for k in ("close", "high", "low", "open", "vol", "val_cr"))
    sec = dict(zip(uni["symbol"], uni["industry"])) if len(uni) else {}
    liq_any = (val.rolling(20, min_periods=10).mean() >= S.MIN_TURNOVER_CR).sum() >= 20
    bench = "NIFTYBEES" if "NIFTYBEES" in c.columns else None
    keep = [s for s in c.columns if liq_any.get(s, False) and (s in sec or not is_etf(s))]
    bench_c = c[bench].copy() if bench else None
    bench_o = o[bench].copy() if bench else None
    c, h, l, o, v, val = c[keep], h[keep], l[keep], o[keep], v[keep], val[keep]
    log(f"{len(c)} days, {len(keep)} stocks that were tradable at some point")

    liquid = (val.rolling(20, min_periods=10).mean() >= S.MIN_TURNOVER_CR) & (c >= S.MIN_PRICE)
    ema = lambda n: c.ewm(span=n, adjust=False, min_periods=n).mean()
    e10, e21, e50, e200 = ema(10), ema(21), ema(50), ema(200)
    s50 = c.rolling(50, min_periods=50).mean()
    s150 = c.rolling(150, min_periods=120).mean()
    s200 = c.rolling(200, min_periods=150).mean()
    hi52, lo52 = h.rolling(250, min_periods=60).max(), l.rolling(250, min_periods=60).min()
    s200f = s200.fillna(s150)
    stage2 = ((c > s150) & (c > s200f) & (s50 > s150) & (s150 > s200.fillna(s150 * 0.99)) & ((s200 > s200.shift(21)) | s200.isna())
              & (c > s50) & (c >= lo52 * 1.25) & (c >= hi52 * 0.75))

    def ret(n):
        return c / c.shift(n) - 1
    r63, r126 = ret(63), ret(126)
    raw = 0.4 * r63 + 0.2 * r126 + 0.2 * ret(189).fillna(r126) + 0.2 * ret(250).fillna(r126)
    rs = (raw.where(liquid).rank(axis=1, pct=True) * 98 + 1)

    pivot = h.shift(1).rolling(40, min_periods=30).max()
    below = (1 - c / pivot) * 100
    rng10 = (h.rolling(10).max() - l.rolling(10).min()) / c * 100
    r20 = (h.rolling(20).max() - l.rolling(20).min()) / h.rolling(20).max()
    contract = (r20.shift(40) > r20.shift(20) * 1.15) & (r20.shift(20) > r20 * 1.15)
    v50 = v.shift(1).rolling(50, min_periods=20).mean()
    vdry = v.rolling(10).mean() / v50
    vt = v / v50
    up = c > c.shift(1)
    maxdown = v.where(~up).shift(1).rolling(10, min_periods=5).max()
    ppv15 = (up & (v > maxdown)).astype("float32").rolling(15).sum()
    t = pd.Series(np.arange(len(c), dtype="float64"), index=c.index)
    corr = np.log(c.astype("float64")).rolling(63, min_periods=50).corr(t)
    r2 = (corr ** 2).where(corr > 0, 0)
    stack = ((c > e10).astype(int) + (e10 > e21).astype(int) + (e21 > e50).astype(int) + (e50 > e200).astype(int) + (c > e200).astype(int))
    from_high = (c / hi52 - 1) * 100
    broke = (c > pivot) & (c.shift(1) <= pivot * 1.005) & (vt >= S.BREAKOUT_VOL_X)
    near = (below >= 0) & (below <= 6)
    cand = liquid & stage2 & (rs >= S.MIN_RS) & (broke | near)

    # sector ranks per day (industry groups of the current Nifty lists; others are not ranked)
    secs = pd.Series({s: sec.get(s, "Other") for s in keep})
    ranked = secs[secs != "Other"]
    grp = lambda df: df[ranked.index].where(liquid[ranked.index]).T.groupby(ranked).agg("median").T
    st2s = ((c > s50) & (s50 > s150) & (c > s150))
    nh = c >= hi52 * 0.9
    n_in = liquid[ranked.index].T.groupby(ranked).sum().T
    m21, m63 = grp(ret(21)), grp(r63)
    p_st2 = st2s[ranked.index].where(liquid[ranked.index]).astype(float).T.groupby(ranked).mean().T
    p_nh = nh[ranked.index].where(liquid[ranked.index]).astype(float).T.groupby(ranked).mean().T
    m_rs = rs[ranked.index].T.groupby(ranked).mean().T
    ok = n_in >= 4
    comp = (m21.where(ok).rank(axis=1, pct=True) * .25 + m63.where(ok).rank(axis=1, pct=True) * .25 + p_st2.where(ok).rank(axis=1, pct=True) * .2
            + p_nh.where(ok).rank(axis=1, pct=True) * .15 + m_rs.where(ok).rank(axis=1, pct=True) * .15)
    srank_sec = comp.rank(axis=1, ascending=False, method="first")
    srank = pd.DataFrame({s: (srank_sec[secs[s]] if secs[s] in srank_sec.columns else np.nan) for s in keep}, index=c.index)

    broke_entry, broke_stop = h * 1.002, l * 0.995
    near_entry, near_stop = pivot * 1.002, l.rolling(5).min() * 0.995
    entry = broke_entry.where(broke, near_entry)
    stop = broke_stop.where(broke, near_stop)
    risk = (entry - stop) / entry * 100
    wide = risk > S.MAX_RISK_PCT
    above3 = (c > e10) & (c > e21) & (c > e50)
    sr = srank.fillna(99)
    beauty = (rs.fillna(0) / 99 * 20 + np.where(sr <= S.TOP_SECTORS, 12, np.where(sr <= 12, 6, 0))
              + ((12 - rng10) / 8 * 15).clip(0, 15) + contract * 5 + np.where(broke | (below <= 3), 15, 8)
              + np.where(vdry <= 0.8, 6, np.where(vdry <= 1, 3, 0)) + (2 * ppv15).clip(upper=4) + r2.fillna(0) * 12 + stack * 1.2
              + np.where(from_high >= -5, 5, np.where(from_high >= -15, 3, 0)) - wide * 10)
    met = ((sr <= S.TOP_SECTORS).astype(int) + 1 + (r2 >= 0.75).astype(int) + ((rng10 <= S.TIGHT_RANGE_PCT) & (broke | near)).astype(int)
           + (broke | (vdry <= 0.9) | (ppv15 >= 1)).astype(int) + above3.astype(int))

    # pick the Top 10 each day
    top = {}
    C = cand.values
    B, Mt, St = beauty.values, met.values, stop.values
    cols = np.array(keep)
    secv = secs.values
    for i in range(len(c)):
        idx = np.where(C[i])[0]
        if len(idx) == 0:
            continue
        order = idx[np.lexsort((-B[i, idx], -Mt[i, idx]))]
        picks, per = [], {}
        for j in order:
            sname = secv[j]
            if per.get(sname, 0) >= 2:
                continue
            per[sname] = per.get(sname, 0) + 1
            picks.append((cols[j], float(St[i, j])))
            if len(picks) == 10:
                break
        top[i] = picks
    p50 = (c > s50).where(liquid).sum(axis=1) / (s50.notna() & liquid).sum(axis=1).replace(0, np.nan) * 100
    return {"c": c, "h": h, "l": l, "o": o, "e10": e10, "e21": e21, "top": top, "p50": p50, "bench_c": bench_c, "bench_o": bench_o}


# ------------------------------------------------------------------ portfolio

def simulate(X, start_i, capital, exit_ema="e21", market_filter=False):
    c, h, l, o = X["c"].values, X["h"].values, X["l"].values, X["o"].values
    ex = X[exit_ema].values
    cols = list(X["c"].columns)
    ci = {s: j for j, s in enumerate(cols)}
    dates = X["c"].index
    p50 = X["p50"].values
    cash, pos, trades, curve = float(capital), {}, [], []
    last_px = {}
    for i in range(start_i, len(dates)):
        # equity at yesterday's close sets the slot size
        eq_prev = cash + sum(p["sh"] * last_px.get(s, p["px"]) for s, p in pos.items())
        # 1) morning buys from yesterday evening's Top 10
        free = SLOTS - len(pos)
        weak = market_filter and (p50[i - 1] == p50[i - 1]) and p50[i - 1] < 40
        if free > 0 and not weak:
            for s, stp in X["top"].get(i - 1, []):
                if free <= 0:
                    break
                if s in pos:
                    continue
                j = ci[s]
                op = o[i, j]
                if not (op == op and op > 0) or not (stp == stp) or op <= stp:
                    continue
                px = op * (1 + ENTRY_SLIP)
                budget = min(eq_prev / SLOTS, cash)
                sh = int(budget // (px * (1 + BUY_COST)))
                if sh < 1:
                    continue
                cost = sh * px * (1 + BUY_COST)
                cash -= cost
                pos[s] = {"sh": sh, "px": px, "cost": cost, "stop": stp, "i": i, "miss": 0}
                free -= 1
        # 2) during the day: stops; 3) at 3:15: momentum exit
        for s in list(pos):
            p, j = pos[s], ci[s]
            op, hi, lo, cl = o[i, j], h[i, j], l[i, j], c[i, j]
            reason, px = None, None
            if not (cl == cl):
                p["miss"] += 1
                if p["miss"] >= 5:
                    reason, px = "no trading for 5 days", last_px.get(s, p["px"]) * 0.9
            else:
                p["miss"] = 0
                last_px[s] = cl
                if lo <= p["stop"]:
                    reason, px = "stop loss", min(op if op == op else p["stop"], p["stop"]) * (1 - STOP_SLIP)
                elif i > p["i"] and ex[i, j] == ex[i, j] and cl < ex[i, j]:
                    reason, px = "momentum lost", cl * (1 - EXIT_SLIP)
            if reason:
                gross = p["sh"] * px
                net = gross * (1 - SELL_COST) - DP_CHARGE
                cash += net
                pnl = net - p["cost"]
                trades.append({"sym": str(s), "buy_date": dates[p["i"]].strftime("%Y-%m-%d"), "buy": round(float(p["px"]), 2), "sell_date": dates[i].strftime("%Y-%m-%d"),
                               "sell": round(float(px), 2), "shares": int(p["sh"]), "pnl": round(float(pnl)), "ret": round(float(pnl / p["cost"] * 100), 2),
                               "days": int(i - p["i"]), "why": reason,
                               "r": round(float((px - p["px"]) / (p["px"] - p["stop"])), 2) if p["px"] > p["stop"] else None})
                del pos[s]
        eq = cash + sum(p["sh"] * last_px.get(s, p["px"]) for s, p in pos.items())
        curve.append((dates[i], float(eq), len(pos)))
    open_pos = [{"sym": str(s), "buy_date": dates[p["i"]].strftime("%Y-%m-%d"), "buy": round(float(p["px"]), 2), "now": round(float(last_px.get(s, p["px"])), 2),
                 "shares": int(p["sh"]), "cost": round(float(p["cost"]), 2),
                 "ret": round(float((last_px.get(s, p["px"]) / p["px"] - 1) * 100), 1)} for s, p in pos.items()]
    return pd.DataFrame(curve, columns=["date", "equity", "n"]).set_index("date"), trades, open_pos


def stats(curve, trades, capital):
    eq = curve["equity"]
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    final = float(eq.iloc[-1])
    cagr = (final / capital) ** (1 / years) - 1 if years > 0 and final > 0 else None
    peak = eq.cummax()
    dd = eq / peak - 1
    under, longest, cur = (dd < -1e-9), 0, 0
    for u in under:
        cur = cur + 1 if u else 0
        longest = max(longest, cur)
    t = pd.DataFrame(trades) if trades else pd.DataFrame(columns=["pnl", "ret", "days", "why"])
    wins, losses = t[t["pnl"] > 0], t[t["pnl"] <= 0]
    streak, mx = 0, 0
    for x in t["pnl"]:
        streak = streak + 1 if x <= 0 else 0
        mx = max(mx, streak)
    yearly = {}
    for y, g in eq.groupby(eq.index.year):
        start_val = eq[eq.index < g.index[0]].iloc[-1] if (eq.index < g.index[0]).any() else capital
        yearly[int(y)] = round((g.iloc[-1] / start_val - 1) * 100, 1)
    return {
        "final": round(final), "cagr": round(cagr * 100, 1) if cagr is not None else None, "total": round((final / capital - 1) * 100, 1),
        "maxdd": round(float(dd.min()) * 100, 1), "dd_days": int(longest), "years": round(years, 1),
        "trades": int(len(t)), "win": round(len(wins) / len(t) * 100, 1) if len(t) else None,
        "avg_win": round(float(wins["ret"].mean()), 1) if len(wins) else None, "avg_loss": round(float(losses["ret"].mean()), 1) if len(losses) else None,
        "pf": round(float(wins["pnl"].sum() / -losses["pnl"].sum()), 2) if len(losses) and losses["pnl"].sum() < 0 else None,
        "exp": round(float(t["ret"].mean()), 2) if len(t) else None, "hold": round(float(t["days"].mean()), 1) if len(t) else None,
        "streak": int(mx), "best": max(yearly.values()) if yearly else None, "worst": min(yearly.values()) if yearly else None,
        "exposure": round(float(curve["n"].mean()) / SLOTS * 100, 0), "yearly": yearly,
        "stops": int((t["why"] == "stop loss").sum()) if len(t) else 0,
        "charges_note": "after all charges and slippage, before income tax",
    }


def monte_carlo(trades, years, n=5000, seed=11):
    """Reshuffle the real trades many times. Each trade moves the account by its return x 1/10 (one slot)."""
    r = np.array([t["ret"] for t in trades], float) / 100
    if len(r) < 20:
        return None
    rng = np.random.default_rng(seed)
    k = len(r)
    sims = rng.choice(r, size=(n, k), replace=True)
    paths = np.cumprod(1 + sims / SLOTS, axis=1)
    final = paths[:, -1]
    peak = np.maximum.accumulate(paths, axis=1)
    mdd = (paths / peak - 1).min(axis=1)
    cagr = final ** (1 / max(years, 0.5)) - 1
    one_year = max(1, int(k / max(years, 0.5)))
    return {"p_profit": round(float((final > 1).mean()) * 100, 1),
            "p_profit_1y": round(float((paths[:, one_year - 1] > 1).mean()) * 100, 1),
            "median_cagr": round(float(np.median(cagr)) * 100, 1), "bad_cagr": round(float(np.percentile(cagr, 5)) * 100, 1),
            "good_cagr": round(float(np.percentile(cagr, 95)) * 100, 1),
            "p_dd30": round(float((mdd < -0.30).mean()) * 100, 1), "p_dd50": round(float((mdd < -0.50).mean()) * 100, 1),
            "p_half": round(float((paths.min(axis=1) < 0.5).mean()) * 100, 1), "sims": n, "trades": k}


# ------------------------------------------------------------------ main

def run(data_dirs, uni, start, capital, out, note=""):
    t0 = time.time()
    warm = start - dt.timedelta(days=420)
    log("step 2 of 4: reading the price files")
    bhav = load_all(data_dirs, warm)
    days = sorted(bhav["date"].unique())
    log(f"loaded {len(days)} trading days ({pd.Timestamp(days[0]).date()} to {pd.Timestamp(days[-1]).date()}), {len(bhav):,} rows, in {time.time() - t0:.0f}s")
    if pd.Timestamp(days[0]) > pd.Timestamp(start):
        log(f"NOTE: data starts later than {start}; the backtest will start from the first date with enough history")
    log("step 3 of 4: working out the Top 10 for every day")
    X = build(bhav, uni)
    dates = X["c"].index
    start_i = int(np.searchsorted(dates, pd.Timestamp(start)))
    start_i = max(start_i, min(260, len(dates) - 2), 1)   # needs about a year of history before the first trade
    log(f"step 4 of 4: trading from {dates[start_i].date()} ({len(X['top'])} days had a Top 10)")
    res = {}
    for key, kw, label in (("main", {}, "Your rules: exit on a close below the 21-day EMA"),
                           ("fast", {"exit_ema": "e10"}, "Faster exit: close below the 10-day EMA"),
                           ("filter", {"market_filter": True}, "Your rules + no new buys in a weak market")):
        curve, trades, open_pos = simulate(X, start_i, capital, **kw)
        st = stats(curve, trades, capital)
        res[key] = {"label": label, "stats": st, "curve": curve, "trades": trades, "open": open_pos}
        log(f"{key}: final {st['final']:,} CAGR {st['cagr']}% maxDD {st['maxdd']}% trades {st['trades']} win {st['win']}%")
    # benchmark: NIFTYBEES (Nifty 50 ETF) bought with the same money on the first day
    bench = None
    if X["bench_c"] is not None:
        bc = X["bench_c"].iloc[start_i:].ffill()
        bo = X["bench_o"].iloc[start_i]
        if bc.notna().any() and bo == bo:
            units = capital / (bo * (1 + BUY_COST))
            bcurve = bc * units
            years = (bcurve.index[-1] - bcurve.index[0]).days / 365.25
            bench = {"final": round(float(bcurve.iloc[-1])), "cagr": round(((float(bcurve.iloc[-1]) / capital) ** (1 / years) - 1) * 100, 1),
                     "maxdd": round(float((bcurve / bcurve.cummax() - 1).min()) * 100, 1), "curve": bcurve}
    mc = monte_carlo(res["main"]["trades"], res["main"]["stats"]["years"])

    # thin the curves to one point a week for the page
    def thin(s):
        w = s.resample("W-FRI").last().dropna()
        return [[d.strftime("%Y-%m-%d"), round(float(x))] for d, x in w.items()]
    D = {
        "asof": dates[-1].strftime("%Y-%m-%d"), "asof_txt": dates[-1].strftime("%d %b %Y"), "start_txt": dates[start_i].strftime("%d %b %Y"),
        "capital": capital, "n": int(X["c"].shape[1]), "note": note, "counts": None, "mc": mc,
        "variants": {k: {"label": r["label"], "stats": r["stats"], "curve": thin(r["curve"]["equity"])} for k, r in res.items()},
        "bench": ({k: v for k, v in bench.items() if k != "curve"} | {"curve": thin(bench["curve"])}) if bench else None,
        "trades": res["main"]["trades"][-300:], "open": res["main"]["open"], "ntrades": len(res["main"]["trades"]),
        "assume": {"entry_slip": ENTRY_SLIP * 100, "exit_slip": EXIT_SLIP * 100, "stop_slip": STOP_SLIP * 100,
                   "buy_cost": round(BUY_COST * 100, 3), "sell_cost": round(SELL_COST * 100, 3), "dp": DP_CHARGE, "slots": SLOTS},
        "built": dt.datetime.now(fetch.IST).strftime("%Y-%m-%dT%H:%M"), "built_txt": dt.datetime.now(fetch.IST).strftime("%d %b %Y, %I:%M %p"),
        "seconds": round(time.time() - t0),
    }
    os.makedirs(out, exist_ok=True)
    render.write_page("backtest.html", "backtest", D, out)
    pd.DataFrame(res["main"]["trades"]).to_csv(os.path.join(out, "backtest_trades.csv"), index=False)
    with open(os.path.join(out, "backtest.json"), "w") as f:
        json.dump({"asof": D["asof"], "start": D["start_txt"], "capital": capital, "mc": mc, "bench": D["bench"] and {k: v for k, v in D["bench"].items() if k != "curve"},
                   "variants": {k: {"label": v["label"], "stats": v["stats"]} for k, v in D["variants"].items()}}, f, indent=1, default=_py)
    log(f"done in {time.time() - t0:.0f}s")
    return D


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--capital", default="225000")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs"))
    a = ap.parse_args()
    try:   # be forgiving with what is typed in the Run workflow boxes
        start = dt.date.fromisoformat((a.start or "").strip() or "2019-01-01")
    except ValueError:
        log(f"could not read the start date '{a.start}', using 2019-01-01")
        start = dt.date(2019, 1, 1)
    try:
        a.capital = float(str(a.capital).replace(",", "").replace("₹", "").strip() or 225000)
    except ValueError:
        log(f"could not read the capital '{a.capital}', using 225000")
        a.capital = 225000.0
    if a.sample:
        from . import sample_data
        sd = os.path.join(ROOT, "sample_bt")
        if not os.path.isdir(os.path.join(sd, "bhav")):
            sample_data.make(sd, n_days=2100, end=dt.date(2026, 12, 3))
        uni = pd.read_csv(os.path.join(sd, "universe.csv"))
        return run([os.path.join(sd, "bhav")], uni, start, a.capital, a.out, note="SAMPLE DATA: made-up prices, only to test the backtest. Not real results.")
    bt_dir = os.path.join(ROOT, "data_bt")
    if not a.offline:
        today = dt.datetime.now(fetch.IST).date()
        log("step 1 of 4: downloading NSE daily files that are not held yet")
        n = download_history(bt_dir, start - dt.timedelta(days=420), today)
        log("downloaded", n, "new days")
    upath = os.path.join(ROOT, "data", "universe.csv")
    uni = pd.read_csv(upath) if os.path.exists(upath) else pd.DataFrame(columns=["symbol", "company", "industry"])
    run([os.path.join(ROOT, "data", "bhav"), os.path.join(bt_dir, "bhav")], uni, start, a.capital, a.out)


if __name__ == "__main__":
    import traceback
    try:
        main()
    except Exception:
        log("FAILED. Details for Claude:")
        traceback.print_exc()
        raise SystemExit(1)
