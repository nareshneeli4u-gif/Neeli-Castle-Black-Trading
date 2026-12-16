"""Download older NSE daily files (research only; stored on the history-data branch, never on the live site).

    python research/get_history.py --out hist/history --start 2018-01-01 --end 2023-01-31
"""
import argparse
import datetime as dt
import gzip
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scanner import backtest  # noqa: E402


def verify(bt):
    bdir = os.path.join(bt, "bhav")
    files = sorted(f for f in os.listdir(bdir) if f.endswith(".csv.gz"))
    by_year, small, rows = {}, [], {}
    for f in files:
        y = f[:4]
        by_year[y] = by_year.get(y, 0) + 1
        with gzip.open(os.path.join(bdir, f), "rt") as fh:
            n = sum(1 for _ in fh) - 1
        rows[f[:8]] = n
        if n < 1000:
            small.append([f[:8], n])
    missing = open(os.path.join(bt, "missing.txt")).read().split() if os.path.exists(os.path.join(bt, "missing.txt")) else []
    # spot checks: big names present on the first and last day
    probe = {}
    for f in (files[0], files[-1]) if files else ():
        d = pd.read_csv(os.path.join(bdir, f))
        probe[f[:8]] = {s: bool((d["symbol"] == s).any()) for s in ("RELIANCE", "TCS", "HDFCBANK", "INFY", "SBIN")}
    out = {"files": len(files), "first": files[0][:8] if files else None, "last": files[-1][:8] if files else None,
           "by_year": by_year, "holidays_or_missing": len(missing), "small_files": small[:20],
           "rows_median": int(pd.Series(rows).median()) if rows else 0, "probe": probe}
    with open(os.path.join(bt, "summary.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="2018-01-01")
    ap.add_argument("--end", default="2023-01-31")
    a = ap.parse_args()
    s = dt.date.fromisoformat(a.start)
    e = dt.date.fromisoformat(a.end)
    os.makedirs(a.out, exist_ok=True)
    got = backtest.download_history(a.out, s, e)
    print("[history] downloaded", got, "new days", flush=True)
    print("[history] summary", json.dumps(verify(a.out)), flush=True)


if __name__ == "__main__":
    main()
