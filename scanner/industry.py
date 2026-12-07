"""
Industry groups and themes.

NSE classifies every stock at four levels: macro sector > sector > industry > basic industry.
The free index files only give the sector level, so this module asks NSE's quote page for each stock's
full classification, a few hundred stocks per evening, and keeps the answers in data/industry.csv.
Once a stock is known it is only re-checked every 120 days, so after the first 3-4 evenings this
takes under a minute.

Themes (Defence, Railways, PSU Banks ...) are hand-made baskets that cut across sectors. They live in
config/themes.txt, one theme per line:   Theme name: SYMBOL1, SYMBOL2, ...
You can edit that file on GitHub; symbols that are not traded are simply ignored.
"""
import datetime as dt
import json
import os
import time
import urllib.parse

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ["symbol", "macro", "sector", "industry", "basic", "checked"]
PER_RUN = 450          # stocks asked per evening
TIME_BUDGET = 9 * 60   # seconds per evening, at most
RECHECK_DAYS = 120


def log(*a):
    print("[industry]", *a, flush=True)


def load(data_dir):
    p = os.path.join(data_dir, "industry.csv")
    if os.path.exists(p):
        try:
            return pd.read_csv(p, dtype=str).fillna("")
        except Exception:
            pass
    return pd.DataFrame(columns=COLS)


def load_themes(data_dir):
    p = os.path.join(data_dir, "themes.txt")
    if not os.path.exists(p):
        p = os.path.join(ROOT, "config", "themes.txt")
    out = {}
    if not os.path.exists(p):
        return out
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        name, syms = line.split(":", 1)
        members = [s.strip().upper() for s in syms.split(",") if s.strip()]
        if members:
            out[name.strip()] = sorted(set(out.get(name.strip(), []) + members))
    return out


def update(data_dir, bhav_latest):
    """Fill in / refresh the classification for the most traded stocks first."""
    import requests
    from .fetch import HEADERS
    have = load(data_dir)
    today = dt.date.today()
    known = {}
    for _, r in have.iterrows():
        try:
            age = (today - dt.date.fromisoformat(r["checked"])).days
        except Exception:
            age = 999
        known[r["symbol"]] = age
    b = bhav_latest.copy()
    b = b[b["series"].isin(["EQ", "BE"]) & (b["close"] >= 20)]
    if "val_cr" not in b or b["val_cr"].isna().all():
        b["val_cr"] = b["close"] * b["vol"] / 1e7
    todo = [s for s in b.sort_values("val_cr", ascending=False)["symbol"] if known.get(s, 999) > RECHECK_DAYS][:PER_RUN]
    if not todo:
        return f"{len(have)} stocks classified, all up to date"
    s = requests.Session()
    s.headers.update({**HEADERS, "Accept": "application/json,text/plain,*/*", "Referer": "https://www.nseindia.com/get-quotes/equity"})
    try:
        s.get("https://www.nseindia.com/", timeout=15)
        s.get("https://www.nseindia.com/market-data/live-equity-market", timeout=15)
    except Exception:
        pass
    rows, fails, t0 = [], 0, time.time()
    for i, sym in enumerate(todo):
        if time.time() - t0 > TIME_BUDGET or fails >= 8:
            break
        try:
            r = s.get("https://www.nseindia.com/api/quote-equity?symbol=" + urllib.parse.quote(sym), timeout=20)
            info = r.json().get("industryInfo") or {} if r.status_code == 200 else None
        except Exception:
            info = None
        if info is None:
            fails += 1
            if fails in (3, 6):                         # refresh cookies and slow down
                time.sleep(5)
                try:
                    s.get("https://www.nseindia.com/", timeout=15)
                except Exception:
                    pass
            continue
        fails = 0
        rows.append({"symbol": sym, "macro": info.get("macro", ""), "sector": info.get("sector", ""), "industry": info.get("industry", ""),
                     "basic": info.get("basicIndustry", ""), "checked": today.isoformat()})
        time.sleep(0.35)
    if rows:
        new = pd.DataFrame(rows)
        out = pd.concat([have[~have["symbol"].isin(new["symbol"])], new], ignore_index=True)[COLS]
        out.to_csv(os.path.join(data_dir, "industry.csv"), index=False)
        have = out
    note = " (NSE stopped answering; will continue tomorrow)" if fails >= 8 else ""
    return f"classified {len(rows)} of {len(todo)} asked; {len(have)} stocks known{note}"


def groups_for(syms, sector, ind, themes, min_ind=4, min_theme=3):
    """Return (industry group of each stock, {theme: [members]}).

    Industry group = NSE basic industry. If fewer than `min_ind` liquid stocks share it, it is rolled up to the
    NSE industry, and then to the sector, so every group has enough stocks to mean something.
    Stocks NSE has not classified yet keep their sector name.
    """
    syms = list(syms)
    m = ind.set_index("symbol") if len(ind) else pd.DataFrame(columns=COLS[1:])
    basic = pd.Series({s: (m.at[s, "basic"] if s in m.index else "") or "" for s in syms})
    indus = pd.Series({s: (m.at[s, "industry"] if s in m.index else "") or "" for s in syms})
    g = basic.where(basic != "", indus)
    small = g.map(g.value_counts()) < min_ind
    g = g.where(~small | (g == ""), indus)
    small = g.map(g.value_counts()) < min_ind
    g = g.where(~small & (g != ""), sector.reindex(syms))
    tset = set(syms)
    th = {k: [s for s in v if s in tset] for k, v in themes.items()}
    th = {k: v for k, v in th.items() if len(v) >= min_theme}
    return g, th, int((basic != "").sum())
