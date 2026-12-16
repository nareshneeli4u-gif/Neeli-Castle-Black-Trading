"""Frozen System — forward test (paper trading). Rules signed off by Naresh on 16 Dec 2026, developed on 2019–2023,
tested once out-of-sample on 2024–2026 (+24.5%, PF 1.34, max DD 25.7%). DO NOT CHANGE THESE RULES: this file is a
frozen copy of research/core_diag.py + research/sizing_test.py with exactly those settings.

  universe   liquid that day: 20-day avg turnover ≥ ₹5 cr, real trades on each of the last 3 sessions,
             at most 1 missing day in 10, price ≥ ₹20, not an ETF
  signal     RS ≥ 80 (IBD weighting, ranked among that day's liquid stocks), Stage 2,
             close above the prior 20-day high on an up day, clean base: close 1.5%–10% above the 5-day low × 0.995
  switch     no new buys when the equal-weight liquid index closes below its 50-day average
  entry      next-day buy-stop at signal high × 1.002; skip if the open is above entry + half the planned risk
  stop       fill − 2 × ATR(14) of the signal day; hit intraday (at the open if it gaps through);
             on the buy day the stop is assumed hit after the fill
  exit       the full position is sold at the next open after a close below the 50-day average
  sizing     0.5% of the account at risk, max 12.5% per stock, skip if cash covers less than half the planned position;
             when signals exceed cash, the tightest base goes first
  costs      STT, exchange, stamp, GST, DP ₹15.93 per sell, 0.15% slippage each side

The paper account is replayed from FORWARD_START every evening from the price files, so it needs no saved state
and cannot drift. Price-band warnings are shown for information only: the rules themselves do not use them.
"""
import json
import os

import numpy as np
import pandas as pd

FORWARD_START = "2026-12-16"          # first evening whose signals the paper account may buy (next day)
CAP = 1_000_000
RISK, MAXPOS = 0.005, 0.125
BUY_COST = 0.001 + 0.00015 + 0.0000297 * 1.18 + 0.000001 * 1.18
SELL_COST = 0.001 + 0.0000297 * 1.18 + 0.000001 * 1.18
DP = 15.93
SLIP = 0.0015


def ema(x, n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def indicators(P):
    """P: panels from analyze.build_panels (ETFs already removed). Same formulas as research/harness.build."""
    c, o, h, l, v, val, tr = (P[k] for k in ("close", "open", "high", "low", "vol", "val_cr", "traded"))
    X = {"c": c, "o": o, "h": h, "l": l}
    turn = val.where(tr).rolling(20, min_periods=10).mean()
    listed = tr.cumsum() > 0
    gaps10 = (listed & ~tr).astype(int).rolling(10, min_periods=1).sum()
    liq = (turn >= 5) & tr & tr.shift(1, fill_value=False) & tr.shift(2, fill_value=False) & (gaps10 <= 1) & (c >= 20)
    X["liq"], X["turn"] = liq, turn
    X["s50"] = c.rolling(50, min_periods=50).mean()
    s150 = c.rolling(150, min_periods=120).mean()
    s200 = c.rolling(200, min_periods=150).mean()
    hi52 = h.rolling(250, min_periods=120).max()
    lo52 = l.rolling(250, min_periods=120).min()
    chg = (c / c.shift(1) - 1) * 100
    X["chg"] = chg
    X["pivot"] = h.shift(1).rolling(20, min_periods=15).max()
    r = lambda n: c / c.shift(n) - 1
    w = (0.4 * r(63)).fillna(0) + (0.2 * r(126)).fillna(0) + (0.2 * r(189)).fillna(0) + (0.2 * r(252)).fillna(0)
    X["rs"] = w.where(c.shift(63).notna() & liq).rank(axis=1, pct=True) * 99
    X["stage2"] = (c > s150) & (c > s200) & (X["s50"] > s150) & (s150 > s200) & (s200 > s200.shift(20)) \
        & (c >= lo52 * 1.25) & (c >= hi52 * 0.75)
    lr = np.log(c / c.shift(1)).clip(-0.2, 0.2).where(liq)
    X["ew"] = np.exp(lr.mean(axis=1).fillna(0).cumsum())
    X["ew50"] = X["ew"].rolling(50).mean()
    X["gate"] = (X["ew"] > X["ew50"]).fillna(False)
    trng = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()]).groupby(level=0).max().reindex(c.index)
    X["atr"] = trng.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    X["low5"] = l.rolling(5).min() * 0.995
    X["base"] = (c - X["low5"]) / c
    sig = (c > X["pivot"]) & (chg > 0) & liq & (X["rs"] >= 80) & X["stage2"] & (X["base"] >= 0.015) & (X["base"] <= 0.10)
    X["sig"] = sig
    return X


