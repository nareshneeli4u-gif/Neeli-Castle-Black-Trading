"""Sizing / slot test on the development window only (2019–2023), on the locked system:
buy-stop entry, 2x ATR stop, full position trailed on a close below the 50 DMA, no new buys when the
equal-weight liquid index closes below its 50 DMA.

A few retail-practical structures, no search. "Crowded" = a day with 6+ clean-base breakout signals.
"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research import core_diag as D, market_switch as M

ENGINE = M.ENGINE
STRUCTS = [   # name, risk, max position
    ("1% risk, 25% max (baseline)", 0.01, 0.25),
    ("0.5% risk, 12.5% max", 0.005, 0.125),
    ("1% risk, 10% max", 0.01, 0.10),
]


def ranked(X, sigs, how, seed=0):
    base = ((X["c"] - X["low5"]) / X["c"]).to_numpy(float)
    rng = np.random.default_rng(seed)
    out = {}
    for t, lst in sigs.items():
        if how == "rs":
            out[t] = sorted(lst, reverse=True)
        elif how == "tight":
            out[t] = sorted(lst, key=lambda z: base[t, z[1]])
        else:
            out[t] = [lst[i] for i in rng.permutation(len(lst))]
    return out


def main():
    P, grp = pd.read_pickle("/home/claude/rt/P_full.pkl")
    P = D.lock_panels(P)
    X = D.prepare(P, grp)
    dates = X["c"].index
    assert dates.max() <= D.LOCK
    A = D.Arr(X)
    sigs = D.signals(X)
    gate = M.switches(X)["Index > 50 DMA"].fillna(False).to_numpy(bool)
    st, ex, en = ENGINE
    S = D.all_signals(A, sigs, st, en, ex)
    ndays = {t: len(v) for t, v in sigs.items()}
    # crowded signals that the market switch allowed and that actually triggered (could have been bought)
    crowd = S[[ndays[t] >= 6 and gate[t] for t in S.t]]
    crowd_keys = set(zip(crowd.d, crowd.j))
    print("crowded, allowed and triggered signals:", len(crowd), "on", crowd.t.nunique(), "days; their R", round(crowd.R.mean(), 3))
    rows = []

    def run(name, risk, mp, how, seed=0, scrap="half"):
        T, eq = D.portfolio(A, ranked(X, sigs, how, seed), st, en, ex, dates, gate=gate, risk=risk, maxpos=mp, scrap=scrap)
        sm = D.summary(T, eq)
        cap = len(crowd_keys & set(zip(T.d, T.j))) / max(1, len(crowd_keys)) * 100
        yrs = D.yearly(T, eq, X["ew"], dates)
        e = eq.ffill()
        inv = None
        return {"structure": name, "rank": how, "seed": seed, "scrap": scrap, **sm, "crowd_pct": round(cap, 1), "years": yrs}

    for name, risk, mp in STRUCTS:
        for how in ("rs", "tight"):
            r = run(name, risk, mp, how); rows.append(r)
            print(f"{name:28} rank {how:6} | n {r['trades']:4} win {r['win']:5} R {r['avgR']:+.3f} PF {r['pf']:4} ret {r['ret']:+7.1f}% dd {r['mdd']:5.1f}% crowd {r['crowd_pct']:4.1f}% | "
                  + " ".join(f"{y}:{v['ret']:+.0f}%" for y, v in r["years"].items()), flush=True)
        rr = [run(name, risk, mp, "random", seed=s) for s in range(20)]
        agg = {k: round(float(np.median([x[k] for x in rr])), 2) for k in ("trades", "win", "avgR", "pf", "ret", "mdd", "crowd_pct")}
        spread = (round(min(x["ret"] for x in rr), 1), round(max(x["ret"] for x in rr), 1))
        yrs = {y: round(float(np.median([x["years"][y]["ret"] for x in rr])), 1) for y in range(2019, 2024)}
        rows.append({"structure": name, "rank": "random (median of 20)", **agg, "ret_range": spread, "years_median": yrs})
        print(f"{name:28} rank random | median of 20: {agg} return range {spread} years {yrs}", flush=True)
    old = run("1% risk, 20% max, old 5% scrap rule (last test)", 0.01, 0.20, "rs", scrap="pct5")
    rows.append(old)
    print("check: last test's setup ->", {k: old[k] for k in ("trades", "ret", "mdd", "pf")})
    json.dump({"engine": ENGINE, "switch": "Index > 50 DMA, no new buys", "crowded_signals": len(crowd), "rows": rows},
              open(os.path.join(os.path.dirname(__file__), "results", "sizing_test.json"), "w"), indent=1,
              default=lambda x: x.item() if hasattr(x, "item") else str(x))


if __name__ == "__main__":
    main()
