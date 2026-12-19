"""Writes the three pages. Each page is one HTML file with today's data placed inside it."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(os.path.dirname(HERE), "templates")
PAGES = {"index.html": "aplus", "scans.html": "scans", "stock.html": "stock", "market.html": "market", "journal.html": "journal", "positional.html": "positional", "invest.html": "invest", "ipos.html": "ipos", "fundamentals.html": "funda", "screener.html": "screener", "confluence.html": "confluence", "study.html": "study", "momentum.html": "momentum", "forward.html": "frozen"}


def _data_for(page, D):
    keep = {"asof", "asof_txt", "n", "note", "built", "built_txt", "read", "reads", "top_secs", "counts", "swing_counts", "verdict", "xmode"}
    if page in ("journal", "funda", "screener", "confluence", "study", "momentum", "frozen"):
        out = {k: D[k] for k in keep}
        if page == "screener":                      # today's sector ranking, for the sector list
            out["secrank"] = [[x.get("name"), x.get("rank"), x.get("was")] for x in (D.get("sectors") or [])]
        return out
    if page == "stock":
        d = {k: D[k] for k in keep}
        d["mode"] = D["ap"]["cycle"].get("mode", "half")
        return d
    if page == "scans":
        d = {k: D[k] for k in keep}
        sc = D.get("sc") or {}
        d["scans"] = sc.get("scans", [])
        P = sc.get("profiles", {})
        want = {r["s"] for x in d["scans"] for r in x["rows"] + x.get("rest", [])}
        cy = D["ap"]["cycle"]
        d["mkt"] = {"mode": cy.get("mode"), "read": cy.get("read"), "p50": cy.get("p50"), "stage": cy.get("stage_txt")}
        d["mini"] = {s: [P[s]["name"], P[s]["close"], P[s]["chg"], P[s]["rs"], P[s]["rsd"], P[s]["from_high"], P[s]["group"], 1 if P[s]["stage2"] else 0]
                     for s in want if s in P}
        return d
    if page == "aplus":
        d = {k: D[k] for k in keep | {"ap", "chart_dates"}}
        want = {s["sym"] for s in D["ap"]["aplus"] + D["ap"]["more"] + D["ap"]["near"]}
        d["charts"] = {k: v for k, v in D["charts"].items() if k in want}
        fl = D.get("flows") or {}
        d["flow_lead"] = {"lead": fl.get("lead"), "say": fl.get("say")} if fl.get("lead") else None   # for the compact size chip (display only)
        return d
    if page == "market":
        keep |= {"lede", "today", "yday", "strip", "hist", "lead", "sectors", "indices", "adv", "dec", "flows", "ipos", "ghl"}
        d = {k: D[k] for k in keep}
        d["nswing"], d["ncook"], d["nipo"], d["ntop"] = len(D["swing"]), len(D["cooking"]), len(D["ipos"]), len(D["top10"])
        d["nipo_setups"] = sum(1 for x in D["ipos"] if set(x["tags"]) & {"ipo_break", "ipo_try", "ipo_base", "ipo_first"})
        d["size"] = ((D.get("ap") or {}).get("cycle") or {}).get("size") or []      # 3M index returns, shown next to money flow (display only)
        return d
    if page == "swing":
        keep |= {"swing", "stage2", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["swing"]} | {s["sym"] for s in D["stage2"][:40]}
    elif page == "top10":
        keep |= {"top10", "top10_pool", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["top10"]}
    elif page == "positional":
        d = {k: D[k] for k in keep | {"positional", "weeks"}}
        d["charts_w"] = D["charts_w"]
        return d
    elif page == "invest":
        d = {k: D[k] for k in keep | {"invest", "months"}}
        d["charts_m"] = D["charts_m"]
        return d
    elif page == "patterns":
        keep |= {"patterns", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["patterns"]}
    elif page == "ipos":
        keep |= {"ipos", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["ipos"]}
    else:
        keep |= {"cooking", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["cooking"]}
    d["charts"] = {k: v for k, v in D["charts"].items() if k in want}
    return d


def write_data(D, out):
    """Search index, stock profiles and price bars, fetched by the pages when needed."""
    sc = D.get("sc") or {}
    dd = os.path.join(out, "data")
    os.makedirs(dd, exist_ok=True)
    idx = {"asof": D["asof"], "stocks": sc.get("index", []),
           "scans": [{"id": x["id"], "name": x["name"], "cat": x["cat"], "n": len(x["rows"]), "core": bool(x.get("core")), "m": bool(x.get("merged")),
                      "st": {r["s"]: r["st"] for r in x["rows"] if r.get("st")} or None,
                      "stn": {g["k"]: g["name"] for g in x.get("stages") or []} or None} for x in sc.get("scans", [])]}
    if sc.get("calib") is not None:
        with open(os.path.join(dd, "patti_calib.json"), "w", encoding="utf-8") as f:
            json.dump(sc["calib"], f, indent=1, default=_num)
    for name, obj in (("index.json", idx), ("stocks.json", sc.get("profiles", {})), ("bars.json", sc.get("bars", {})), ("bars_long.json", sc.get("bars_long", {}))):
        with open(os.path.join(dd, name), "w", encoding="utf-8") as f:
            json.dump(_clean(obj), f, separators=(",", ":"), ensure_ascii=False, default=_num)


def _clean(x):
    """NaN / infinity are not valid JSON and would stop a whole page from loading: make them empty."""
    if isinstance(x, float):
        return None if x != x or x in (float("inf"), float("-inf")) else x
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        try:
            return _clean(x.item())
        except Exception:
            return x
    return x


TITLES = {"aplus": "Today's A+ Setups", "scans": "Scans", "stock": "Stock details", "market": "Market & sectors", "journal": "Trade journal",
          "positional": "Positional setups (weekly)", "invest": "Investment setups (monthly)", "ipos": "New IPOs", "funda": "Fundamentals & news", "screener": "Screener", "confluence": "Confluence map", "study": "Chart study", "momentum": "Momentum tracker",
          "frozen": "Frozen System (forward test)", "backtest": "Backtest"}
# old pages now covered by the Scans page: a tiny page that sends old links/bookmarks to the right place
REDIRECTS = {"top10.html": "scans.html#most", "swing.html": "scans.html", "cooking.html": "scans.html#cook_coc",
             "patterns.html": "scans.html#guide", "backtest.html": "index.html"}


def write_redirects(out):
    for old, new in REDIRECTS.items():
        with open(os.path.join(out, old), "w", encoding="utf-8") as f:
            f.write(f'<!DOCTYPE html><meta charset="utf-8"><title>Moved</title><meta http-equiv="refresh" content="0; url={new}">'
                    f'<link rel="canonical" href="{new}"><p>This page has moved: <a href="{new}">open it here</a>.</p>')


def write_all(D, out):
    os.makedirs(out, exist_ok=True)
    write_redirects(out)
    write_data(D, out)
    shell = open(os.path.join(TPL, "shell.html"), encoding="utf-8").read()
    common_js = open(os.path.join(TPL, "common.js"), encoding="utf-8").read()
    for fname, page in PAGES.items():
        body = open(os.path.join(TPL, page + ".html"), encoding="utf-8").read()
        js = open(os.path.join(TPL, page + ".js"), encoding="utf-8").read()
        data = json.dumps(_clean(_data_for(page, D)), separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=_num).replace("</", "<\\/")
        html = (shell.replace("{{PAGE}}", page).replace("{{TITLE}}", TITLES.get(page, "Castle Black Trading")).replace("{{BODY}}", body).replace("{{DATA}}", data)
                .replace("{{COMMON_JS}}", common_js).replace("{{PAGE_JS}}", js))
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            f.write(html)


def _num(x):
    try:
        import numpy as np
        if isinstance(x, np.generic):
            return x.item()
    except Exception:
        pass
    return str(x)


def write_page(fname, page, data, out):
    """Write one page from data prepared elsewhere (used by the backtest)."""
    shell = open(os.path.join(TPL, "shell.html"), encoding="utf-8").read()
    common_js = open(os.path.join(TPL, "common.js"), encoding="utf-8").read()
    body = open(os.path.join(TPL, page + ".html"), encoding="utf-8").read()
    js = open(os.path.join(TPL, page + ".js"), encoding="utf-8").read()
    blob = json.dumps(_clean(data), separators=(",", ":"), ensure_ascii=False, default=_num).replace("</", "<\\/")
    html = (shell.replace("{{PAGE}}", page).replace("{{TITLE}}", TITLES.get(page, "Castle Black Trading")).replace("{{BODY}}", body).replace("{{DATA}}", blob)
            .replace("{{COMMON_JS}}", common_js).replace("{{PAGE_JS}}", js))
    with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
        f.write(html)
