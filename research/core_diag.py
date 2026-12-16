"""Core engine diagnosis on the development window only (2019–2023).

The 2024–2026 rows are cut off before anything is computed, so nothing here can see them.
One pure signal: a liquid stock, RS 80+, Stage 2, closing above its 20-day high (up on the day). None of the 11 rules.
Three levers are varied: stop width, exit style, entry style. Fills, gap guard, costs and slippage as research/harness.py.

Run:  python -m research.core_diag  (needs the panels saved by research/harness.load at /home/claude/rt/P_full.pkl, or --hist)
"""
import os, sys, json, argparse, itertools
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research import harness as H

LOCK = pd.Timestamp("2023-12-31")      # last day this script may see
START = pd.Timestamp("2019-01-01")     # first signal day (2018 is warm-up for 200-day and 52-week numbers)
CAP = 1_000_000
RISK = 0.01                            # 1% of equity at risk per trade, the same for every combination
MAXPOS = 0.20                          # no position above 20% of equity

STOPS = ["5-day low", "1.5x ATR", "2x ATR", "6% fixed", "8% fixed"]
EXITS = ["1/3 at 2R + 21 EMA", "Full, 20 EMA close", "Full, 50 DMA close"]
ENTRIES = ["Buy-stop", "Next open"]


def lock_panels(P):
    """Keep rows up to LOCK only, then undo any split/bonus that happens after LOCK, so prices are as traders saw them."""
    Q = {}
    for k, v in P.items():
        Q[k] = v.loc[v.index <= LOCK] if isinstance(v, (pd.DataFrame, pd.Series)) else v
    last = Q["close"].index.max()
    assert last <= LOCK, "data beyond the lock date"
    ratio = (Q["close"] / Q["_raw_close"]).ffill().iloc[-1].fillna(1.0)   # adjustment caused by actions after LOCK
    for k in ("open", "high", "low", "close"):
        Q[k] = Q[k] / ratio
    Q["vol"] = Q["vol"] * ratio
    return Q


