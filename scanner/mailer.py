"""
Sends the evening summary email after the pages are built.

It only runs when these three secrets are set in GitHub (Settings → Secrets and variables → Actions):
  MAIL_USER   your Gmail address, used to send
  MAIL_PASS   a Gmail App Password (16 letters), not your normal password
  MAIL_TO     where to send it (can be the same Gmail, or several addresses separated by commas)

It sends once per trading day: data/last_mailed.txt remembers the last date mailed,
so the 10 PM retry does not send a second copy.
"""
import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

VERDICT = {"cash": ("Cash", "#f6c9c1", "Weak market. Most breakouts fail now. Stay mostly in cash and keep building your watchlist."),
           "half": ("Half size", "#f5d488", "Mixed market. Half size, only the cleanest setups in the top sectors, book profits quicker."),
           "full": ("Full size", "#b9e6c9", "Strong market. Normal size on the best setups, let winners run.")}
KIND = {"breakout": "Breakout", "ready": "Near pivot", "pullback": "Pullback"}
TAGS = {"tight": "Base tightening", "coc": "Change of character", "rslead": "RS line leading", "ppv": "Pocket pivots",
        "dry": "Dry-up on support", "nr7": "Coiling", "ipo_break": "New high since listing", "ipo_try": "Breakout attempt", "ipo_base": "Tight near listing high",
        "ipo_first": "Building first base", "ipo_above": "Above listing price"}
e = lambda t: html.escape(str(t if t is not None else ""))


def site_url():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return ""


def money(x):
    return "–" if x is None else f"₹{x:,.2f}"


def pct(x):
    return "–" if x is None else f"{x:+.1f}%"


