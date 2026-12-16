"""
Downloads NSE end-of-day files and keeps a small local copy, so each evening only the new day is downloaded.

Files kept in data/:
  bhav/YYYYMMDD.csv.gz   one row per stock: open, high, low, close, previous close, volume, value, delivery %
  idx/YYYYMMDD.csv.gz    closing value of every NSE index
  universe.csv           stock symbol, company name and industry (from the Nifty Total Market + Microcap 250 lists)
  missing.txt            dates NSE had no file for (holidays), so they are not asked for again
"""
import datetime as dt
import gzip
import io
import json
import os
import time
import zipfile

import pandas as pd

try:
    import requests
except ImportError:  # only needed when downloading
    requests = None

from . import settings

BASE = "https://nsearchives.nseindia.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36",
    "Accept": "text/csv,application/zip,application/octet-stream,*/*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}
UNIVERSE_LISTS = ["ind_niftytotalmarket_list.csv", "ind_niftymicrocap250_list.csv", "ind_nifty500list.csv"]

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LAST = {"blocked": False, "failed": 0, "got": 0, "copies": []}   # what the last update()/load() saw (for the health check)


def _closes(df):
    df = df[df["series"].isin(["EQ", "BE", "BZ", "SM", "ST"])] if "series" in df.columns else df
    return df.drop_duplicates("symbol").set_index("symbol")["close"]


def is_holiday_copy(df, prev_df):
    """On market holidays NSE's archive serves the previous trading day's file again under the holiday's date.
    Such a file has (practically) every close identical to the day before. A real trading day never does."""
    if prev_df is None or df is None or df.empty:
        return False
    a, b = _closes(df), _closes(prev_df)
    com = a.index.intersection(b.index)
    return len(com) > 500 and float((a.loc[com] == b.loc[com]).mean()) > 0.95


def log(*a):
    print("[fetch]", *a, flush=True)


class Net:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        try:  # a first visit sets cookies; not always needed for the archive server
            self.s.get("https://www.nseindia.com/", timeout=15)
        except Exception:
            pass

    def get(self, url, tries=3):
        self.status = None
        for i in range(tries):
            try:
                r = self.s.get(url, timeout=30)
                self.status = r.status_code
                if r.status_code == 200 and len(r.content) > 200:
                    return r.content
                if r.status_code == 404:
                    return None
                log("HTTP", r.status_code, url)
            except Exception as e:
                log("error", type(e).__name__, url)
            time.sleep(2 * (i + 1))
        return None


def _clean_cols(df):
    df.columns = [c.strip() for c in df.columns]
    for c in df.columns:
        if not pd.api.types.is_numeric_dtype(df[c]):
            df[c] = df[c].astype(str).str.strip()
    return df


def parse_full_bhav(raw):
    """sec_bhavdata_full_DDMMYYYY.csv -> our columns."""
    df = _clean_cols(pd.read_csv(io.BytesIO(raw)))
    df = df[df["SERIES"].isin(settings.SERIES)]
    num = lambda c: pd.to_numeric(df[c].replace({"-": None, "": None}), errors="coerce")
    out = pd.DataFrame({
        "symbol": df["SYMBOL"], "series": df["SERIES"],
        "open": num("OPEN_PRICE"), "high": num("HIGH_PRICE"), "low": num("LOW_PRICE"),
        "close": num("CLOSE_PRICE"), "prev": num("PREV_CLOSE"), "vol": num("TTL_TRD_QNTY"),
        "val_cr": num("TURNOVER_LACS") / 100.0, "deliv": num("DELIV_PER"),
    })
    return out


