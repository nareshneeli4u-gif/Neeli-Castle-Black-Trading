"""
Makes realistic-looking fake data in the same layout as the real download, for testing the pages offline.
Some stocks are given textbook patterns (tight bases, breakouts, pullbacks, turnarounds) so every section has something to show.
"""
import datetime as dt
import gzip
import os

import numpy as np
import pandas as pd

INDUSTRIES = ["Capital Goods", "Healthcare", "Automobile and Auto Components", "Chemicals", "Information Technology",
              "Financial Services", "Fast Moving Consumer Goods", "Realty", "Metals & Mining", "Consumer Durables",
              "Consumer Services", "Textiles", "Power", "Construction", "Oil Gas & Consumable Fuels", "Telecommunication"]
DRIFT = {"Capital Goods": .0011, "Healthcare": .0012, "Automobile and Auto Components": .0008, "Chemicals": .0007, "Textiles": .0009,
         "Information Technology": -.0004, "Realty": .0006, "Metals & Mining": -.0002, "Power": -.0003}


def trading_days(end, n):
    d, out = end, []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return out[::-1]


def make(data_dir, n_stocks=420, n_days=1000, seed=7, end=dt.date(2026, 12, 3)):
    rng = np.random.default_rng(seed)
    days = trading_days(end, n_days)
    syms, rows_uni = [], []
    letters = "ABCDEFGHIJKLMNOPRSTUVW"
    for i in range(n_stocks):
        s = "".join(rng.choice(list(letters), 3)) + ["TECH", "IND", "LABS", "FIN", "POWER", "AUTO", "CHEM", "INFRA", "TEX", "MOTORS"][i % 10]
        while s in syms:
            s += "X"
        syms.append(s)
        ind = INDUSTRIES[i % len(INDUSTRIES)]
        rows_uni.append((s, s.title() + " Limited", ind))
    uni = pd.DataFrame(rows_uni, columns=["symbol", "company", "industry"])

    n = n_days
    mkt = np.cumsum(rng.normal(0.0004, 0.009, n))
    data, listed = {}, {}
    for i, (s, _, ind) in enumerate(rows_uni):
        vol = rng.uniform(0.012, 0.03)
        drift = DRIFT.get(ind, 0.0002) + rng.normal(0, 0.0007)
        r = rng.normal(drift, vol, n) + np.diff(np.r_[0, mkt]) * rng.uniform(0.6, 1.3)
        kind = i % 12
        if kind == 0:   # tight base just under pivot (ready)
            r[-80:-40] = np.abs(rng.normal(0.004, 0.012, 40))
            r[-40:] = rng.normal(0, 0.012, 40) * np.linspace(1.2, 0.25, 40)
            r[-40:-25] -= 0.004
            r[-25:] += 0.0025
        elif kind == 1:  # breakout today
            r[-90:-30] = np.abs(rng.normal(0.003, 0.012, 60))
            r[-30:-1] = rng.normal(0, 0.009, 29) * np.linspace(1, 0.4, 29)
            r[-1] = 0.065
        elif kind == 2:  # pullback to EMA after strong run
            r[-70:-8] = np.abs(rng.normal(0.006, 0.014, 62))
            r[-8:-1] = -np.abs(rng.normal(0.007, 0.004, 7))
            r[-1] = 0.012
        elif kind == 3:  # turnaround (change of character)
            r[:-90] = rng.normal(-0.0012, vol, n - 90)
            r[-90:] = rng.normal(0.0028, vol * 0.8, 90)
        elif kind == 4:  # building base, still 8-12% below pivot
            r[-100:-60] = np.abs(rng.normal(0.005, 0.012, 40))
            r[-60:] = rng.normal(0, 0.016, 60) * np.linspace(1.4, 0.3, 60)
            r[-60:-45] -= 0.007
        close = 100 * np.exp(np.cumsum(r)) * rng.uniform(0.3, 30)
        if i % 24 == 6:   # PARAS-type: quiet base, launch on volume, 2 tight days
            b0 = close[-48]
            close[-48:-4] = b0 * (1 + 0.02 * np.sin(np.linspace(0, 9, 44)))
            close[-4:] = b0 * np.array([1.07, 1.14, 1.145, 1.14])
        if i % 24 == 12:  # Launch, Rest, Release: still resting
            b0 = close[-45]
            close[-45:-23] = b0 * np.linspace(1.0, 1.4, 22)
            close[-23:-21] = b0 * np.array([1.36, 1.33])
            close[-21:] = b0 * (1.335 + 0.022 * np.sin(np.linspace(0, 9, 21)) * np.linspace(1, 0.15, 21))
        if i % 24 == 18:  # falling channel, breakout today
            b0 = close[-42]; x = np.arange(41)
            close[-42:-1] = b0 * (1 - 0.004 * x + 0.03 * np.sin(x / 2.2))
            close[-1] = close[-2] * 1.10
        spread = np.abs(rng.normal(0, vol * 0.7, n)) + 0.003
        if kind in (0, 4):
            spread[-12:] *= 0.35
        if i % 24 == 6:
            spread[-48:] = 0.008; spread[-2:] = 0.004
        if i % 24 == 12:
            spread[-21:] = np.linspace(0.012, 0.003, 21)
        high = close * (1 + spread * rng.uniform(0.3, 1, n))
        low = close * (1 - spread * rng.uniform(0.3, 1, n))
        opn = np.clip(close * (1 + rng.normal(0, vol * 0.5, n)), low, high)
        base_v = rng.uniform(2e5, 4e6)
        v = base_v * np.exp(rng.normal(0, 0.35, n)) * (1 + 8 * np.abs(r))
        if i % 24 == 6:
            v[-48:-4] = base_v * 0.7; v[-4] = base_v * 3; v[-3] = base_v * 2.2; v[-2:] = base_v * 0.9
        if i % 24 == 18:
            v[-1] = base_v * 2.6
        if i % 24 == 12:
            v[-70:-45] = base_v * 0.9; v[-45:-23] = base_v * 2.4; v[-23:] = base_v * np.linspace(1.0, 0.4, 23)
        if kind == 1:
            v[-1] *= 3.2
            v[-15:-1] *= 0.6
        if kind in (0, 2, 4):
            v[-8:] *= 0.55
        prev = np.r_[close[0], close[:-1]]
        if i == 5:  # a 1:2 split 100 days ago, to test the adjustment
            k = n - 100
            close[k:] /= 2; high[k:] /= 2; low[k:] /= 2; opn[k:] /= 2; v[k:] *= 2
            prev = np.r_[close[0], close[:-1]]
            prev[k] = close[k - 1] / 2
        data[s] = (opn, high, low, close, prev, v)
        if i % 29 == 7:  # a recent IPO: no rows before its listing day
            listed[s] = n - int(rng.integers(12, 220))
            if i % 58 == 7:  # give some a tight base near their post-listing high
                k = listed[s]
                seg = np.r_[np.abs(rng.normal(0.02, 0.02, 6)), rng.normal(0, 0.006, n - k - 6)]
                close[k:] = close[k] * np.exp(np.cumsum(seg)); high[k:] = close[k:] * 1.012; low[k:] = close[k:] * 0.988; opn[k:] = close[k:]
                prev = np.r_[close[0], close[:-1]]; data[s] = (opn, high, low, close, prev, v)

    bdir, idir = os.path.join(data_dir, "bhav"), os.path.join(data_dir, "idx")
    os.makedirs(bdir, exist_ok=True)
    os.makedirs(idir, exist_ok=True)
    all_close = np.array([data[s][3] / data[s][3][0] for s in syms])
    n500 = 20000 * all_close.mean(axis=0)
    idx_names = {"Nifty 50": 1.1, "Nifty 500": 1.0, "Nifty Midcap 100": 2.4, "Nifty Smallcap 250": 0.8, "Nifty Microcap 250": 1.3,
                 "Nifty Pharma": 1.0, "Nifty Healthcare Index": 0.6, "Nifty Auto": 1.2, "Nifty IT": 1.7, "Nifty Realty": 0.05,
                 "Nifty Metal": 0.5, "Nifty India Defence": 0.4, "Nifty FMCG": 2.8, "Nifty Bank": 2.7, "Nifty Chemicals": 1.1}
    sect_series = {}
    for nm in idx_names:
        key = next((ind for ind in INDUSTRIES if nm.split()[1].lower()[:4] in ind.lower()), None)
        members = [k for k, (s, _, ind) in enumerate(rows_uni) if ind == key] if key else list(range(len(syms)))
        sect_series[nm] = all_close[members].mean(axis=0) * 10000 * idx_names[nm]
    for t, d in enumerate(days):
        key = d.strftime("%Y%m%d")
        rows = []
        for s in syms:
            if t < listed.get(s, 0):
                continue
            o_, h_, l_, c_, p_, v_ = data[s]
            rows.append((s, "EQ", round(o_[t], 2), round(h_[t], 2), round(l_[t], 2), round(c_[t], 2), round(p_[t], 2), int(v_[t]),
                         round(v_[t] * c_[t] / 1e7, 2), round(float(np.clip(rng.normal(45, 12), 5, 95)), 1)))
        df = pd.DataFrame(rows, columns=["symbol", "series", "open", "high", "low", "close", "prev", "vol", "val_cr", "deliv"])
        with gzip.open(os.path.join(bdir, key + ".csv.gz"), "wt") as f:
            df.to_csv(f, index=False)
        idf = pd.DataFrame({"index": list(sect_series), "close": [round(sect_series[k][t], 2) for k in sect_series]})
        with gzip.open(os.path.join(idir, key + ".csv.gz"), "wt") as f:
            idf.to_csv(f, index=False)
    uni.to_csv(os.path.join(data_dir, "universe.csv"), index=False)
    return len(syms), len(days)


if __name__ == "__main__":
    import sys
    print(make(sys.argv[1]))


def make_groups(data_dir, seed=11):
    """Fake NSE industry classification and themes for the sample stocks (testing only)."""
    import random
    rnd = random.Random(seed)
    uni = pd.read_csv(os.path.join(data_dir, "universe.csv"))
    rows = []
    for _, r in uni.iterrows():
        sec = r["industry"]
        k = rnd.randint(0, 4)
        rows.append({"symbol": r["symbol"], "macro": sec, "sector": sec, "industry": f"{sec} - type {k % 2 + 1}",
                     "basic": f"{sec} - group {k + 1}" if rnd.random() < 0.9 else "", "checked": "2026-12-01"})
    pd.DataFrame(rows).to_csv(os.path.join(data_dir, "industry.csv"), index=False)
    syms = list(uni["symbol"])
    with open(os.path.join(data_dir, "themes.txt"), "w") as f:
        for i, name in enumerate(["Defence", "Railways", "PSU Banks", "Capital Markets", "Renewable Energy", "EMS", "Hospitals", "Tiny theme"]):
            mem = rnd.sample(syms, 2 if name == "Tiny theme" else rnd.randint(6, 14))
            f.write(f"{name}: {', '.join(mem)}\n")
