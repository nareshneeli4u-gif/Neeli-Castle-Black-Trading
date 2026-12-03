"""Writes the three pages. Each page is one HTML file with today's data placed inside it."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(os.path.dirname(HERE), "templates")
PAGES = {"index.html": "market", "swing.html": "swing", "cooking.html": "cooking", "ipos.html": "ipos"}


def _data_for(page, D):
    keep = {"asof", "asof_txt", "n", "note", "built", "built_txt", "read", "reads", "top_secs", "counts", "swing_counts", "verdict"}
    if page == "market":
        keep |= {"lede", "today", "yday", "strip", "hist", "lead", "sectors", "indices", "adv", "dec"}
        d = {k: D[k] for k in keep}
        d["nswing"], d["ncook"], d["nipo"] = len(D["swing"]), len(D["cooking"]), len(D["ipos"])
        d["nipo_setups"] = sum(1 for x in D["ipos"] if set(x["tags"]) & {"ipo_break", "ipo_base", "ipo_first"})
        return d
    if page == "swing":
        keep |= {"swing", "stage2", "chart_dates"}
        d = {k: D[k] for k in keep}
        want = {s["sym"] for s in D["swing"]} | {s["sym"] for s in D["stage2"][:40]}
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
