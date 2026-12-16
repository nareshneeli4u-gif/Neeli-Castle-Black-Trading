"""Download NSE's corporate actions (splits, bonuses, demergers...) for research price adjustment.
Stored on the history-data branch as history/corp_actions.json. Never used by the live site.

    python research/get_corp_actions.py --out hist/history --start-year 2018 --end-year 2026
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scanner import fetch  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--start-year", type=int, default=2018)
    ap.add_argument("--end-year", type=int, default=2026)
    a = ap.parse_args()
    net = fetch.Net()
    net.s.headers.update({"Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-actions"})
    try:
        net.s.get("https://www.nseindia.com/companies-listing/corporate-filings-actions", timeout=20)
    except Exception:
        pass
    rows, report = [], {}
    import calendar
    for y in range(a.start_year, a.end_year + 1):
        for mo in range(1, 13):
            m1 = f"01-{mo:02d}"
            m2 = f"{calendar.monthrange(y, mo)[1]:02d}-{mo:02d}"
            url = (f"https://www.nseindia.com/api/corporates-corporateActions?index=equities"
                   f"&from_date={m1}-{y}&to_date={m2}-{y}")
            raw = net.get(url, tries=4)
            got = 0
            if raw:
                try:
                    data = json.loads(raw)
                    data = data if isinstance(data, list) else data.get("data", [])
                    for d in data:
                        rows.append({k: d.get(k) for k in ("symbol", "series", "subject", "exDate", "recDate", "faceVal")})
                    got = len(data)
                except Exception as e:
                    print("[ca] could not read", y, m1, type(e).__name__, flush=True)
            report[f"{y} {m1}"] = {"rows": got, "status": net.status}
            print("[ca]", y, m1, "rows", got, "status", net.status, flush=True)
            time.sleep(1.2)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "corp_actions.json"), "w") as f:
        json.dump({"report": report, "rows": rows}, f)
    print("[ca] total rows", len(rows), flush=True)


if __name__ == "__main__":
    main()