def build(D, url=""):
    v = D.get("verdict", {}).get("now", "half")
    rg = D.get("regime")
    if rg:                                   # the tested exposure ladder decides the headline
        v = {100: "full", 50: "half"}.get(rg.get("level"), "cash")
    vname, vcol, vtext = VERDICT.get(v, VERDICT["half"])
    if rg:
        vname = f"{rg['label']} ({rg['level']}%)"
        vtext = f"{rg['why']} Profit booking: {rg['rule']}"
    td = "padding:5px 6px;border-bottom:1px solid #e3ddd0;font-size:13px;"
    tr = td + "text-align:right;white-space:nowrap;"
    th = "padding:5px 6px;border-bottom:1px solid #18181b;font-size:11px;color:#5c5c63;text-align:left;"
    thr = th + "text-align:right;"
    h2 = "font:800 17px Arial,sans-serif;margin:24px 0 6px;text-transform:uppercase;border-top:2px solid #18181b;padding-top:10px"
    small = "color:#5c5c63;font-size:12px"
    tv = lambda s: f"https://www.tradingview.com/chart/?symbol=NSE:{s.replace('-', '_').replace('&', '_')}"
    link = lambda s: f'<a href="{tv(s)}" style="color:#18181b;font-weight:700">{e(s)}</a>'
    col = lambda x: "#12784f" if (x or 0) > 0 else "#b8322a" if (x or 0) < 0 else "#18181b"
    pc = lambda x: f"<span style='color:{col(x)}'>{pct(x)}</span>"
    table = lambda heads, rows: (f"<table cellspacing='0' style='width:100%;border-collapse:collapse'><tr>{heads}</tr>{rows}</table>")
    T, Y = D.get("today", {}), D.get("yday", {})

    # market snapshot
    strip = " · ".join(f"{e(x['name'])} {pc(x['chg'])}" for x in D.get("strip", []))
    hl = "".join(f"<tr><td style='{td}'><b>{k}</b></td><td style='{tr}'>{hh}</td><td style='{tr}'>{ll}</td><td style='{tr}'>{pc(None) if hh is None else ('+' if hh - ll > 0 else '') + str(hh - ll)}</td></tr>"
                 for k, hh, ll in (("1 month", T.get("h1"), T.get("l1")), ("6 months", T.get("h6"), T.get("l6")), ("52 weeks", T.get("h52"), T.get("l52"))) if hh is not None)
    snap = (f"<p style='margin:6px 0'><b>{'–' if T.get('p50') is None else format(T['p50'], '.0f')}%</b> of stocks above their 50-day average · <b>{D.get('counts', {}).get('stage2', 0)}</b> in Stage 2 · "
            f"Up <b>{D.get('adv', '–')}</b> / Down <b>{D.get('dec', '–')}</b></p><p style='margin:6px 0'>{strip}</p>"
            + table(f"<th style='{th}'>New highs vs lows</th><th style='{thr}'>Highs</th><th style='{thr}'>Lows</th><th style='{thr}'>Net</th>", hl))

    # Top 10
    t10 = D.get("top10", [])
    t10_html = table(
        f"<th style='{th}'>#</th><th style='{th}'>Stock</th><th style='{th}'>Setup</th><th style='{thr}'>Checks</th><th style='{thr}'>Buy above</th>"
        f"<th style='{thr}'>Stop</th><th style='{thr}'>Risk</th><th style='{thr}'>Target 2R</th><th style='{thr}'>Score</th>",
        "".join(f"<tr><td style='{td}font-weight:700'>{i + 1}</td><td style='{td}'>{link(x['sym'])} <span style='{small}'>RS {x.get('rs') or '–'}</span><br><span style='{small}'>{e(x['sector'])}</span></td>"
                f"<td style='{td}'>{'Broke out today' if x['kind'] == 'breakout' else 'Ready at pivot'}</td><td style='{tr}'>{x['met']}/6</td>"
                f"<td style='{tr}font-weight:700'>{money(x['plan']['entry'])}</td><td style='{tr}color:#b8322a'>{money(x['plan']['stop'])}</td>"
                f"<td style='{tr}'>{x['plan']['risk']}%</td><td style='{tr}'>{money(x['plan']['t2'])}</td><td style='{tr}font-weight:700'>{x['beauty']}</td></tr>"
                for i, x in enumerate(t10))) if t10 else "<p>No stock passes all the entry rules today.</p>"

    # chart patterns
    PNAME = {"launch_rest": "Launch, Rest, Release", "launch_coil": "Launch + coil (PARAS type)", "falling_channel": "Falling channel breakout", "retest": "Breakout + retest",
             "retest_ema": "Breakout + retest at 50 EMA", "rectangle": "Rectangle breakout"}
    pt = D.get("patterns", [])
    def prow(x):
        return (f"<tr><td style='{td}'>{link(x['sym'])}<br><span style='{small}'>{e(x['sector'])}</span></td><td style='{td}'>{PNAME.get(x['p'], x['p'])}"
                f"<br><span style='{small}'>{e(x['note'])}</span></td><td style='{tr}font-weight:700'>{money(x['plan']['entry'])}</td>"
                f"<td style='{tr}color:#b8322a'>{money(x['plan']['stop'])}</td><td style='{tr}'>{money(x['plan']['target'])}</td></tr>")
    phead = (f"<th style='{th}'>Stock</th><th style='{th}'>Pattern</th><th style='{thr}'>Trigger</th><th style='{thr}'>Stop</th><th style='{thr}'>Target</th>")
    pc_ = [x for x in pt if not x["early"]]
    pe_ = sorted([x for x in pt if x["early"]], key=lambda x: (x["p"] != "launch_coil", -x["score"]))[:15]
    pat_html = (f"<p style='margin:10px 0 4px;font-weight:700'>Confirmed today ({len(pc_)})</p>" + (table(phead, "".join(prow(x) for x in pc_)) if pc_ else "<p>None today.</p>")
                + f"<p style='margin:14px 0 4px;font-weight:700'>Early, cooking (best {len(pe_)})</p>" + (table(phead, "".join(prow(x) for x in pe_)) if pe_ else "<p>None today.</p>"))

    # positional (weekly) and investment (monthly)
    PTN = {"wbreak": "Weekly breakout", "wtight": "Tight weekly base", "w3t": "3 weeks tight", "w10": "Pullback to 10-week line", "wib": "Weekly inside bar"}
    ITN = {"mbreak": "Multi-year breakout", "mbase": "Long base near the high", "mcomp": "Steady compounder", "m10": "Resting on 10-month line"}
    pos = D.get("positional", [])[:15]
    pos_html = table(f"<th style='{th}'>Stock</th><th style='{th}'>Weekly setup</th><th style='{thr}'>Buy above</th><th style='{thr}'>Stop</th><th style='{thr}'>Risk</th><th style='{thr}'>RS</th>",
                     "".join(f"<tr><td style='{td}'>{link(x['sym'])}<br><span style='{small}'>{e(x['sector'])}</span></td><td style='{td}'>{', '.join(PTN.get(t, t) for t in x['tags'])}</td>"
                             f"<td style='{tr}font-weight:700'>{money(x['plan']['entry'])}</td><td style='{tr}color:#b8322a'>{money(x['plan']['stop'])}</td>"
                             f"<td style='{tr}'>{x['plan']['risk']}%</td><td style='{tr}'>{x['rs']}</td></tr>" for x in pos)) if pos else "<p>None today.</p>"
    inv = D.get("invest", [])[:15]
    inv_html = table(f"<th style='{th}'>Stock</th><th style='{th}'>Monthly picture</th><th style='{thr}'>Buy zone</th><th style='{thr}'>Review below</th><th style='{thr}'>Yearly growth</th>",
                     "".join(f"<tr><td style='{td}'>{link(x['sym'])}<br><span style='{small}'>{e(x['sector'])}</span></td><td style='{td}'>{', '.join(ITN.get(t, t) for t in x['tags'])}</td>"
                             f"<td style='{tr}'>{money(x['zone'][0])} – {money(x['zone'][1])}</td><td style='{tr}color:#b8322a'>{money(x['exit'])}</td>"
                             f"<td style='{tr}'>{pct(x['cagr'])}</td></tr>" for x in inv)) if inv else "<p>None yet (needs about 2 years of data, which builds up over the first runs).</p>"

    # swing setups, all of them, grouped by kind
    sw = D.get("swing", [])
    sw_html = ""
    for k, kname in KIND.items():
        allrows = [x for x in sw if x["kind"] == k]
        rows = sorted(allrows, key=lambda x: -x["score"])[:12]
        if not rows:
            continue
        body = "".join(
            f"<tr><td style='{td}'>{link(x['sym'])}<br><span style='{small}'>{e(x['sector'])}{' · Top 7' if x['top'] else ''}</span></td>"
            f"<td style='{tr}'>{money(x['close'])}<br><span style='font-size:12px'>{pc(x['chg'])}</span></td>"
            f"<td style='{tr}font-weight:700'>{money(x['plan']['entry'])}</td><td style='{tr}color:#b8322a'>{money(x['plan']['stop'])}</td>"
            f"<td style='{tr}'>{x['plan']['risk']}%{' ⚠' if x['plan']['wide'] else ''}</td><td style='{tr}'>{money(x['plan']['t2'])}</td>"
            f"<td style='{tr}'>{x.get('rs') or '–'}</td><td style='{tr}'>{x['rng10']}%</td><td style='{tr}font-weight:700'>{x['score']}</td></tr>" for x in rows)
        sw_html += (f"<p style='margin:14px 0 4px;font-weight:700'>{kname} ({len(allrows)}{', best 12 shown' if len(allrows) > 12 else ''})</p>" + table(
            f"<th style='{th}'>Stock</th><th style='{thr}'>Close</th><th style='{thr}'>Buy above</th><th style='{thr}'>Stop</th><th style='{thr}'>Risk</th>"
            f"<th style='{thr}'>Target 2R</th><th style='{thr}'>RS</th><th style='{thr}'>10d range</th><th style='{thr}'>Score</th>", body))
    sw_html = sw_html or "<p>No swing setups today. On weak days that is a signal too.</p>"

    # sectors
    lead = "".join(f"<li style='margin:4px 0'><b>{e(x['name'])}</b> <span style='{small}'>score {x['score']} · 1W {pct(x['r5'])} · 1M {pct(x['r21'])} · 3M {pct(x['r63'])} · "
                   f"{x['st2']:.0f}% in Stage 2 · {x['setups']} setups</span><br><span style='font-size:12px'>Leaders: "
                   + ", ".join(f"{link(t['sym'])} (RS {t['rs']})" for t in x["stocks"]) + "</span></li>" for x in D.get("lead", []))
    mv = lambda r, w: "New" if w is None else "" if w == r else (f"▲{w - r}" if w > r else f"▼{r - w}")
    secs = "".join(f"<tr><td style='{td}'>{x['rank']}</td><td style='{td}'><b>{e(x['name'])}</b> <span style='{small}'>{mv(x['rank'], x['was'])}</span></td>"
                   f"<td style='{tr}font-weight:700'>{x['score']}</td><td style='{tr}'>{x['st2']:.0f}%</td><td style='{tr}'>{pc(x['r1'])}</td><td style='{tr}'>{pc(x['r5'])}</td>"
                   f"<td style='{tr}'>{pc(x['r21'])}</td><td style='{tr}'>{pc(x['r63'])}</td></tr>" for x in D.get("sectors", []))
    secs = table(f"<th style='{th}'>#</th><th style='{th}'>Sector</th><th style='{thr}'>Score</th><th style='{thr}'>Stage 2</th><th style='{thr}'>1D</th>"
                 f"<th style='{thr}'>1W</th><th style='{thr}'>1M</th><th style='{thr}'>3M</th>", secs)

    # cooking, all
    cook = "".join(f"<tr><td style='{td}'>{link(c['sym'])}<br><span style='{small}'>{e(c['sector'])}</span></td><td style='{td}'>{', '.join(TAGS.get(t, t) for t in c['tags'])}"
                   f"<br><span style='{small}'>{e(c['watch'])}{(' (%.1f%% away)' % c['below']) if (c.get('below') or 0) > 0 else ''}</span></td>"
                   f"<td style='{tr}'>{c.get('rs') or '–'}</td><td style='{tr}'>{c['score']}</td></tr>" for c in D.get("cooking", [])[:25])
    cook = table(f"<th style='{th}'>Stock</th><th style='{th}'>Signs and what to wait for</th><th style='{thr}'>RS</th><th style='{thr}'>Score</th>", cook) if cook else "<p>None today.</p>"

    # IPOs
    ip = D.get("ipos", [])
    ipo = "".join(f"<tr><td style='{td}'>{link(d['sym'])}<br><span style='{small}'>listed {e(d['listed'])} · {e(d['sector'])}</span></td>"
                  f"<td style='{td}'>{', '.join(TAGS.get(t, t) for t in d['tags']) or '–'}</td><td style='{tr}'>{money(d['close'])}</td><td style='{tr}'>{pc(d['since'])}</td>"
                  f"<td style='{tr}'>{money(d['hi_since'])}</td><td style='{tr}'>{'at high' if (d['below_hi'] or 0) <= 0 else '%.1f%%' % d['below_hi']}</td></tr>"
                  for d in ip if d["tags"])
    ipo = table(f"<th style='{th}'>Stock</th><th style='{th}'>Sign</th><th style='{thr}'>Close</th><th style='{thr}'>Since listing</th>"
                f"<th style='{thr}'>Breakout level</th><th style='{thr}'>Away</th>", ipo) if ipo else "<p>No recent listing is in a setup today.</p>"

    # Stage 2 leaders (top 40 here, all in the attachment)
    st = D.get("stage2", [])
    st2 = "".join(f"<tr><td style='{td}'>{link(r['sym'])}<br><span style='{small}'>{e(r['sector'])}</span></td><td style='{tr}'>{r.get('rs') or '–'}</td>"
                  f"<td style='{tr}'>{pc(r['r21'])}</td><td style='{tr}'>{pct(r['from_high'])}</td><td style='{tr}'>{'above' if (r['below'] or 0) <= 0 else '%.1f%%' % r['below']}</td>"
                  f"<td style='{tr}'>{r['rng10']}%</td><td style='{tr}'>{r['score']}</td></tr>" for r in st[:25])
    st2 = table(f"<th style='{th}'>Stock</th><th style='{thr}'>RS</th><th style='{thr}'>1M</th><th style='{thr}'>From high</th><th style='{thr}'>To pivot</th>"
                f"<th style='{thr}'>10d range</th><th style='{thr}'>Score</th>", st2)

    # NSE sector indices (top 15)
    ix = "".join(f"<tr><td style='{td}'>{e(x['name'])}</td><td style='{tr}'>{x['score']}</td><td style='{tr}'>{pc(x['r1'])}</td><td style='{tr}'>{pc(x['r5'])}</td>"
                 f"<td style='{tr}'>{pc(x['r21'])}</td><td style='{tr}'>{pc(x['r63'])}</td></tr>" for x in D.get("indices", [])[:15])
    ix = table(f"<th style='{th}'>Index</th><th style='{thr}'>Score</th><th style='{thr}'>1D</th><th style='{thr}'>1W</th><th style='{thr}'>1M</th><th style='{thr}'>3M</th>", ix) if ix else ""

    btn = (f"<p style='margin:16px 0'><a href='{e(url)}' style='background:#fff0b5;color:#18181b;border:1px solid #18181b;border-radius:10px;"
           f"padding:9px 14px;font-weight:700;text-decoration:none'>Open the dashboard with charts</a></p>") if url else ""
    nav = " · ".join(f"<a href='#{a}' style='color:#18181b'>{t}</a>" for a, t in (("t10", "Top 10"), ("sw", "Swing setups"), ("pt", "Patterns"), ("po", "Positional"), ("iv", "Investment"), ("ld", "Leading sectors"), ("ck", "Cooking"), ("ip", "New IPOs"),
                                                                                    ("s2", "Stage 2 leaders"), ("sc", "All sectors"), ("ix", "NSE indices")))
    body = f"""<div style="max-width:760px;margin:0 auto;font:14px/1.5 Arial,sans-serif;color:#18181b;background:#fffdf8;padding:14px">
<p style="font:900 24px Arial,sans-serif;margin:0">MY SECTOR DESK <span style="background:#fff0b5;padding:0 6px;border:1px solid #18181b">INDIA</span></p>
<p style="{small};margin:4px 0 12px">NSE closing data of {e(D.get('asof_txt'))} · {D.get('n', 0):,} stocks scanned</p>
<div style="background:{vcol};border:1px solid #18181b;border-radius:12px;padding:10px 14px">
<b style="font-size:19px">Should you trade tomorrow? {vname}</b><br>{vtext}</div>
<p style="margin:12px 0 4px"><b>Market mood: {e(dict(D.get('reads', [])).get(D.get('read'), D.get('read')))}.</b> {e(D.get('lede'))}</p>
{snap}{btn}<p style="font-size:13px">Jump to: {nav}</p>
<p id="t10" style="{h2}">★ Top 10 breakout setups</p>
<p style="{small}">The most complete setups in the whole market, checked against: leading sector, Stage 2, linear price structure, tight contraction near the pivot, volume near key levels, above the 10/21/50-day EMAs. At most 2 per sector.</p>{t10_html}
<p id="sw" style="{h2}">Swing setups for the next session ({len(sw)})</p>
<p style="{small}">Breakout = cleared its 40-day high on volume: buy on follow-through above today's high. Near pivot = tight just under its high: buy only if price crosses the pivot. Pullback = strong stock resting on its 10/21/50 EMA: buy above today's high. ⚠ = wide stop, use a smaller size.</p>
{sw_html}
<p id="pt" style="{h2}">Chart patterns</p><p style="{small}">Your patterns: Launch-Rest-Release, falling channel breakout, horizontal breakout + retest (also at the 50 EMA), rectangle breakout, and the PARAS-type launch + coil. Open the Patterns page to see the lines drawn on each chart.</p>{pat_html}
<p id="po" style="{h2}">Positional: weeks to months (weekly candles)</p>{pos_html}
<p id="iv" style="{h2}">Investment: months to years (monthly candles)</p><p style="{small}">Long-term ideas to study further. Buy zone = between the 10-month line and today's price. Review if a month closes below the 20-month line.</p>{inv_html}
<p id="ld" style="{h2}">Leading sectors</p><ol style="padding-left:20px;margin:0">{lead}</ol>
<p id="ck" style="{h2}">Cooking: early setups to watch ({len(D.get('cooking', []))})</p><p style="{small}">Not buy signals yet. Watch them; act only when they tighten near the pivot or break out on volume.</p>{cook}
<p id="ip" style="{h2}">New IPOs ({sum(1 for d in ip if d['tags'])} in a setup, {len(ip)} recent listings)</p>{ipo}
<p id="s2" style="{h2}">Stage 2 leaders (top 25 of {len(st)})</p>{st2}
<p id="sc" style="{h2}">All sectors ranked</p>{secs}
{f'<p id="ix" style="{h2}">NSE sector indices (top 15)</p>' + ix if ix else ''}
{btn}<p style="{small}">Full lists are attached as CSV files (open with Excel or Google Sheets). For study only. Not buy or sell advice. Always check the chart before you trade.</p></div>"""
    v_short = {"cash": "Cash", "half": "Half size", "full": "Full size"}.get(v, v)
    subject = f"Castle Black Trading {D.get('asof_txt')}: {v_short} · Top 10 + {len(sw)} swing setups · {len(D.get('cooking', []))} cooking"
    return subject, compact(body)


