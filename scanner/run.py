"""
The one command the daily job runs:
    python -m scanner.run              download new data, then rebuild the pages in docs/
    python -m scanner.run --offline    rebuild the pages from data already held (no download)
    python -m scanner.run --sample     make fake data in sample_data/ and build the pages from it (for testing)
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

from . import accum, analyze, frozen, momo, regime, confluence, study, fetch, industry, mailer, news, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))



def _status_checks(bhav, idx, data_dir):
    """Is the latest day complete? prices, index file and delivery data for that same date."""
    d = bhav["date"].max()
    last = bhav[bhav["date"] == d]
    has_idx = bool(len(idx)) and (idx["date"] == d).any()
    dcol = last["deliv"] if "deliv" in last.columns else None
    deliv_share = float(dcol.notna().mean()) if dcol is not None and len(last) else 0.0
    return {"asof": str(d)[:10], "prices": int(len(last)), "index": bool(has_idx), "delivery": round(deliv_share, 2),
            "complete": bool(len(last) > 1000 and has_idx and deliv_share >= 0.5)}


def _expected_day(now):
    """The latest trading day whose data should be out by now (weekends skipped; NSE holidays can't be known ahead)."""
    d = now.date()
    if now.hour * 60 + now.minute < 19 * 60 + 30:      # NSE files usually arrive 6-7:30 PM IST
        d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d.isoformat()


def _fail_file(out, name, err, asof):
    """A module that crashed must not leave yesterday's numbers on the site: replace its file with an error note."""
    try:
        os.makedirs(os.path.join(out, "data"), exist_ok=True)
        with open(os.path.join(out, "data", name), "w", encoding="utf-8") as f:
            json.dump({"error": f"{type(err).__name__}: {err}"[:300], "failed": True, "asof": asof}, f)
    except Exception:
        pass

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs"))
    a = ap.parse_args()

    t0 = time.time()
    data_dir = os.path.join(ROOT, "data")
    note = ""
    MODS = {}                                   # module -> "ok" or the error, for status.json and the health email
    if a.sample:
        from . import sample_data
        data_dir = os.path.join(ROOT, "sample_data")
        if not os.path.isdir(os.path.join(data_dir, "bhav")):
            sample_data.make(data_dir)
        if not os.path.exists(os.path.join(data_dir, "industry.csv")):
            sample_data.make_groups(data_dir)
        note = "SAMPLE DATA: made-up prices for testing the layout. Not real stocks."
    elif not a.offline:
        print(fetch.update(data_dir), flush=True)

    bhav, idx, uni = fetch.load(data_dir)
    if bhav.empty:
        sys.exit("No price data yet.")
    if not a.sample and not a.offline:
        try:                                    # NSE's industry classification, a few hundred stocks a night
            last = bhav[bhav["date"] == bhav["date"].max()]
            print("[industry]", industry.update(data_dir, last), flush=True)
        except Exception as e:                  # never let this stop the website update
            print("[industry] skipped:", type(e).__name__, e, flush=True)
    try:
        import shutil
        lg = os.path.join(data_dir, "industry_log.json")
        if os.path.exists(lg):
            os.makedirs(a.out, exist_ok=True)
            shutil.copy(lg, os.path.join(a.out, "industry_log.json"))
    except Exception:
        pass
    rgd = None
    try:                                        # market exposure ladder first: A+ sizes from it
        rgd = regime.build(bhav, {}, a.out)
        from . import aplus as _ap
        _ap.REGIME_LEVEL = rgd["level"]
        print(f"[regime] {rgd['label']} ({rgd['level']}%), {rgd['run']} sessions in a row", flush=True)
        MODS["regime"] = "ok"
    except Exception as e:
        print("[regime] skipped:", type(e).__name__, e, flush=True)
        MODS["regime"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "regime.json", e, str(bhav["date"].max())[:10])
    fno_set = fetch.load_fno(data_dir)
    bands = fetch.load_bands(data_dir)
    D = analyze.analyze(bhav, idx, uni, industry.load(data_dir), industry.load_themes(data_dir), fetch.load_size(data_dir),
                        bands, fno_set)
    D["locked_dropped"] = analyze.drop_locked(D, {x["sym"] for x in D.get("circuit") or []})
    try:                                        # price bands for the badges on every page
        os.makedirs(os.path.join(a.out, "data"), exist_ok=True)
        with open(os.path.join(a.out, "data", "bands.json"), "w", encoding="utf-8") as f:
            json.dump({"asof": D["asof"], "ok": bool(D.get("bands_ok")), "b": D.get("bands") or {},
                       "lock": {x["sym"]: [x["side"], x["band"], x["chg"]] for x in D.get("circuit") or []}}, f, separators=(",", ":"))
    except Exception as e:
        print("[bands] file skipped:", type(e).__name__, e, flush=True)
    print(f"[bands] {'band list loaded' if D.get('bands_ok') else 'NO band list'}; {len(D.get('circuit') or [])} stocks locked at a circuit, "
          f"{D['locked_dropped']} list entries removed; {len(D.get('bands') or {})} liquid stocks with a band under 20% or a surveillance note", flush=True)
    if rgd:                                     # final exposure = smaller of classic condition and tested odds
        cl = {"cash": 0, "half": 50, "full": 100}.get((D.get("verdict") or {}).get("now"), 50)
        rgd = regime.finalize(rgd, cl, (D.get("read") or ""), a.out)
        D["regime"] = {"level": rgd["final"], "label": rgd["final_label"], "why": rgd["final_why"], "rule": rgd["final_rule"], "run": rgd["run"]}
    D["note"] = note
    D["xmode"] = ((D.get("ap") or {}).get("cycle") or {}).get("mode", "half")   # final exposure mode for sizing on every page
    try:                                        # extra facts for the Screener: F&O, series (EQ / BE), recent IPO
        prof = (D.get("sc") or {}).get("profiles") or {}
        fno = fetch.load_fno(data_dir)
        last = bhav[bhav["date"] == bhav["date"].max()]
        ser = dict(zip(last["symbol"], last["series"]))
        ipo = {x["sym"]: x.get("days") for x in (D.get("ipos") or []) if isinstance(x, dict) and x.get("sym")}
        for s_, p_ in prof.items():
            p_["fno"] = s_ in fno if fno else None
            p_["ser"] = ser.get(s_)
            p_["ipo"] = ipo.get(s_)
        print(f"[screener] F&O list {len(fno)} stocks, {len(ipo)} recent IPOs", flush=True)
    except Exception as e:
        print("[screener] extras skipped:", type(e).__name__, e, flush=True)
    try:                                        # chart ids for the Zerodha and Dhan links
        import shutil
        bp = os.path.join(data_dir, "broker_ids.json")
        if os.path.exists(bp):
            os.makedirs(os.path.join(a.out, "data"), exist_ok=True)
            shutil.copy(bp, os.path.join(a.out, "data", "ids.json"))
    except Exception:
        pass
    fj = None
    try:                                        # Fundamentals tab: today's news and filings, sorted good / bad / neutral
        names = dict(zip(uni["symbol"], uni["company"])) if len(uni) else {}
        if a.sample:
            store = news.sample(names)
        elif a.offline:
            store = news.reread(news.load_store(data_dir), names)     # today's tagging rules on the stored items
        else:
            store = news.collect(data_dir, os.path.join(ROOT, "config"), names)
        os.makedirs(os.path.join(a.out, "data"), exist_ok=True)
        fj = news.build(store)
        fj["investors"] = [[d["name"], d["grp"]] for d in news.load_investors(os.path.join(ROOT, "config"))]
        with open(os.path.join(a.out, "data", "news.json"), "w", encoding="utf-8") as f:
            json.dump(fj, f, ensure_ascii=False, separators=(",", ":"))
        print(f"[news] {len(fj['items'])} items shown, {fj['routine']} routine filings hidden", flush=True)
        MODS["news"] = "ok"
    except Exception as e:                      # news must never stop the website update
        print("[news] skipped:", type(e).__name__, e, flush=True)
        MODS["news"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "news.json", e, str(bhav["date"].max())[:10])
    try:                                        # Confluence map: names that appear in several lists at once
        cf = confluence.build(D, fj, a.out)
        print(f"[confluence] {len(cf['conf'])} confirmed, {len(cf['near'])} one list away", flush=True)
        MODS["confluence"] = "ok"
    except Exception as e:
        print("[confluence] skipped:", type(e).__name__, e, flush=True)
        MODS["confluence"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "confluence.json", e, str(bhav["date"].max())[:10])
    try:                                        # accumulation footprints + operator warnings
        ad = accum.build(bhav, D, a.out)
        print(f"[accum] {ad['passed']} passed the gate, {ad['n_conf']} confirmed, {len(ad['flags'])} operator warnings", flush=True)
        MODS["accum"] = "ok"
    except Exception as e:
        print("[accum] skipped:", type(e).__name__, e, flush=True)
        MODS["accum"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "accum.json", e, str(bhav["date"].max())[:10])
    try:                                        # momentum tracker: runs from detection, refuses-to-fall
        md = momo.build(bhav, D, a.out, fj)
        print(f"[momo] {md['live']} live runs, {len(md['early'])} new, {len(md['resil'])} refuse to fall", flush=True)
        MODS["momo"] = "ok"
    except Exception as e:
        print("[momo] skipped:", type(e).__name__, e, flush=True)
        MODS["momo"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "momo.json", e, str(bhav["date"].max())[:10])
    try:                                        # Chart study: good-looking shapes in any stock, for learning
        sd = study.build(bhav, D, a.out)
        print(f"[study] {len(sd['cards'])} charts today, history {sd['hist_from']} to {sd['hist_to']}, {sd['seconds']}s", flush=True)
        MODS["study"] = "ok"
    except Exception as e:
        print("[study] skipped:", type(e).__name__, e, flush=True)
        MODS["study"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "study.json", e, str(bhav["date"].max())[:10])
    try:                                        # Frozen System forward test: tonight's signals + the paper account
        fz = frozen.build(bhav, D, a.out, bands, fno_set, analyze.is_etf, analyze.build_panels)
        print(f"[frozen] switch {'ON' if fz['switch']['on'] else 'OFF'}, {len(fz['tonight'])} signals tonight, {len(fz['open'])} open, "
              f"{len(fz['closed'])} closed, paper equity ₹{fz['account']['equity']:,}", flush=True)
        MODS["frozen"] = "ok"
    except Exception as e:
        import traceback
        traceback.print_exc()
        MODS["frozen"] = f"{type(e).__name__}: {e}"[:200]
        _fail_file(a.out, "frozen.json", e, str(bhav["date"].max())[:10])
    D["built"] = dt.datetime.now(fetch.IST).strftime("%Y-%m-%dT%H:%M")
    D["built_txt"] = dt.datetime.now(fetch.IST).strftime("%d %b %Y, %I:%M %p")
    render.write_all(D, a.out)
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump({"asof": D["asof"], "stocks": D["n"], "swing": len(D["swing"]), "cooking": len(D["cooking"]),
                   "stage2": D["counts"]["stage2"], "classified": D["ap"].get("n_classified", 0),
                   "industries": len(D["ap"]["levels"]["industry"]), "themes": len(D["ap"]["levels"]["theme"]), "seconds": round(time.time() - t0, 1)}, f)
    ST = _status_checks(bhav, idx, data_dir)
    now = dt.datetime.now(fetch.IST)
    ST.update({"built": now.strftime("%Y-%m-%dT%H:%M"), "expected": _expected_day(now), "modules": MODS,
               "blocked": bool(fetch.LAST.get("blocked")), "failed_days": int(fetch.LAST.get("failed", 0)),
               "halted": len(D.get("halted") or []), "circuit": len(D.get("circuit") or []),
               "bands": bool(D.get("bands_ok")), "holiday_copies": fetch.LAST.get("copies", [])})
    ST["stale"] = ST["asof"] < ST["expected"]
    ST["problems"] = ([f"Data is from {ST['asof']}, the latest trading day should be {ST['expected']} (NSE late, blocked, or a market holiday)"] if ST["stale"] else []) \
        + (["NSE refused downloads during this run"] if ST["blocked"] else []) \
        + ([f"Index file for {ST['asof']} not published yet: index moves may be a day old"] if not ST["index"] else []) \
        + ([f"Delivery data missing for {ST['asof']} ({int(ST['delivery'] * 100)}% of stocks): delivery-based signals are off"] if ST["delivery"] < 0.5 else []) \
        + [f"{k} failed: {v}" for k, v in MODS.items() if v != "ok"]
    os.makedirs(os.path.join(a.out, "data"), exist_ok=True)
    with open(os.path.join(a.out, "data", "status.json"), "w", encoding="utf-8") as f:
        json.dump(ST, f, ensure_ascii=False, separators=(",", ":"))
    print("[status]", "complete" if ST["complete"] and not ST["problems"] else "PROBLEMS: " + " | ".join(ST["problems"]), flush=True)
    D["status"] = ST
    try:
        print("[health]", mailer.maybe_send_health(ST, data_dir), flush=True)
    except Exception as e:
        print("[health] could not send:", type(e).__name__, e, flush=True)
    try:
        print("[mail]", mailer.maybe_send(D, data_dir), flush=True)
    except Exception as e:  # an email problem must never stop the website update
        print("[mail] could not send:", type(e).__name__, e, flush=True)
    print(f"built pages for {D['asof']}: {D['n']} stocks, {len(D['swing'])} swing setups, {len(D['cooking'])} early setups "
          f"in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