def signal_lists(X, start):
    """{day index: [(rs, column)...]} for signal days from `start`, highest RS first, then re-ordered tightest base first."""
    S = X["sig"].to_numpy(bool)
    rs = X["rs"].to_numpy(float)
    base = X["base"].to_numpy(float)
    t0 = int(np.searchsorted(X["c"].index, pd.Timestamp(start)))
    out = {}
    for t, j in zip(*np.where(S)):
        if t >= t0:
            out.setdefault(t, []).append((float(rs[t, j]), j))
    for t in out:
        out[t] = sorted(sorted(out[t], reverse=True), key=lambda z: base[t, z[1]])
    return out


def plan(X, A, t, j):
    """The evening plan for a signal: buy-stop, planned stop, "don't buy above"."""
    ref = A["h"][t, j] * 1.002
    s_plan = ref - 2.0 * A["atr"][t, j]
    return ref, s_plan, ref + 0.5 * (ref - s_plan)


def simulate(X, start, cap=CAP):
    """The paper account: buys from the evening of `start` onward. Returns trades, open positions and the equity curve."""
    dates = X["c"].index
    A = {k: X[k].to_numpy(float) for k in ("c", "o", "h", "l", "atr", "s50")}
    gate = X["gate"].to_numpy(bool)
    c, o, h, l, trail = A["c"], A["o"], A["h"], A["l"], A["s50"]
    n = len(dates)
    sigs = signal_lists(X, start)
    t0 = int(np.searchsorted(dates, pd.Timestamp(start)))
    cash, pos, trades = float(cap), [], []
    eq = np.full(n, np.nan)

    def mark(d):
        return cash + sum(p["left"] * (c[d, p["j"]] if not np.isnan(c[d, p["j"]]) else p["raw"]) for p in pos)

    def sell(p, q, p_raw):
        nonlocal cash
        pr = p_raw * (1 - SLIP)
        v = q * pr
        cost = v * SELL_COST + (DP if q == p["left"] else 0)
        cash += v - cost
        p["pnl"] += v - cost - q * p["px"] * (1 + BUY_COST)
        p["left"] -= q

    def close(p, d, why, p_raw):
        trades.append({"j": p["j"], "d": p["d"], "xd": d, "fill": p["raw"], "exit": p_raw, "qty": p["qty"], "stop": p["stop"],
                       "R": p["pnl"] / p["risk"], "pnl": p["pnl"], "why": why})

    for d in range(t0 + 1, n):
        keep = []
        for p in pos:
            j = p["j"]
            if np.isnan(o[d, j]):
                keep.append(p); continue
            if p["next"]:
                sell(p, p["left"], o[d, j]); close(p, d, "closed below 50 DMA", o[d, j]); continue
            if o[d, j] <= p["stop"]:
                sell(p, p["left"], o[d, j]); close(p, d, "gapped through stop", o[d, j]); continue
            if l[d, j] <= p["stop"]:
                sell(p, p["left"], p["stop"]); close(p, d, "stop", p["stop"]); continue
            if c[d, j] < trail[d, j]:
                p["next"] = True
            keep.append(p)
        pos = keep
        e_now = eq[d - 1] if not np.isnan(eq[d - 1]) else float(cap)
        held = {p["j"] for p in pos}
        for _, j in ([] if not gate[d - 1] else sigs.get(d - 1, [])):
            if j in held:
                continue
            t = d - 1
            if np.isnan(o[d, j]) or np.isnan(h[d, j]):
                continue
            ref, s_plan, mb = plan(X, A, t, j)
            if not (ref > s_plan > 0) or o[d, j] > mb:
                continue
            if o[d, j] >= ref:
                raw = o[d, j]
            elif h[d, j] >= ref:
                raw = ref
            else:
                continue
            st = raw - 2.0 * A["atr"][t, j]
            px = raw * (1 + SLIP)
            if not (px > st > 0) or not (0.005 <= (px - st) / px <= 0.30):
                continue
            R = px - st
            want = int(min(e_now * RISK / R, e_now * MAXPOS / px))
            qty = min(want, int(cash / (px * (1 + BUY_COST))))
            if qty <= 0 or qty < 0.5 * want:
                continue
            cash -= qty * px * (1 + BUY_COST)
            p = {"j": j, "d": d, "px": px, "raw": raw, "stop": st, "R": R, "qty": qty, "left": qty, "risk": qty * R, "pnl": 0.0, "next": False}
            held.add(j)
            if l[d, j] <= st:
                sell(p, qty, st); close(p, d, "stop (same day)", st); continue
            if c[d, j] < trail[d, j]:
                p["next"] = True
            pos.append(p)
        eq[d] = mark(d)
    return trades, pos, pd.Series(eq, index=dates).iloc[t0 + 1:], cash


