"""Market switch test on the development window only (2019–2023), on the chosen core engine:
buy-stop entry, 2x ATR stop, full position trailed on a close below the 50 DMA.

Six textbook on/off switches, no tuning. Each is read at the close and decides whether new buys are allowed
the next day. Positions already held keep their own stop and trail (check: a 'sell everything' version).
"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research import core_diag as D

ENGINE = ("2x ATR", "Full, 50 DMA close", "Buy-stop")


def switches(X):
    c, h, l, liq = X["c"], X["h"], X["l"], X["liq"]
    ew = X["ew"]
    nl = liq.sum(axis=1).replace(0, np.nan)
    p50 = ((c > X["s50"]) & liq).sum(axis=1) / nl * 100
    hh20 = ((h > h.shift(1).rolling(20, min_periods=20).max()) & liq).sum(axis=1)
    ll20 = ((l < l.shift(1).rolling(20, min_periods=20).min()) & liq).sum(axis=1)
    hh52 = ((h > h.shift(1).rolling(250, min_periods=200).max()) & liq).sum(axis=1)
    ll52 = ((l < l.shift(1).rolling(250, min_periods=200).min()) & liq).sum(axis=1)
    return {
        "No switch": pd.Series(True, index=c.index),
        "Index > 50 DMA": ew > ew.rolling(50).mean(),
        "Index > 200 DMA": ew > ew.rolling(200).mean(),
        "Breadth > 50%": p50 > 50,
        "Breadth > 40%": p50 > 40,
        "20-day net highs > 0": (hh20 - ll20) > 0,
        "52-week net highs > 0": (hh52 - ll52) > 0,
    }


def main():
    P, grp = pd.read_pickle("/home/claude/rt/P_full.pkl")
    P = D.lock_panels(P)
    X = D.prepare(P, grp)
    dates = X["c"].index
    assert dates.max() <= D.LOCK
    A = D.Arr(X)
    sigs = D.signals(X)
    st, ex, en = ENGINE
    S = D.all_signals(A, sigs, st, en, ex)
    win = (dates >= D.START)
    out = []
    for name, g in switches(X).items():
        g = g.fillna(False).to_numpy(bool)
        for sell_all in ((False, True) if name != "No switch" else (False,)):
            T, eq = D.portfolio(A, sigs, st, en, ex, dates, gate=g, sell_all=sell_all)
            sm = D.summary(T, eq)
            on_sig = S[[g[t] for t in S.t]]
            # % of days the switch said "no new buys", and the share of the account actually in stocks
            off = (~g[win]).mean() * 100
            flips = int((np.diff(g[win].astype(int)) != 0).sum())
            yrs = D.yearly(T, eq, X["ew"], dates)
            off_y = {y: round((~g[(dates.year == y)]).mean() * 100) for y in range(2019, 2024)}
            row = {"switch": name, "sell_all": sell_all, **sm, "off_pct": round(off, 1), "flips": flips,
                   "sig_n": len(on_sig), "sig_R": round(on_sig.R.mean(), 3),
                   "sig_R_off": round(S[[not g[t] for t in S.t]].R.mean(), 3) if name != "No switch" else None,
                   "years": yrs, "off_years": off_y}
            out.append(row)
            print(f"{name:22} {'sell-all' if sell_all else 'no-new-buys':11} | n {sm['trades']:4} win {sm['win']:5} R {sm['avgR']:+.3f} PF {sm['pf']:4} ret {sm['ret']:+7.1f}% dd {sm['mdd']:5.1f}% "
                  f"| off {off:4.1f}% flips {flips:3} | sig ON R {row['sig_R']:+.3f} OFF R {row['sig_R_off']} | "
                  + " ".join(f"{y}:{v['ret']:+.0f}%" for y, v in yrs.items()), flush=True)
    json.dump({"engine": ENGINE, "rows": out}, open(os.path.join(os.path.dirname(__file__), "results", "market_switch.json"), "w"),
              indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))


if __name__ == "__main__":
    main()
