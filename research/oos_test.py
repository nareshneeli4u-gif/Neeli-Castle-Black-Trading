"""The single out-of-sample test of the frozen system on 2024-01-01 → last available day (16 Dec 2026).

Frozen system (signed off by Naresh, 16 Dec 2026; developed on 2019–2023 only):
  signal       liquid, RS 80+, Stage 2, close above prior 20-day high on an up day, close 1.5–10% above 5-day low
  switch       no new buys when the equal-weight liquid index closes below its 50 DMA
  entry        next-day buy-stop at signal high x 1.002, gap guard (skip if open > entry + 0.5 x planned risk)
  stop         fill - 2 x ATR(14)
  exit         full position, sold at the next open after a close below the 50 DMA
  sizing       0.5% risk, 12.5% max per stock, skip if cash covers < half the planned position, tightest base first
  costs        as research/harness.py

Pass / fail (agreed before this run):
  1. edge per signal after costs > 0, with the day-clustered range (±2 SE) not entirely below 0
  2. account profit factor >= 1.2
  3. max drawdown <= 35%
  4. each year vs the equal-weight market; a losing year while the market is up is flagged
Nothing is changed after this run.
"""
import os, sys, json, subprocess
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research import core_diag as D, market_switch as M, sizing_test as Z

ENGINE = ("2x ATR", "Full, 50 DMA close", "Buy-stop")
RISK, MAXPOS, SCRAP, RANK = 0.005, 0.125, "half", "tight"
OOS_START = pd.Timestamp("2024-01-01")


def yearly(T, eq, ew, dates):
    eqf = eq.ffill()
    out = {}
    for y in sorted(set(eqf.index.year)):
        e_ = eqf[eqf.index.year == y]
        prev = eqf[eqf.index.year < y]
        base = prev.iloc[-1] if len(prev) else D.CAP
        tt = T[[dates[i].year == y for i in T.xd]]
        mk, mp = ew[ew.index.year == y], ew[ew.index.year < y]
        run = pd.concat([pd.Series([base]), e_]).cummax().iloc[1:].values
        out[int(y)] = {"trades": len(tt), "win": round((tt.pnl > 0).mean() * 100, 1) if len(tt) else None,
                       "avgR": round(tt.R.mean(), 2) if len(tt) else None, "ret": round((e_.iloc[-1] / base - 1) * 100, 1),
                       "mdd": round((1 - e_ / run).max() * 100, 1), "market": round((mk.iloc[-1] / mp.iloc[-1] - 1) * 100, 1)}
    return out


def main():
    # unlock: use every available day, signals and trading only from 2024-01-01 (earlier rows = indicator warm-up)
    D.START = OOS_START
    P, grp = pd.read_pickle("/home/claude/rt/P_full.pkl")
    D.LOCK = P["close"].index.max()
    P = D.lock_panels(P)
    X = D.prepare(P, grp)
    dates = X["c"].index
    A = D.Arr(X)
    sigs = D.signals(X)
    assert min(sigs) >= int(np.searchsorted(dates, OOS_START))
    gate = M.switches(X)["Index > 50 DMA"].fillna(False).to_numpy(bool)
    st, ex, en = ENGINE

    # 1. edge per signal: every signal traded on its own (₹10,000 risk), the market switch applied
    S = D.all_signals(A, sigs, st, en, ex)
    S = S[[gate[t] for t in S.t]]
    g = S.groupby("t").R.mean()
    edge, se = S.R.mean(), g.std() / np.sqrt(len(g))
    dmean = g.mean()

    # the account, tightest base first, and 20 random orders (same seeds as development)
    def acct(how, seed=0):
        return D.portfolio(A, Z.ranked(X, sigs, how, seed), st, en, ex, dates, gate=gate, risk=RISK, maxpos=MAXPOS, scrap=SCRAP)

    T, eq = acct(RANK)
    sm = D.summary(T, eq)
    yrs = yearly(T, eq, X["ew"], dates)
    oos = dates >= OOS_START
    off = (~gate[oos]).mean() * 100
    ndays = {t: len(v) for t, v in sigs.items()}
    crowd = S[[ndays[t] >= 6 for t in S.t]]
    ck = set(zip(crowd.d, crowd.j))
    cap = len(ck & set(zip(T.d, T.j))) / max(1, len(ck)) * 100
    R20 = []
    for s in range(20):
        t_, e_ = acct("random", s)
        R20.append({**D.summary(t_, e_), "years": yearly(t_, e_, X["ew"], dates)})
    med = {k: float(np.median([r[k] for r in R20])) for k in ("trades", "win", "avgR", "pf", "ret", "mdd")}
    rng = {k: (float(min(r[k] for r in R20)), float(max(r[k] for r in R20))) for k in ("ret", "pf", "mdd")}
    ymed = {y: float(np.median([r["years"][y]["ret"] for r in R20])) for y in yrs}
    mk_total = (X["ew"].iloc[-1] / X["ew"][dates < OOS_START].iloc[-1] - 1) * 100

    crit = {
        "1 edge per signal > 0, range not all below 0": bool(edge > 0 and dmean + 2 * se > 0),
        "2 profit factor >= 1.2": bool(sm["pf"] >= 1.2),
        "3 max drawdown <= 35%": bool(sm["mdd"] <= 35),
        "4 no losing year while market up": [y for y, v in yrs.items() if v["ret"] < 0 and v["market"] > 0],
    }
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).stdout.strip()
    res = {"code_commit": commit, "window": [str(OOS_START.date()), str(dates.max().date())],
           "signals_allowed": len(S), "edge_R": round(edge, 3), "edge_day_mean": round(dmean, 3), "edge_day_se": round(se, 3),
           "edge_win": round((S.R > 0).mean() * 100, 1), "edge_gross": round(S.Rgross.mean(), 3),
           "account_tight": sm, "years_tight": yrs, "cash_pct": round(off, 1), "crowd_captured": round(cap, 1), "crowd_signals": len(ck),
           "random_median": med, "random_range": rng, "random_years_median": ymed, "market_total": round(mk_total, 1),
           "exits": T.why.value_counts().to_dict(), "criteria": crit}
    json.dump(res, open(os.path.join(os.path.dirname(__file__), "results", "oos_test.json"), "w"), indent=1,
              default=lambda x: x.item() if hasattr(x, "item") else str(x))
    print(json.dumps(res, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


if __name__ == "__main__":
    main()