def _stats(T, eqs, cap):
    out = {"trades": len(T)}
    if len(eqs):
        e = eqs.ffill()
        out.update({"ret": round((e.iloc[-1] / cap - 1) * 100, 2), "mdd": round(float((1 - e / e.cummax()).max()) * 100, 2)})
    if T:
        R = np.array([t["R"] for t in T]); pnl = np.array([t["pnl"] for t in T])
        out.update({"win": round(float((pnl > 0).mean()) * 100, 1), "avgR": round(float(R.mean()), 2),
                    "pf": round(float(pnl[pnl > 0].sum() / -pnl[pnl <= 0].sum()), 2) if (pnl <= 0).any() else None})
    return out


def build(bhav, D, out_dir, bands=None, fno=None, is_etf=None, build_panels=None):
    """Tonight's signals + the paper account since FORWARD_START, written to docs/data/frozen.json."""
    syms = [s for s in bhav["symbol"].unique() if not is_etf(s)]
    P = build_panels(bhav[bhav["symbol"].isin(syms)])
    X = indicators(P)
    dates = X["c"].index
    cols = X["c"].columns
    last = len(dates) - 1
    A = {k: X[k].to_numpy(float) for k in ("c", "o", "h", "l", "atr", "s50")}
    names = {}
    prof = ((D.get("sc") or {}).get("profiles")) or {}
    for s_, p_ in prof.items():
        names[s_] = p_.get("name", "")
    bands, fno = bands or {}, fno or set()
    locks = {x["sym"]: x for x in (D.get("circuit") or [])}
    rsA, baseA = X["rs"].to_numpy(float), X["base"].to_numpy(float)

    def band_note(s):
        if s in locks:
            x = locks[s]
            return f"Locked at {x['band']:g}% {'upper' if x['side'] == 'up' else 'lower'} circuit today: the buy-stop may not fill"
        b = (bands.get(s) or {})
        if b.get("band") is not None and b["band"] <= 5:
            return f"Only a {b['band']:g}% price band: the stop may not fill on a bad day"
        if b.get("rem"):
            return f"NSE surveillance: {b['rem']}"
        return ""

    # the paper account, replayed from the start date
    started = pd.Timestamp(FORWARD_START) <= dates[-1]
    T, pos, eqs, cash = simulate(X, FORWARD_START) if started else ([], [], pd.Series(dtype=float), float(CAP))
    equity = float(eqs.iloc[-1]) if len(eqs) else float(CAP)
    tonight = []
    gate_on = bool(X["gate"].iloc[-1])
    held = {p["j"] for p in pos}
    lst = signal_lists(X, dates[-1]).get(last, [])
    for _, j in lst:
        s = cols[j]
        ref, s_plan, mb = plan(X, A, last, j)
        risk_ps = ref * (1 + SLIP) - s_plan
        want = int(min(equity * RISK / risk_ps, equity * MAXPOS / ref)) if risk_ps > 0 else 0
        tonight.append({"sym": s, "name": names.get(s, ""), "close": round(A["c"][last, j], 2), "high": round(A["h"][last, j], 2),
                        "entry": round(ref, 2), "stop": round(s_plan, 2), "max_buy": round(mb, 2), "risk_pct": round((ref - s_plan) / ref * 100, 1), "atr2": round(2 * A["atr"][last, j], 2),
                        "base_pct": round(baseA[last, j] * 100, 1), "rs": int(rsA[last, j]), "qty": want, "value": round(want * ref),
                        "held": j in held, "band": band_note(s)})
    open_rows = []
    for p in pos:
        j = p["j"]; s = cols[j]
        cl = A["c"][last, j]
        val = p["left"] * cl
        unreal = val * (1 - SELL_COST) - p["left"] * p["px"] * (1 + BUY_COST)
        open_rows.append({"sym": s, "name": names.get(s, ""), "bought": dates[p["d"]].strftime("%Y-%m-%d"), "fill": round(p["raw"], 2),
                          "stop": round(p["stop"], 2), "qty": p["left"], "close": round(cl, 2), "dma50": round(A["s50"][last, j], 2),
                          "pnl": round(unreal), "R": round(unreal / p["risk"], 2), "sell_tomorrow": bool(p["next"]),
                          "days": int(last - p["d"]), "band": band_note(s)})
    closed = [{"sym": cols[t["j"]], "bought": dates[t["d"]].strftime("%Y-%m-%d"), "sold": dates[t["xd"]].strftime("%Y-%m-%d"),
               "fill": round(t["fill"], 2), "exit": round(t["exit"], 2), "qty": t["qty"], "pnl": round(t["pnl"]), "R": round(t["R"], 2), "why": t["why"]}
              for t in T][::-1]
    ew = X["ew"]
    mk = None
    if started and len(eqs):
        b0 = ew[dates <= pd.Timestamp(FORWARD_START)]
        mk = round((ew.iloc[-1] / b0.iloc[-1] - 1) * 100, 2) if len(b0) else None
    st = _stats(T, eqs, CAP)
    out = {
        "asof": dates[-1].strftime("%Y-%m-%d"), "start": FORWARD_START, "started": bool(started),
        "switch": {"on": gate_on, "ew": round(float(X["ew"].iloc[-1]), 4), "ew50": round(float(X["ew50"].iloc[-1]), 4),
                   "gap_pct": round((float(X["ew"].iloc[-1]) / float(X["ew50"].iloc[-1]) - 1) * 100, 2),
                   "last10": [bool(x) for x in X["gate"].iloc[-10:]]},
        "tonight": tonight, "open": open_rows, "closed": closed,
        "account": {"start": CAP, "equity": round(equity), "cash": round(cash), "invested": round(equity - cash),
                    "open_risk": round(sum(max(0.0, (p["px"] - p["stop"]) * p["left"]) for p in pos)), **st, "market": mk},
        "curve": [[d.strftime("%Y-%m-%d"), round(float(v))] for d, v in eqs.items()] if len(eqs) else [],
        "rules": {"risk": RISK, "maxpos": MAXPOS, "cap": CAP},
        "oos": {"window": "2024-01-01 to 2026-12-16", "trades": 248, "win": 30.2, "avgR": 0.25, "pf": 1.34, "ret": 24.5, "mdd": 25.7,
                "random_pf": 1.19, "random_ret": 14.1},
    }
    os.makedirs(os.path.join(out_dir, "data"), exist_ok=True)
    with open(os.path.join(out_dir, "data", "frozen.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return out