def parse_udiff(raw):
    """BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip -> our columns (no delivery %)."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    df = _clean_cols(pd.read_csv(z.open(z.namelist()[0])))
    df = df[df["SctySrs"].isin(settings.SERIES)]
    out = pd.DataFrame({
        "symbol": df["TckrSymb"], "series": df["SctySrs"],
        "open": df["OpnPric"], "high": df["HghPric"], "low": df["LwPric"], "close": df["ClsPric"],
        "prev": df["PrvsClsgPric"], "vol": df["TtlTradgVol"], "val_cr": df["TtlTrfVal"] / 1e7, "deliv": float("nan"),
    })
    return out


def parse_index(raw):
    df = _clean_cols(pd.read_csv(io.BytesIO(raw)))
    return pd.DataFrame({"index": df["Index Name"], "close": pd.to_numeric(df["Closing Index Value"], errors="coerce")})


def _write(path, df):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        df.to_csv(f, index=False)


def update(data_dir, today=None):
    """Bring data/ up to date. Returns a short report string."""
    if requests is None:
        raise SystemExit("The 'requests' package is needed to download data.")
    net = Net()
    today = today or dt.datetime.now(IST).date()
    bdir, idir = os.path.join(data_dir, "bhav"), os.path.join(data_dir, "idx")
    os.makedirs(bdir, exist_ok=True)
    os.makedirs(idir, exist_ok=True)
    miss_path = os.path.join(data_dir, "missing.txt")
    missing = set(open(miss_path).read().split()) if os.path.exists(miss_path) else set()
    have = {f[:8] for f in os.listdir(bdir) if f.endswith(".csv.gz")}

    got, failed, d, trading_seen, blocked = 0, 0, today, len(have), 0
    # Walk back over calendar days until we hold enough trading days.
    limit = today - dt.timedelta(days=int(settings.LONG_DAYS * 1.47) + 20)
    recent = today - dt.timedelta(days=int(settings.HISTORY_DAYS * 1.47) + 10)   # full detail kept only this far back
    while d >= limit:
        key = d.strftime("%Y%m%d")
        if d.weekday() < 5 and key not in have and key not in missing:
            ddmmyyyy = d.strftime("%d%m%Y")
            raw = net.get(f"{BASE}/products/content/sec_bhavdata_full_{ddmmyyyy}.csv")
            st1 = net.status
            df = parse_full_bhav(raw) if raw else None
            if df is None or df.empty:
                raw = net.get(f"{BASE}/content/cm/BhavCopy_NSE_CM_0_0_0_{key}_F_0000.csv.zip")
                df = parse_udiff(raw) if raw else None
            not_there = st1 == 404 and net.status == 404
            if df is not None and not df.empty and _copy_of_previous(bdir, key, df, have):
                missing.add(key)             # a market holiday served as a copy of the previous day: not a trading day
                log("holiday copy refused", key)
                df = None
                not_there = False
            elif df is not None and not df.empty:
                if d < recent:   # older days: keep only what the weekly / monthly views need
                    df = df[["symbol", "series", "open", "high", "low", "close", "prev", "vol"]]
                _write(os.path.join(bdir, key + ".csv.gz"), df)
                have.add(key)
                got += 1
                trading_seen += 1
                if d >= recent:
                    iraw = net.get(f"{BASE}/content/indices/ind_close_all_{ddmmyyyy}.csv")
                    if iraw:
                        _write(os.path.join(idir, key + ".csv.gz"), parse_index(iraw))
                log("saved", key)
                blocked = 0
            elif not_there and d < today - dt.timedelta(days=3):
                missing.add(key)  # holiday: NSE says the file does not exist
            else:
                failed += 1
                blocked = 0 if not_there else blocked + 1
                if blocked >= 6:
                    log("NSE is refusing downloads right now; stopping and keeping what we have")
                    LAST["blocked"] = True
                    break
            time.sleep(0.35)
        if len(have) >= settings.LONG_DAYS and d < today - dt.timedelta(days=10):
            break
        if got >= settings.MAX_NEW_PER_RUN:
            log(f"downloaded {got} days this run; the rest of the history comes next run")
            break
        d -= dt.timedelta(days=1)

    # NSE sometimes publishes the stock file before the delivery column is filled: re-fetch recent days with no delivery
    for key in sorted(have)[-3:]:
        fp = os.path.join(bdir, key + ".csv.gz")
        try:
            old = pd.read_csv(fp)
            if "deliv" in old.columns and old["deliv"].notna().mean() >= 0.5:
                continue
        except Exception:
            continue
        dd = dt.datetime.strptime(key, "%Y%m%d")
        raw = net.get(f"{BASE}/products/content/sec_bhavdata_full_{dd.strftime('%d%m%Y')}.csv")
        df = parse_full_bhav(raw) if raw else None
        if df is not None and not df.empty and "deliv" in df.columns and df["deliv"].notna().mean() >= 0.5:
            _write(fp, df)
            log("re-saved with delivery data", key)
        else:
            log("delivery data not published yet", key)
        time.sleep(0.35)

    # NSE often publishes the index file later than the stock file: retry any recent day that has prices but no index file
    have_idx = {f[:8] for f in os.listdir(idir) if f.endswith(".csv.gz")}
    imiss_path = os.path.join(data_dir, "idx_missing.txt")
    imiss = set(open(imiss_path).read().split()) if os.path.exists(imiss_path) else set()
    recent_keys = sorted(have)[-settings.HISTORY_DAYS:]
    for key in recent_keys:
        if key in have_idx or (key in imiss and key not in recent_keys[-10:]):
            continue
        dd = dt.datetime.strptime(key, "%Y%m%d")
        iraw = net.get(f"{BASE}/content/indices/ind_close_all_{dd.strftime('%d%m%Y')}.csv")
        if iraw:
            _write(os.path.join(idir, key + ".csv.gz"), parse_index(iraw))
            log("saved index file (retry)", key)
        else:
            log("index file not published yet", key)
            if key not in recent_keys[-10:]:
                imiss.add(key)          # older day NSE never published: don't ask again
        time.sleep(0.35)
    with open(imiss_path, "w") as f:
        f.write("\n".join(sorted(imiss)))

    with open(miss_path, "w") as f:
        f.write("\n".join(sorted(missing)))
    # trim old files
    keep = sorted(have)[-settings.LONG_DAYS:]
    keep_idx = set(keep[-settings.HISTORY_DAYS:])
    keep = set(keep)
    for f in os.listdir(bdir):
        if f[:8] not in keep:
            os.remove(os.path.join(bdir, f))
    for f in os.listdir(idir):
        if f[:8] not in keep_idx:
            os.remove(os.path.join(idir, f))

    uni = update_universe(net, data_dir)
    try:
        uni += "; " + update_bands(net, data_dir)
    except Exception as e:                       # the band list must never stop the daily update
        log("price bands skipped", type(e).__name__, e)
    try:
        uni += "; " + update_extras(net, data_dir)
    except Exception as e:                       # extras must never stop the daily update
        log("extras skipped", type(e).__name__, e)
    if not keep:
        raise SystemExit("No data could be downloaded from NSE.")
    LAST["failed"], LAST["got"] = failed, got
    return f"downloaded {got} new day(s), {failed} failed; {len(keep)} days held; universe {uni}"


def update_universe(net, data_dir):
    frames = []
    for name in UNIVERSE_LISTS:
        raw = net.get(f"{BASE}/content/indices/{name}") or net.get(f"https://www.niftyindices.com/IndexConstituent/{name}")
        if raw:
            try:
                df = _clean_cols(pd.read_csv(io.BytesIO(raw)))
                frames.append(df[["Symbol", "Company Name", "Industry"]])
            except Exception as e:
                log("could not read", name, e)
    path = os.path.join(data_dir, "universe.csv")
    if frames:
        u = pd.concat(frames).drop_duplicates("Symbol")
        u.columns = ["symbol", "company", "industry"]
        u.to_csv(path, index=False)
        return f"{len(u)} stocks with sectors"
    return "kept previous list" if os.path.exists(path) else "not available"


SIZE_LISTS = [("Large", "ind_nifty100list.csv"), ("Mid", "ind_niftymidcap150list.csv"),
              ("Small", "ind_niftysmallcap250list.csv"), ("Micro", "ind_niftymicrocap250_list.csv")]
KITE_URL = "https://api.kite.trade/instruments/NSE"
DHAN_URL = "https://images.dhan.co/api-data/api-scrip-master.csv"


def _old(path, days=7):
    return not os.path.exists(path) or time.time() - os.path.getmtime(path) > days * 86400


def load_fno(data_dir):
    p = os.path.join(data_dir, "fno.csv")
    try:
        return set(pd.read_csv(p)["symbol"].astype(str).str.strip())
    except Exception:
        return set()


def update_extras(net, data_dir):
    """Once a week: company size lists (Nifty 100 / Midcap 150 / Smallcap 250 / Microcap 250)
    and the chart ids Zerodha Kite and Dhan need for their chart links."""
    out = []
    spath = os.path.join(data_dir, "size.csv")
    if _old(spath):
        rows = []
        for size, name in SIZE_LISTS:
            raw = net.get(f"{BASE}/content/indices/{name}") or net.get(f"https://www.niftyindices.com/IndexConstituent/{name}")
            if raw:
                try:
                    df = _clean_cols(pd.read_csv(io.BytesIO(raw)))
                    rows += [(str(x).strip(), size) for x in df["Symbol"]]
                except Exception as e:
                    log("could not read", name, e)
        if len({r[1] for r in rows}) >= 3:
            pd.DataFrame(rows, columns=["symbol", "size"]).drop_duplicates("symbol").to_csv(spath, index=False)
            out.append(f"size lists {len(rows)}")
        else:
            out.append("size lists not available")
    fpath = os.path.join(data_dir, "fno.csv")         # stocks with futures & options (for the Screener's F&O filter)
    if _old(fpath):
        raw = net.get(f"{BASE}/content/fo/fo_mktlots.csv")
        try:
            df = pd.read_csv(io.BytesIO(raw)) if raw else None
            if df is not None:
                df.columns = [str(c).strip().upper() for c in df.columns]
                col = "SYMBOL" if "SYMBOL" in df.columns else df.columns[1]
                syms = [str(x).strip() for x in df[col] if str(x).strip() and str(x).strip().upper() not in ("SYMBOL", "NAN")]
                syms = [x for x in syms if not x.upper().startswith(("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT"))]
                if len(syms) > 100:
                    pd.DataFrame({"symbol": sorted(set(syms))}).to_csv(fpath, index=False)
                    out.append(f"F&O list {len(set(syms))}")
        except Exception as e:
            log("could not read F&O list", e)
    bpath = os.path.join(data_dir, "broker_ids.json")
    if _old(bpath):
        ids = {}
        try:
            r = requests.get(KITE_URL, timeout=60)
            if r.status_code == 200:
                k = pd.read_csv(io.BytesIO(r.content), usecols=["instrument_token", "tradingsymbol", "segment", "instrument_type"])
                k = k[(k["segment"] == "NSE") & (k["instrument_type"] == "EQ")]
                for t, sy in zip(k["instrument_token"], k["tradingsymbol"]):
                    ids.setdefault(str(sy), [None, None])[0] = int(t)
        except Exception as e:
            log("kite ids", type(e).__name__, e)
        try:
            r = requests.get(DHAN_URL, timeout=90)
            if r.status_code == 200:
                d = pd.read_csv(io.BytesIO(r.content), usecols=["SEM_EXM_EXCH_ID", "SEM_SEGMENT", "SEM_SMST_SECURITY_ID", "SEM_TRADING_SYMBOL", "SEM_SERIES"], low_memory=False)
                d = d[(d["SEM_EXM_EXCH_ID"] == "NSE") & (d["SEM_SEGMENT"] == "E") & d["SEM_SERIES"].isin(["EQ", "BE", "SM", "ST"])]
                for t, sy in zip(d["SEM_SMST_SECURITY_ID"], d["SEM_TRADING_SYMBOL"]):
                    ids.setdefault(str(sy), [None, None])[1] = int(t)
        except Exception as e:
            log("dhan ids", type(e).__name__, e)
        if len(ids) > 500:
            with open(bpath, "w") as f:
                json.dump(ids, f, separators=(",", ":"))
        out.append(f"chart ids {len(ids)}")
    return ", ".join(out) or "extras fresh"


def update_bands(net, data_dir):
    """NSE's price band (circuit limit) for every stock with one: 2%, 5%, 10% or 20%, plus surveillance remarks
    (GSM / ASM stages). F&O stocks have no fixed band and are not in this file. Downloaded every evening."""
    path = os.path.join(data_dir, "bands.csv")
    raw = net.get(f"{BASE}/content/equities/sec_list.csv")
    if not raw:
        return "price bands: kept previous list" if os.path.exists(path) else "price bands: not available"
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    df = df.rename(columns={"security_name": "name"})
    need = {"symbol", "series", "band"}
    if not need <= set(df.columns) or len(df) < 500:
        return "price bands: file not as expected, kept previous list"
    for k in ("symbol", "series", "band", "remarks"):
        if k in df.columns:
            df[k] = df[k].astype(str).str.strip()
    df["remarks"] = df["remarks"].replace({"-": "", "nan": ""}) if "remarks" in df.columns else ""
    df[["symbol", "series", "band", "remarks"]].to_csv(path, index=False)
    return f"price bands {len(df)}"


def load_bands(data_dir):
    """symbol -> {"band": 2/5/10/20 or None, "rem": surveillance remark}. EQ row preferred over BE / others."""
    try:
        df = pd.read_csv(os.path.join(data_dir, "bands.csv"), dtype=str).fillna("")
    except Exception:
        return {}
    df["o"] = df["series"].map({"EQ": 0, "BE": 1}).fillna(2)
    out = {}
    for r in df.sort_values("o").itertuples():
        if r.symbol in out:
            continue
        try:
            b = float(r.band)
        except ValueError:
            b = None
        out[r.symbol] = {"band": b, "rem": r.remarks, "series": r.series}
    return out


def load_size(data_dir):
    p = os.path.join(data_dir, "size.csv")
    try:
        return dict(pd.read_csv(p).values) if os.path.exists(p) else {}
    except Exception:
        return {}


def _copy_of_previous(bdir, key, df, have):
    """Is this new file a copy of the latest held trading day before it (within 10 days)?"""
    earlier = sorted(k for k in have if k < key)
    if not earlier:
        return False
    pk = earlier[-1]
    if (dt.datetime.strptime(key, "%Y%m%d") - dt.datetime.strptime(pk, "%Y%m%d")).days > 10:
        return False
    try:
        return is_holiday_copy(df, pd.read_csv(os.path.join(bdir, pk + ".csv.gz")))
    except Exception:
        return False


def load(data_dir):
    """Read everything held locally. Returns (bhav long frame, index long frame, universe frame).
    Safety net: a day whose file is a copy of the day before (a holiday served twice by NSE) is skipped."""
    bdir, idir = os.path.join(data_dir, "bhav"), os.path.join(data_dir, "idx")
    parts, prev, LAST["copies"] = [], None, []
    for f in sorted(os.listdir(bdir)):
        if f.endswith(".csv.gz"):
            df = pd.read_csv(os.path.join(bdir, f))
            if is_holiday_copy(df, prev):
                LAST["copies"].append(f[:8])
                continue
            prev = df
            df["date"] = pd.Timestamp(f[:8])
            parts.append(df)
    bhav = pd.concat(parts, ignore_index=True)
    iparts = []
    if os.path.isdir(idir):
        for f in sorted(os.listdir(idir)):
            if f.endswith(".csv.gz"):
                df = pd.read_csv(os.path.join(idir, f))
                df["date"] = pd.Timestamp(f[:8])
                iparts.append(df)
    idx = pd.concat(iparts, ignore_index=True) if iparts else pd.DataFrame(columns=["index", "close", "date"])
    upath = os.path.join(data_dir, "universe.csv")
    uni = pd.read_csv(upath) if os.path.exists(upath) else pd.DataFrame(columns=["symbol", "company", "industry"])
    return bhav, idx, uni