def compact(body):
    """Moves repeated inline styles into one <style> block (Gmail cuts emails over ~100 KB)."""
    import re
    from collections import Counter
    pat = re.compile(r"""style=(['"])(.*?)\1""")
    cnt = Counter(m.group(2) for m in pat.finditer(body))
    names = {st: f"s{i}" for i, (st, n) in enumerate(cnt.most_common()) if n >= 3}
    body = pat.sub(lambda m: f'class="{names[m.group(2)]}"' if m.group(2) in names else m.group(0), body)
    css = "".join(f".{n}{{{st}}}" for st, n in names.items())
    return f"<html><head><style>{css}</style></head><body style='margin:0;background:#fffdf8'>{body}</body></html>"


def attachments(D):
    """The complete lists as CSV files."""
    import csv
    import io
    out = {}
    def put(name, cols, rows):
        b = io.StringIO()
        w = csv.writer(b)
        w.writerow([c[0] for c in cols])
        for r in rows:
            w.writerow([c[1](r) for c in cols])
        out[name] = "﻿" + b.getvalue()   # the BOM makes Excel read ₹ and names correctly
    g = lambda k: (lambda r: r.get(k))
    put("swing_setups.csv", [("Symbol", g("sym")), ("Setup", lambda r: KIND.get(r["kind"])), ("Sector", g("sector")), ("Top 7 sector", g("top")),
        ("Close", g("close")), ("Buy above", lambda r: r["plan"]["entry"]), ("Stop", lambda r: r["plan"]["stop"]), ("Risk %", lambda r: r["plan"]["risk"]),
        ("Target 2R", lambda r: r["plan"]["t2"]), ("Target 3R", lambda r: r["plan"]["t3"]), ("RS", g("rs")), ("Score", g("score")), ("10d range %", g("rng10")),
        ("Volume vs avg", g("vdry")), ("Trend straightness", g("r2")), ("From 52W high %", g("from_high")), ("Why", g("why"))], D.get("swing", []))
    put("positional.csv", [("Symbol", g("sym")), ("Sector", g("sector")), ("Weekly setup", lambda r: ", ".join(r["tags"])), ("Weekly close", g("close")),
        ("Buy above", lambda r: r["plan"]["entry"]), ("Stop", lambda r: r["plan"]["stop"]), ("Risk %", lambda r: r["plan"]["risk"]), ("Target 2R", lambda r: r["plan"]["t2"]),
        ("RS", g("rs")), ("6-month return %", g("w26")), ("From 52W high %", g("w52hi")), ("Score", g("score")), ("Notes", lambda r: " | ".join(r["notes"]))], D.get("positional", []))
    put("investment.csv", [("Symbol", g("sym")), ("Sector", g("sector")), ("Monthly picture", lambda r: ", ".join(r["tags"])), ("Close", g("close")),
        ("Buy zone from", lambda r: r["zone"][0]), ("Buy zone to", lambda r: r["zone"][1]), ("Review below (20-month MA)", g("exit")), ("Yearly growth %", g("cagr")),
        ("Last 12 months %", g("r12")), ("Worst drop 2y %", g("mdd")), ("From ~4y high %", g("from_hi")), ("Score", g("score")), ("Notes", lambda r: " | ".join(r["notes"]))], D.get("invest", []))
    PN2 = {"launch_rest": "Launch, Rest, Release", "launch_coil": "Launch + coil (PARAS type)", "falling_channel": "Falling channel breakout", "retest": "Breakout + retest",
           "retest_ema": "Breakout + retest at 50 EMA", "rectangle": "Rectangle breakout"}
    put("patterns.csv", [("Symbol", g("sym")), ("Pattern", lambda r: PN2.get(r["p"], r["p"])), ("Status", lambda r: "Early" if r["early"] else "Confirmed today"),
        ("Sector", g("sector")), ("Close", g("close")), ("Trigger", lambda r: r["plan"]["entry"]), ("Stop", lambda r: r["plan"]["stop"]),
        ("Risk %", lambda r: r["plan"]["risk"]), ("Pattern target", lambda r: r["plan"]["target"]), ("RS", g("rs")), ("Score", g("score")), ("Note", g("note"))], D.get("patterns", []))
    put("cooking.csv", [("Symbol", g("sym")), ("Sector", g("sector")), ("Signs", lambda r: ", ".join(TAGS.get(t, t) for t in r["tags"])), ("What to wait for", g("watch")),
        ("Pivot", g("pivot")), ("% below pivot", g("below")), ("RS", g("rs")), ("Score", g("score")), ("Notes", lambda r: " | ".join(r["notes"]))], D.get("cooking", []))
    put("stage2_leaders.csv", [("Symbol", g("sym")), ("Sector", g("sector")), ("RS", g("rs")), ("Score", g("score")), ("Close", g("close")), ("1D %", g("chg")),
        ("1W %", g("r5")), ("1M %", g("r21")), ("3M %", g("r63")), ("From 52W high %", g("from_high")), ("% below pivot", g("below")), ("10d range %", g("rng10")),
        ("Volume vs avg", g("vdry")), ("Trend straightness", g("r2")), ("Rs Cr a day", g("turn"))], D.get("stage2", []))
    put("sectors.csv", [("Rank", g("rank")), ("Sector", g("name")), ("Score", g("score")), ("Rank last week", g("was")), ("Stage 2 %", g("st2")), ("Near high %", g("nh")),
        ("Avg RS", g("rs")), ("1D %", g("r1")), ("1W %", g("r5")), ("1M %", g("r21")), ("3M %", g("r63")), ("Stocks", g("n"))], D.get("sectors", []))
    put("new_ipos.csv", [("Symbol", g("sym")), ("Sector", g("sector")), ("Listed", g("listed")), ("Days", g("days")), ("Listing price", g("list_px")), ("Close", g("close")),
        ("Since listing %", g("since")), ("High since listing", g("hi_since")), ("% under high", g("below_hi")), ("Signs", lambda r: ", ".join(TAGS.get(t, t) for t in r["tags"])),
        ("Score", g("score"))], D.get("ipos", []))
    return out


