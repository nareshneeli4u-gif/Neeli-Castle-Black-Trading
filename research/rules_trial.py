"""The 11 rules on trial: a portfolio simulation with each testable rule as a switch.

R1 risk by market mode   1% full, 0.5% half (and 0.5% on cash days if R4 is off). Off: 1% always.
R2 position 10-25%       stop must fit (<=10% at 1% risk, <=5% at 0.5%, >=1.5%), position 10-25% of equity. Off: no width limit, no min/max size.
R3 A+ only               all A+ checks (Stage 2, RS 80, not extended, overhead, strong breakout, tight, sellers, chase, liquid+smooth). Off: any setup.
R4 market first          no new trades on "cash" days; only focus industries. Off: trade every day, any industry.
R5 5% total open risk    Off: no cap (cash is the only limit).
R6 sell at the open if it gaps below the stop (intraday stop). Off: stop only checked at the close.
R7 +2R: sell a third, stop to cost, trail the rest on the 21 EMA. Off: no partial, no breakeven, no trail; exit at the stop or after 40 sessions.
R8 time stop             after 8 sessions with no +1R and close under +0.5R, exit. Off: none.
R9 never average down    the simulation never adds to positions (not testable either way).
R10 losing-streak brake  3 losses in a row or 8% drawdown -> 0.5% risk until 2 wins; 15% drawdown -> pause 20 sessions. Off: none.
R11 journal              not testable.
"""
import numpy as np
import pandas as pd

from harness import BUY_COST, SELL_COST, DP, SLIP

RULES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R10"]
APLUS = ["stage2", "rs80", "notext", "overhead", "strongbo", "tight", "sellers", "nochase", "liqsmooth"]   # R3's checks
KB = {"breakout": 10, "ready": 5, "pullback": 0}


def simulate(X, C, start, on=None, checks=None, gate=None, capital=1_000_000, focus=True, stopfit=True, flat_risk=None):
    on = set(RULES if on is None else on)
    checks = set(APLUS if checks is None else checks)
    c, o, h, l = (X[k].to_numpy(float) for k in ("c", "o", "h", "l"))
    e21 = X["e21"].to_numpy(float)
    dates = X["c"].index
    n = len(dates)
    mode = (gate if gate is not None else X["mode"]).to_numpy()
    byday = {}
    for cd in C:
        byday.setdefault(cd[0], []).append(cd)
    for t in byday:
        byday[t].sort(key=lambda z: -(z[7] + KB.get(z[2], 0)))
    cash, pos, trades = float(capital), [], []
    eq_curve = np.full(n, np.nan)
    peak = capital
    streak_l, brake, brake_wins, pause_until = 0, False, 0, -1

    def sell(p, qty, px, d, why):
        nonlocal cash
        val = qty * px
        cash += val * (1 - SELL_COST) - DP
        p["pnl"] += val * (1 - SELL_COST) - DP - qty * p["px"] * (1 + BUY_COST)
        p["qty"] -= qty
        if p["qty"] <= 0:
            p["exit"], p["why"], p["xd"] = px, why, d

    for d in range(start + 1, n):
        # ---------------- exits
        keep = []
        for p in pos:
            j = p["j"]
            if np.isnan(c[d, j]):
                keep.append(p)
                continue
            held = d - p["d"]
            st = p["stop"]
            done = False
            if "R6" in on:
                if o[d, j] <= st:
                    sell(p, p["qty"], o[d, j] * (1 - SLIP), d, "gap stop"); done = True
                elif l[d, j] <= st:
                    sell(p, p["qty"], st * (1 - SLIP), d, "stop"); done = True
            elif c[d, j] <= st:
                sell(p, p["qty"], c[d, j] * (1 - SLIP), d, "close stop"); done = True
            if not done and "R7" in on:
                tgt = p["px"] + 2 * p["R"]
                if not p["part"] and h[d, j] >= tgt:
                    q = p["qty"] // 3
                    if q > 0:
                        sell(p, q, max(tgt, o[d, j]) * (1 - SLIP), d, "2R part")
                    p["part"] = True
                    p["stop"] = max(p["stop"], p["px"])
                if p["qty"] > 0 and held >= 1 and c[d, j] < e21[d, j]:
                    sell(p, p["qty"], c[d, j] * (1 - SLIP), d, "21 EMA"); done = True
            p["mx"] = max(p["mx"], h[d, j])
            if not done and p["qty"] > 0 and "R8" in on and held >= 8 and p["mx"] < p["px"] + p["R"] and c[d, j] < p["px"] + 0.5 * p["R"]:
                sell(p, p["qty"], c[d, j] * (1 - SLIP), d, "time"); done = True
            if not done and p["qty"] > 0 and ("R7" not in on and held >= 40 or held >= 120):
                sell(p, p["qty"], c[d, j] * (1 - SLIP), d, "max hold"); done = True
            if p["qty"] > 0:
                keep.append(p)
            else:
                r = p["pnl"] / p["risk"]
                trades.append({"d": p["d"], "xd": d, "sym": p["j"], "R": r, "pnl": p["pnl"], "why": p["why"]})
                if "R10" in on:
                    if p["pnl"] > 0:
                        streak_l = 0
                        if brake:
                            brake_wins += 1
                            if brake_wins >= 2:
                                brake, brake_wins = False, 0
                    else:
                        streak_l += 1
                        if streak_l >= 3:
                            brake, brake_wins = True, 0
        pos = keep
        # ---------------- equity
        eq = cash + sum(p["qty"] * (c[d, p["j"]] if not np.isnan(c[d, p["j"]]) else p["px"]) for p in pos)
        peak = max(peak, eq)
        dd = 1 - eq / peak
        if "R10" in on:
            if dd >= 0.08 and not brake:
                brake, brake_wins = True, 0
            if dd >= 0.15 and pause_until < d:
                pause_until = d + 20                 # stop, review for ~a month, then restart small
                brake, brake_wins = True, 0
                peak = eq                            # the review resets the reference point
        # ---------------- entries from yesterday's evening list (bought today)
        t = d - 1
        md = mode[t]
        if not (("R4" in on and md == "cash") or ("R10" in on and d <= pause_until)):
            rk = 1.0 if "R1" not in on else (1.0 if md == "full" else 0.5)
            if flat_risk:
                rk = flat_risk
            if "R10" in on and brake:
                rk = min(rk, 0.5)
            held_syms = {p["j"] for p in pos}
            open_risk = sum(max(0.0, (p["px"] - p["stop"]) * p["qty"]) for p in pos)
            for (_, j, kd, e_, s_, sp, ck, rs_) in byday.get(t, []):
                if j in held_syms:
                    continue
                if "R3" in on and not all(ck[k] for k in checks):
                    continue
                if "R4" in on and focus and not ck["focus"]:
                    continue
                if "R2" in on and stopfit:
                    if not (ck["stopfit_full"] if rk >= 1.0 else ck["stopfit_half"]):
                        continue
                elif not (0.5 <= sp <= 30):
                    continue
                mb = e_ + 0.5 * (e_ - s_)
                if np.isnan(o[d, j]) or o[d, j] > mb:
                    continue                                   # gap guard: opened above "don't buy above"
                if o[d, j] >= e_:
                    px = o[d, j]
                elif h[d, j] >= e_:
                    px = e_
                else:
                    continue                                   # never triggered
                px *= 1 + SLIP
                R = px - s_
                if R <= 0:
                    continue
                qty = int(eq * rk / 100 / R)
                if "R2" in on:
                    qty = min(qty, int(eq * 0.25 / px))
                qty = min(qty, int(cash / (px * (1 + BUY_COST))))
                if qty <= 0:
                    continue
                if "R2" in on and qty * px < 0.10 * eq:
                    continue
                if "R5" in on and (open_risk + qty * R) > 0.05 * eq:
                    continue
                cash -= qty * px * (1 + BUY_COST)
                p = {"j": j, "d": d, "px": px, "stop": s_, "R": R, "qty": qty, "risk": qty * R, "pnl": 0.0, "part": False, "mx": h[d, j], "why": ""}
                held_syms.add(j)
                open_risk += qty * R
                # stop hit the same day it was bought (assume the worst order: after the fill)
                if l[d, j] <= s_:
                    sell(p, qty, s_ * (1 - SLIP), d, "same-day stop")
                    trades.append({"d": d, "xd": d, "sym": j, "R": p["pnl"] / p["risk"], "pnl": p["pnl"], "why": "same-day stop"})
                    if "R10" in on:
                        streak_l += 1
                        if streak_l >= 3:
                            brake, brake_wins = True, 0
                    continue
                pos.append(p)
        eq_curve[d] = cash + sum(p["qty"] * (c[d, p["j"]] if not np.isnan(c[d, p["j"]]) else p["px"]) for p in pos)
    return pd.DataFrame(trades), pd.Series(eq_curve, index=dates).iloc[start + 1:]