def prepare(P, grp):
    X = H.build(P, grp)
    c, h, l = X["c"], X["h"], X["l"]
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()]).groupby(level=0).max().reindex(c.index)
    X["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    X["e20"] = H.ema(c, 20)
    X["low5"] = l.rolling(5).min() * 0.995
    sig = (c > X["pivot"]) & (X["chg"] > 0) & X["liq"] & (X["rs"] >= 80) & X["stage2"]
    sig &= pd.Series(c.index >= START, index=c.index).values[:, None]
    base = (c - X["low5"]) / c
    X["sig_all"] = sig
    # clean base: the close is 1.5%–10% above its 5-day low (the old engine's "stop fits"), the same signals for every stop
    X["sig"] = sig & (base >= 0.015) & (base <= 0.10)
    return X


class Arr:
    def __init__(self, X):
        g = lambda k: X[k].to_numpy(float)
        self.c, self.o, self.h, self.l = g("c"), g("o"), g("h"), g("l")
        self.atr, self.low5 = g("atr"), g("low5")
        self.trail = {"1/3 at 2R + 21 EMA": g("e21"), "Full, 20 EMA close": g("e20"), "Full, 50 DMA close": g("s50")}
        self.n = self.c.shape[0]


def plan_fill(A, t, j, d, stop_kind, entry_kind):
    """Evening t list, bought on day d=t+1. Returns (fill price incl. slippage, raw fill, stop) or None."""
    o, h = A.o[d, j], A.h[d, j]
    if np.isnan(o) or np.isnan(h):
        return None
    atr = A.atr[t, j]
    if entry_kind == "Buy-stop":
        ref = A.h[t, j] * 1.002
    else:
        ref = A.c[t, j]
    # the stop the trader would write down in the evening (for the gap guard and for structural stops)
    def stop_from(base):
        if stop_kind == "5-day low":
            return A.low5[t, j]
        if stop_kind == "1.5x ATR":
            return base - 1.5 * atr
        if stop_kind == "2x ATR":
            return base - 2.0 * atr
        if stop_kind == "6% fixed":
            return base * 0.94
        return base * 0.92
    s_plan = stop_from(ref)
    if not (ref > s_plan > 0) or np.isnan(s_plan):
        return None
    if o > ref + 0.5 * (ref - s_plan):
        return None                                    # gap guard: opened above "don't buy above"
    if entry_kind == "Buy-stop":
        if o >= ref:
            raw = o
        elif h >= ref:
            raw = ref
        else:
            return None                                # never triggered
    else:
        raw = o
    st = A.low5[t, j] if stop_kind == "5-day low" else stop_from(raw)   # ATR / % stops are set from the real fill
    px = raw * (1 + H.SLIP)
    if not (px > st > 0):
        return None
    sp = (px - st) / px
    if not (0.005 <= sp <= 0.30):
        return None
    return px, raw, st


def run_trade(A, j, d, px, raw, st, exit_kind, qty, last):
    """Walk one position forward. Returns (exit day, pnl after all costs, pnl before costs, reason)."""
    trail = A.trail[exit_kind]
    partial = exit_kind.startswith("1/3")
    R = px - st
    pnl, gross, left, done_part, sell_next = 0.0, 0.0, qty, False, False
    stop = st

    def sell(q, p_raw):
        nonlocal pnl, gross, left
        p = p_raw * (1 - H.SLIP)
        v = q * p
        pnl += v * (1 - H.SELL_COST) - H.DP * (q == left) - q * px * (1 + H.BUY_COST)
        gross += q * (p_raw - raw)
        left -= q

    c, o, h, l = A.c, A.o, A.h, A.l
    # day of entry: worst case, the stop is hit after the fill
    if l[d, j] <= stop:
        sell(left, stop)
        return d, pnl, gross, "same-day stop"
    if c[d, j] < trail[d, j]:
        sell_next = True
    k = d
    while left > 0:
        k += 1
        if k > last:
            sell(left, c[last, j] if not np.isnan(c[last, j]) else raw)
            return last, pnl, gross, "open at end"
        if np.isnan(o[k, j]):
            continue                                  # not traded that day
        if sell_next:
            sell(left, o[k, j])
            return k, pnl, gross, "trail"
        if o[k, j] <= stop:
            sell(left, o[k, j])
            return k, pnl, gross, "gap stop" if not done_part else "breakeven"
        if l[k, j] <= stop:
            sell(left, stop)
            return k, pnl, gross, "stop" if not done_part else "breakeven"
        if partial and not done_part and h[k, j] >= px + 2 * R:
            q = qty // 3
            if q > 0:
                sell(q, max(px + 2 * R, o[k, j]))
            done_part = True
            stop = max(stop, px)
        if c[k, j] < trail[k, j]:
            sell_next = True
    return k, pnl, gross, "trail"


def signals(X, key="sig"):
    S = X[key].to_numpy(bool)
    rs = X["rs"].to_numpy(float)
    out = {}
    for t, j in zip(*np.where(S)):
        out.setdefault(t, []).append((float(rs[t, j]), j))
    for t in out:
        out[t].sort(reverse=True)
    return out


def all_signals(A, sigs, stop_kind, entry_kind, exit_kind):
    """Every signal traded on its own, with a fixed ₹10,000 risk (1% of ₹10 lakh) — the engine's raw edge."""
    last = A.n - 1
    rows = []
    for t, lst in sigs.items():
        d = t + 1
        if d > last:
            continue
        for _, j in lst:
            f = plan_fill(A, t, j, d, stop_kind, entry_kind)
            if f is None:
                continue
            px, raw, st = f
            qty = int(min(CAP * RISK / (px - st), CAP * MAXPOS / px))
            if qty <= 0:
                continue
            xd, pnl, gross, why = run_trade(A, j, d, px, raw, st, exit_kind, qty, last)
            risk = qty * (px - st)
            rows.append((t, d, xd, j, pnl / risk, gross / (qty * (raw - st)), why, (px - st) / px * 100))
    return pd.DataFrame(rows, columns=["t", "d", "xd", "j", "R", "Rgross", "why", "stop_pct"])


def portfolio(A, sigs, stop_kind, entry_kind, exit_kind, dates, gate=None, sell_all=False, risk=RISK, maxpos=MAXPOS, scrap="pct5"):
    """One account of ₹10 lakh: 1% risk, max 20% per stock, buys the highest-RS signals the cash allows.
    gate: optional bool array by day; False on evening t = market switch OFF = no new buys on day t+1
    (and with sell_all, every open position is sold at the next open)."""
    last = A.n - 1
    t0 = int(np.searchsorted(dates, START))
    cash, pos, trades = float(CAP), [], []
    eq = np.full(A.n, np.nan)
    c, o, h, l = A.c, A.o, A.h, A.l

    def mark(d):
        return cash + sum(p["left"] * (c[d, p["j"]] if not np.isnan(c[d, p["j"]]) else p["raw"]) for p in pos)

    def sell(p, q, p_raw):
        nonlocal cash
        pr = p_raw * (1 - H.SLIP)
        v = q * pr
        cost = v * H.SELL_COST + (H.DP if q == p["left"] else 0)
        cash += v - cost
        p["pnl"] += v - cost - q * p["px"] * (1 + H.BUY_COST)
        p["left"] -= q

    def close(p, d, why):
        trades.append({"d": p["d"], "xd": d, "j": p["j"], "R": p["pnl"] / p["risk"], "pnl": p["pnl"], "why": why})

    for d in range(t0 + 1, A.n):
        keep = []
        off = gate is not None and not gate[d - 1]
        for p in pos:
            j = p["j"]
            if np.isnan(o[d, j]):
                keep.append(p); continue
            if off and sell_all:
                sell(p, p["left"], o[d, j]); close(p, d, "market off"); continue
            if p["next"]:
                sell(p, p["left"], o[d, j]); close(p, d, "trail"); continue
            if o[d, j] <= p["stop"]:
                sell(p, p["left"], o[d, j]); close(p, d, "gap stop"); continue
            if l[d, j] <= p["stop"]:
                sell(p, p["left"], p["stop"]); close(p, d, "stop"); continue
            if p["partial"] and not p["done"] and h[d, j] >= p["px"] + 2 * p["R"]:
                q = p["qty"] // 3
                if q > 0:
                    sell(p, q, max(p["px"] + 2 * p["R"], o[d, j]))
                p["done"] = True
                p["stop"] = max(p["stop"], p["px"])
            if c[d, j] < A.trail[exit_kind][d, j]:
                p["next"] = True
            keep.append(p)
        pos = keep
        # entries from last evening's list
        e_now = eq[d - 1] if not np.isnan(eq[d - 1]) else float(CAP)      # yesterday's account value
        held = {p["j"] for p in pos}
        for _, j in ([] if off else sigs.get(d - 1, [])):
            if j in held:
                continue
            f = plan_fill(A, d - 1, j, d, stop_kind, entry_kind)
            if f is None:
                continue
            px, raw, st = f
            R = px - st
            want = int(min(e_now * risk / R, e_now * maxpos / px))
            qty = min(want, int(cash / (px * (1 + H.BUY_COST))))
            if qty <= 0:
                continue
            if scrap == "pct5" and qty * px < 0.05 * e_now:
                continue                               # no scraps: a position must be at least 5% of the account
            if scrap == "half" and qty < 0.5 * want:
                continue                               # no scraps: cash must cover at least half the planned position
            cash -= qty * px * (1 + H.BUY_COST)
            p = {"j": j, "d": d, "px": px, "raw": raw, "stop": st, "R": R, "qty": qty, "left": qty, "risk": qty * R, "pnl": 0.0,
                 "partial": exit_kind.startswith("1/3"), "done": False, "next": False}
            held.add(j)
            if l[d, j] <= st:
                sell(p, qty, st); close(p, d, "same-day stop"); continue
            if c[d, j] < A.trail[exit_kind][d, j]:
                p["next"] = True
            pos.append(p)
        eq[d] = mark(d)
    for p in pos:                                      # still open on the lock date: valued at the last close, costs paid
        sell(p, p["left"], c[last, p["j"]] if not np.isnan(c[last, p["j"]]) else p["raw"]); close(p, last, "open at end")
    eq[last] = cash
    return pd.DataFrame(trades), pd.Series(eq, index=dates).iloc[t0 + 1:]


def summary(T, eq):
    eqf = eq.ffill()
    w, lo = T[T.pnl > 0], T[T.pnl <= 0]
    pf = w.pnl.sum() / -lo.pnl.sum() if len(lo) else np.inf
    return {"trades": len(T), "win": round(len(w) / len(T) * 100, 1), "avgR": round(T.R.mean(), 3), "se": round(T.R.std() / np.sqrt(len(T)), 3),
            "pf": round(pf, 2), "ret": round((eqf.iloc[-1] / CAP - 1) * 100, 1), "mdd": round((1 - eqf / eqf.cummax()).max() * 100, 1)}


def yearly(T, eq, ew, dates):
    eqf = eq.ffill()
    out = {}
    for y in range(2019, 2024):
        e_ = eqf[eqf.index.year == y]
        prev = eqf[eqf.index.year < y]
        base = prev.iloc[-1] if len(prev) else CAP
        tt = T[[dates[i].year == y for i in T.xd]]
        mk, mp = ew[ew.index.year == y], ew[ew.index.year < y]
        run = pd.concat([pd.Series([base]), e_]).cummax().iloc[1:].values
        out[y] = {"trades": len(tt), "win": round((tt.pnl > 0).mean() * 100, 1) if len(tt) else None,
                  "avgR": round(tt.R.mean(), 2) if len(tt) else None, "ret": round((e_.iloc[-1] / base - 1) * 100, 1),
                  "mdd": round((1 - e_ / run).max() * 100, 1), "market": round((mk.iloc[-1] / mp.iloc[-1] - 1) * 100, 1)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panels", default="/home/claude/rt/P_full.pkl")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results", "core_diag.json"))
    ap.add_argument("--signals", default="sig", help="sig = clean-base breakouts, sig_all = every breakout")
    a = ap.parse_args()
    P, grp = pd.read_pickle(a.panels)
    P = lock_panels(P)
    X = prepare(P, grp)
    dates = X["c"].index
    assert dates.max() <= LOCK
    A = Arr(X)
    sigs = signals(X, a.signals)
    print("data", dates.min().date(), "to", dates.max().date(), "| signal days", len(sigs), "| signals", sum(len(v) for v in sigs.values()))
    res = {"lock": str(LOCK.date()), "universe": a.signals, "signals": int(sum(len(v) for v in sigs.values())), "combos": []}
    for st, ex, en in itertools.product(STOPS, EXITS, ENTRIES):
        S = all_signals(A, sigs, st, en, ex)
        T, eq = portfolio(A, sigs, st, en, ex, dates)
        sm = summary(T, eq)
        half1 = S[[dates[i].year <= 2021 for i in S.t]].R.mean()
        half2 = S[[dates[i].year >= 2022 for i in S.t]].R.mean()
        row = {"stop": st, "exit": ex, "entry": en, **sm,
               "sig_n": len(S), "sig_win": round((S.R > 0).mean() * 100, 1), "sig_R": round(S.R.mean(), 3), "sig_se": round(S.R.std() / np.sqrt(len(S)), 3),
               "sig_Rgross": round(S.Rgross.mean(), 3), "sig_cost": round(S.Rgross.mean() - S.R.mean(), 3),
               "sig_R_1921": round(half1, 3), "sig_R_2223": round(half2, 3), "stop_pct": round(S.stop_pct.median(), 1),
               "hold": round(float(np.median([(x - d) for d, x in zip(S.d, S.xd)])), 0),
               "avgW": round(S[S.R > 0].R.mean(), 2), "avgL": round(S[S.R <= 0].R.mean(), 2),
               "big": round((S.R >= 5).mean() * 100, 1),
               "years": yearly(T, eq, X["ew"], dates)}
        res["combos"].append(row)
        print(f"{st:10} | {ex:20} | {en:9} | sig n {row['sig_n']:5} win {row['sig_win']:5} R {row['sig_R']:+.3f} (gross {row['sig_Rgross']:+.3f}, 19-21 {half1:+.3f}, 22-23 {half2:+.3f})"
              f" || port n {sm['trades']:4} win {sm['win']:5} R {sm['avgR']:+.3f} PF {sm['pf']:4} ret {sm['ret']:+7.1f}% dd {sm['mdd']:5.1f}%", flush=True)
    json.dump(res, open(a.out, "w"), indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))


if __name__ == "__main__":
    main()