def maybe_send(D, data_dir):
    user, pw, to = os.environ.get("MAIL_USER"), os.environ.get("MAIL_PASS"), os.environ.get("MAIL_TO")
    if not (user and pw and to):
        return "email not set up (no MAIL_USER / MAIL_PASS / MAIL_TO secrets)"
    if D.get("note"):
        return "sample data: no email"
    mark = os.path.join(data_dir, "last_mailed.txt")
    last = open(mark).read().strip() if os.path.exists(mark) else ""
    st = D.get("status") or {}
    complete = bool(st.get("complete")) and not any("failed" in p for p in st.get("problems", []))
    key = D["asof"] + ("|complete" if complete else "|partial")
    if last == key or last == D["asof"] + "|complete" or last == D["asof"]:     # (plain date = sent by the older version)
        return f"email for {D['asof']} already sent"
    resend = last.startswith(D["asof"])          # sent earlier today with partial data: send the corrected one
    subject, body = build(D, site_url())
    if resend:
        subject = "Updated: " + subject
    if not complete:
        body = ("<p style='background:#fdedc6;padding:8px 10px;border-radius:6px'><b>Partial data:</b> "
                + " · ".join(e(x) for x in st.get("problems", [])) + ". A corrected email follows if a later run completes it.</p>") + body
    msg = MIMEMultipart("mixed")
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.attach(MIMEText(body, "html", "utf-8"))
    for name, text in attachments(D).items():
        part = MIMEText(text, "csv", "utf-8")
        part.add_header("Content-Disposition", "attachment", filename=f"{D['asof']}_{name}")
        msg.attach(part)
    pw = pw.replace(" ", "")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(user, pw)
        s.sendmail(user, [x.strip() for x in to.split(",") if x.strip()], msg.as_string())
    with open(mark, "w") as f:
        f.write(key)
    return f"email sent to {to}" + (" (corrected)" if resend else "") + ("" if complete else " (partial data)")