def stats(T, eq, capital=1_000_000):
    if T is None or not len(T):
        return {"n": 0}
    eqf = eq.ffill()
    dd = (1 - eqf / eqf.cummax()).max() * 100
    yrs = len(eqf) / 248
    tot = eqf.iloc[-1] / capital - 1
    w = T[T.pnl > 0]
    lo = T[T.pnl <= 0]
    pf = w.pnl.sum() / -lo.pnl.sum() if len(lo) and lo.pnl.sum() < 0 else np.inf
    return {"n": int(len(T)), "win": round(len(w) / len(T) * 100, 1), "expR": round(T.R.mean(), 3), "se": round(T.R.std() / np.sqrt(len(T)), 3),
            "avgW": round(w.R.mean(), 2) if len(w) else None, "avgL": round(lo.R.mean(), 2) if len(lo) else None,
            "pf": round(pf, 2), "ret": round(tot * 100, 1), "cagr": round(((1 + tot) ** (1 / yrs) - 1) * 100, 1) if tot > -1 else -100,
            "mdd": round(dd, 1)}


def by_year(T, eq, X, capital=1_000_000):
    out = []
    eqf = eq.ffill()
    ew = X["ew"]
    dates = X["c"].index
    for y in sorted(set(eqf.index.year)):
        e_ = eqf[eqf.index.year == y]
        prev = eqf[eqf.index.year < y]
        base = prev.iloc[-1] if len(prev) else capital
        tt = T[[dates[i].year == y for i in T.xd]] if len(T) else T
        mk = ew[ew.index.year == y]
        mprev = ew[ew.index.year < y]
        mbase = mprev.iloc[-1] if len(mprev) else mk.iloc[0]
        out.append({"year": int(y), "trades": int(len(tt)), "win": round((tt.pnl > 0).mean() * 100, 1) if len(tt) else None,
                    "expR": round(tt.R.mean(), 3) if len(tt) else None, "ret": round((e_.iloc[-1] / base - 1) * 100, 1),
                    "mdd": round((1 - e_ / pd.concat([pd.Series([base]), e_]).cummax().iloc[1:].values).max() * 100, 1),
                    "market": round((mk.iloc[-1] / mbase - 1) * 100, 1)})
    return out
