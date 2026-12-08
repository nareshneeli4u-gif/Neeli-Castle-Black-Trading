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
PER_RUN = 1300        # stocks asked per evening (stops at the time limit)
TIME_BUDGET = 12 * 60  # seconds per evening, at most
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
    diag = {"nse_codes": []}
    for i, sym in enumerate(todo):
        if time.time() - t0 > TIME_BUDGET or fails >= 4:
            break
        try:
            r = s.get("https://www.nseindia.com/api/quote-equity?symbol=" + urllib.parse.quote(sym), timeout=20)
            if len(diag["nse_codes"]) < 6:
                diag["nse_codes"].append(r.status_code)
            info = r.json().get("industryInfo") or {} if r.status_code == 200 else None
        except Exception as e:
            if len(diag["nse_codes"]) < 6:
                diag["nse_codes"].append(type(e).__name__)
            info = None
        if info is None:
            fails += 1
            if fails == 2:                         # refresh cookies and slow down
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
    if len(rows) < 20 and fails >= 4:                # NSE refused: try BSE's full list of companies instead
        try:
            got = from_bse(s, todo, data_dir, diag, t0 + TIME_BUDGET)
            rows = [r for r in got if r["symbol"] in set(todo)] or rows
        except Exception as e:
            diag["bse"] = f"{type(e).__name__}: {e}"[:200]
    save_diag(data_dir, diag)
    if rows:
        new = pd.DataFrame(rows)
        out = pd.concat([have[~have["symbol"].isin(new["symbol"])], new], ignore_index=True)[COLS]
        out.to_csv(os.path.join(data_dir, "industry.csv"), index=False)
        have = out
    note = f" (NSE answers: {diag['nse_codes']}; BSE: {diag.get('bse', 'not tried')})"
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


def save_diag(data_dir, diag):
    try:
        with open(os.path.join(data_dir, "industry_log.json"), "w") as f:
            json.dump(diag, f, indent=1, default=str)
    except Exception:
        pass


def _pick(rec, *names):
    low = {k.lower().replace(" ", "").replace("_", ""): v for k, v in rec.items()}
    for n in names:
        v = low.get(n.lower().replace(" ", "").replace("_", ""))
        if v not in (None, "", "-"):
            return str(v).strip()
    return ""


def from_bse(s, todo, data_dir, diag, deadline):
    """BSE's list of active equity companies, matched to NSE symbols by ISIN (or by the same symbol)."""
    import io
    today = dt.date.today().isoformat()
    h = {"Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com", "Accept": "application/json, text/plain, */*"}
    r = s.get("https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?Group=&Scripcode=&industry=&segment=Equity&status=Active",
              headers=h, timeout=60)
    diag["bse_code"] = r.status_code
    data = r.json()
    if isinstance(data, dict):
        data = data.get("Table") or next((v for v in data.values() if isinstance(v, list)), [])
    diag["bse_rows"] = len(data)
    diag["bse_sample"] = data[:2]
    # NSE symbol <-> ISIN, from NSE's own list of listed companies
    isin_sym = {}
    try:
        from .fetch import BASE
        e = s.get(BASE + "/content/equities/EQUITY_L.csv", timeout=30)
        el = pd.read_csv(io.BytesIO(e.content))
        el.columns = [c.strip().upper() for c in el.columns]
        isin_sym = dict(zip(el["ISIN NUMBER"].astype(str).str.strip(), el["SYMBOL"].astype(str).str.strip()))
    except Exception as ex:
        diag["nse_isin"] = f"{type(ex).__name__}"
    # BSE scrip code of each NSE symbol we want (matched by ISIN, else by the same symbol)
    want = set(todo)
    code_of = {}
    for rec in data:
        isin = _pick(rec, "ISIN_NUMBER", "ISIN")
        sym = isin_sym.get(isin) or _pick(rec, "scrip_id", "ScripId", "SCRIP_ID")
        code = _pick(rec, "SCRIP_CD", "ScripCode")
        if sym in want and code and sym not in code_of:
            code_of[sym] = code
    diag["bse_matched_codes"] = len(code_of)
    rows, nfail = [], 0
    for sym in todo:                                   # most traded first
        if sym not in code_of or time.time() > deadline or nfail >= 10:
            continue
        try:
            r = s.get("https://api.bseindia.com/BseIndiaAPI/api/ComHeadernew/w?quotetype=EQ&scripcode=" + code_of[sym] + "&seriesid=",
                      headers=h, timeout=20)
            rec = r.json()
        except Exception as e:
            nfail += 1
            diag.setdefault("bse_errors", []).append(type(e).__name__)
            continue
        if "bse_quote_sample" not in diag:
            diag["bse_quote_sample"] = rec
        if isinstance(rec, list):
            rec = rec[0] if rec else {}
        basic = _pick(rec, "ISubGroup", "ISubgroup", "ISubGroupName", "BasicIndustry", "Basic Industry")
        indus = _pick(rec, "IGroup", "IGroupName", "IndustryNew", "Industry New", "Industry")
        sect = _pick(rec, "Sector", "SectorName", "SectorNew")
        macro = _pick(rec, "MacroSector", "Macro")
        nfail = 0
        if basic or indus:
            rows.append({"symbol": sym, "macro": macro, "sector": sect, "industry": indus, "basic": basic, "checked": today})
        time.sleep(0.25)
    diag["bse"] = f"classified {len(rows)} stocks from BSE stock pages"
    return rows