def maybe_send_health(ST, data_dir):
    """A short alert when the data is stale or incomplete, or a part of the site failed. Once per problem set per day."""
    user, pw, to = os.environ.get("MAIL_USER"), os.environ.get("MAIL_PASS"), os.environ.get("MAIL_TO")
    probs = ST.get("problems") or []
    if not probs:
        return "no problems"
    if not (user and pw and to):
        return "problems found, but email is not set up: " + " | ".join(probs)
    sig = ST.get("built", "")[:10] + "|" + "|".join(sorted(p.split(":")[0] for p in probs))
    mark = os.path.join(data_dir, "last_health.txt")
    if os.path.exists(mark) and open(mark).read().strip() == sig:
        return "health alert already sent for these problems today"
    body = ("<p><b>Castle Black Trading: data check found problems</b></p><ul>" + "".join(f"<li>{e(p)}</li>" for p in probs) + "</ul>"
            + f"<p>Latest data on the site: {e(ST.get('asof'))}. Expected: {e(ST.get('expected'))}. Built {e(ST.get('built'))} IST.</p>"
            + "<p>The site shows a warning banner until this clears. If it is a market holiday, ignore this.</p>")
    msg = MIMEMultipart("mixed")
    msg["Subject"], msg["From"], msg["To"] = f"⚠ Data check: {len(probs)} problem(s) ({ST.get('asof')})", user, to
    msg.attach(MIMEText(body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(user, pw.replace(" ", ""))
        s.sendmail(user, [x.strip() for x in to.split(",") if x.strip()], msg.as_string())
    with open(mark, "w") as f:
        f.write(sig)
    return "health alert sent"
