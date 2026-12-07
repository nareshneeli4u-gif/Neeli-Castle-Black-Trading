"""Writes the three pages. Each page is one HTML file with today's data placed inside it."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(os.path.dirname(HERE), "templates")
PAGES = {"index.html": "aplus", "market.html": "market", "journal.html": "journal", "top10.html": "top10", "patterns.html": "patterns", "positional.html": "positional", "invest.html": "invest", "swing.html": "swing", "cooking.html": "cooking", "ipos.html": "ipos"}


def _data_for(page, D):
    keep = {"asof", "asof_txt", "n", "note", "built", "built_txt", "read", "reads", "top_secs", "counts", "swing_counts", "verdict"}
    if page == "journal":
        return {k: D[k] for k in keep}
    if page == "aplus":
        d = {k: D[k] for k in keep | {"ap", "chart_dates"}}
        want = {s["sym"] for s in D["ap"]["aplus"] + D["ap"]["more"] + D["ap"]["near"]}
        d["charts"] = {k: v for k, v in D["charts"].items() if k in want}
        return d
    if page == "market":
        keep |= {"lede", "today", "yday", "strip", "hist", "lead", "sectors", "indices", "adv", "dec"}
        d = {k: D[k] for k in keep}
        d["nswing"], d["ncook"], d["nipo"], d["ntop"] = len(D["swing"]), len(D["cooking"]), len(D["ipos"]), len(D["top10"])
        d["nipo_setups"] = sum(1 for x in D["ipos"] if set(x["tags"]) & {"ipo_break", "ipo_base", "ipo_first"})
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


def write_all(D, out):
    os.makedirs(out, exist_ok=True)
    shell = open(os.path.join(TPL, "shell.html"), encoding="utf-8").read()
    common_js = open(os.path.join(TPL, "common.js"), encoding="utf-8").read()
    for fname, page in PAGES.items():
        body = open(os.path.join(TPL, page + ".html"), encoding="utf-8").read()
        js = open(os.path.join(TPL, page + ".js"), encoding="utf-8").read()
        data = json.dumps(_data_for(page, D), separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
        html = (shell.replace("{{PAGE}}", page).replace("{{BODY}}", body).replace("{{DATA}}", data)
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
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=_num).replace("</", "<\\/")
    html = (shell.replace("{{PAGE}}", page).replace("{{BODY}}", body).replace("{{DATA}}", blob)
            .replace("{{COMMON_JS}}", common_js).replace("{{PAGE_JS}}", js))
    with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
        f.write(html)
