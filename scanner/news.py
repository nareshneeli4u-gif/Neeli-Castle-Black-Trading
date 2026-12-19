"""Fundamentals tab: collect market news and company announcements every evening, tag each item with
the stocks / sectors it touches, and mark it Positive, Negative, Neutral or Review.

Approach (catalyst first, in the spirit of event-driven investors such as Darshan Mehta):
  * start from a CHANGE in the business (an order, new capacity, a demerger, a guidance change, a regulator's action),
  * judge its SIZE against the company where the headline gives a number,
  * say what to CHECK next (execution date, margin, whether it was already in guidance),
  * then hand the stock to the technical system (Stage 2, RS, scans) to decide WHEN.

Rules are plain keyword patterns, so every label can be explained. Anything the rules cannot read goes to Review.
"""
import gzip
import hashlib
import html
import io
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

import pandas as pd
import requests

IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/xml, application/xml, */*", "Accept-Language": "en-IN,en;q=0.9"}
KEEP_DAYS = 10          # items kept in the store (the tab shows the last 7 days)
MAX_PER_FEED = 80

# ------------------------------------------------------------------ sources
# kind: rss | bse   ·  scope: company (mostly company news) | market | macro | global
DEFAULT_SOURCES = [
    # company announcements (exchange filings) - the most important source
    ("BSE announcements", "bse", "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w", "company"),
    # Indian business news
    ("ET Markets", "rss", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "market"),
    ("ET Stocks", "rss", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms", "company"),
    ("ET Industry", "rss", "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms", "market"),
    ("Moneycontrol business", "rss", "https://www.moneycontrol.com/rss/business.xml", "market"),
    ("Moneycontrol markets", "rss", "https://www.moneycontrol.com/rss/marketreports.xml", "market"),
    ("Moneycontrol results", "rss", "https://www.moneycontrol.com/rss/results.xml", "company"),
    ("Business Standard markets", "rss", "https://www.business-standard.com/rss/markets-106.rss", "market"),
    ("Business Standard companies", "rss", "https://www.business-standard.com/rss/companies-101.rss", "company"),
    ("Livemint markets", "rss", "https://www.livemint.com/rss/markets", "market"),
    ("Livemint companies", "rss", "https://www.livemint.com/rss/companies", "company"),
    ("Hindu BusinessLine markets", "rss", "https://www.thehindubusinessline.com/markets/feeder/default.rss", "market"),
    ("NDTV Profit", "rss", "https://feeds.feedburner.com/ndtvprofit-latest", "market"),
    # regulators and government
    ("RBI press releases", "rss", "https://www.rbi.org.in/pressreleases_rss.xml", "macro"),
    ("SEBI", "rss", "https://www.sebi.gov.in/sebirss.xml", "macro"),
    ("PIB (Government of India)", "rss", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3", "macro"),
    # NSE official feeds (company filings)
    ("NSE announcements", "rss", "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml", "company"),
    ("NSE insider trading", "rss", "https://nsearchives.nseindia.com/content/RSS/InsiderTrading.xml", "company"),
    ("Zerodha Pulse", "rss", "https://pulse.zerodha.com/feed.xml", "market"),
    # global
    ("BBC Business", "rss", "https://feeds.bbci.co.uk/news/business/rss.xml", "global"),
    ("Google News: India stocks", "rss", "https://news.google.com/rss/search?q=NSE+stock+order+OR+expansion+OR+demerger+when:1d&hl=en-IN&gl=IN&ceid=IN:en", "company"),
]


def load_sources(cfg_dir):
    """config/news_sources.txt (optional): one source per line: name | kind | url | scope. '#' comments."""
    p = os.path.join(cfg_dir, "news_sources.txt")
    if not os.path.exists(p):
        return DEFAULT_SOURCES
    out = []
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split("|")]
        if len(parts) >= 3:
            out.append((parts[0], parts[1], parts[2], parts[3] if len(parts) > 3 else "market"))
    return out or DEFAULT_SOURCES


# ------------------------------------------------------------------ fetching
def _clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t).strip()


def _when(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(IST)
    except Exception:
        pass
    for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d %b %Y %H:%M:%S"):
        try:
            d = datetime.strptime(s.strip().replace("Z", "+0000"), fmt)
            return (d if d.tzinfo else d.replace(tzinfo=IST)).astimezone(IST)
        except Exception:
            continue
    return None


def fetch_rss(name, url, scope, sess):
    r = sess.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    raw = r.content
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    root = ET.fromstring(raw)
    items = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = lambda *names: next((c.text or "" for c in it if c.tag.split("}")[-1] in names and (c.text or "").strip()), "")
        link = g("link")
        if not link:
            l = next((c for c in it if c.tag.split("}")[-1] == "link"), None)
            link = l.get("href", "") if l is not None else ""
        title = _clean(g("title"))
        if not title:
            continue
        items.append({"t": title, "s": _clean(g("description", "summary", "content"))[:400], "u": link.strip(),
                      "w": _when(g("pubDate", "published", "updated", "date")), "src": name, "scope": scope})
        if len(items) >= MAX_PER_FEED:
            break
    return items


def fetch_bse(name, url, scope, sess, days=1):
    """BSE corporate announcements for the last `days` days (all companies, all categories)."""
    today = datetime.now(IST)
    frm = (today - timedelta(days=days)).strftime("%Y%m%d")
    to = today.strftime("%Y%m%d")
    hdr = dict(UA, Referer="https://www.bseindia.com/", Origin="https://www.bseindia.com")
    items = []
    for page in range(1, 40):
        p = {"pageno": page, "strCat": "-1", "strPrevDate": frm, "strScrip": "", "strSearch": "P", "strToDate": to, "strType": "C", "subcategory": "-1"}
        r = sess.get(url, params=p, headers=hdr, timeout=30)
        r.raise_for_status()
        rows = (r.json() or {}).get("Table") or []
        if not rows:
            break
        for x in rows:
            att = x.get("ATTACHMENTNAME") or ""
            items.append({"t": _clean(x.get("NEWSSUB") or x.get("HEADLINE") or ""), "s": _clean(x.get("HEADLINE") or x.get("MORE") or "")[:400],
                          "u": ("https://www.bseindia.com/xml-data/corpfiling/AttachLive/" + att) if att else "https://www.bseindia.com/corporates/ann.html",
                          "w": _when(x.get("NEWS_DT") or x.get("DT_TM") or x.get("DissemDT")), "src": name, "scope": scope,
                          "code": str(x.get("SCRIP_CD") or ""), "cat": x.get("CATEGORYNAME") or "", "sub": x.get("SUBCATNAME") or "",
                          "co": x.get("SLONGNAME") or ""})
        if len(rows) < 50:
            break
        time.sleep(0.4)
    return items


# ------------------------------------------------------------------ names -> symbols
SUFFIX = re.compile(r"\b(limited|ltd|ltd\.|pvt|private|company|co|corporation|corp|india|industries|enterprises|the|and|&)\b\.?", re.I)


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", " ", SUFFIX.sub(" ", (s or "").lower())).split()


COMMON = set("""indian national general united global first new great best power energy capital finance financial
bank steel metal metals cement chemicals chemical pharma pharmaceuticals textiles foods food infra infrastructure
projects systems solutions technologies technology tech services products engineering electric electricals motors auto
housing home homes life health care hospitals media entertainment hotels resorts gas oil paper sugar tea coffee
digital network networks software data cables wires plastics polymers glass gold jewellers fashion retail trade
international holdings investments ventures agro organics labs laboratories bharat hindustan supreme standard
premier royal star sun prime modern future smart green rural city urban south north east west central
solar wind zinc copper aluminium coal railway railways defence ports airports roads water textile auto
motor sugar diamond silver crystal ocean river valley hill mountain sky""".split())


def build_matcher(names):
    """names: {symbol: company name}. Returns a function text -> [symbols].
    A name key is used only when it points to ONE company (so 'Adani' or 'Tata' alone never match)."""
    keymap = {}
    firsts = {}
    for nm in names.values():
        w = _norm(nm)
        if w:
            firsts[w[0]] = firsts.get(w[0], 0) + 1
    for sym, nm in names.items():
        words = _norm(nm)
        if not words:
            continue
        keys = set()
        if len(words) == 1:                              # 'Coal India', 'Solar Industries': keep the full short name
            raw = re.sub(r"[^a-z0-9 ]", " ", re.sub(r"\b(limited|ltd)\b\.?", " ", (nm or "").lower())).split()
            if len(raw) >= 2:
                keys.add(" ".join(raw[:2]))
        if len(words) >= 2:
            keys.add(" ".join(words[:2]))
            if len(words) >= 3:
                keys.add(" ".join(words[:3]))
        elif len(words[0]) >= 4 and words[0] not in COMMON and firsts.get(words[0], 0) == 1:   # 'Adani' alone is a group, not a company
            keys.add(words[0])
        for k in keys:
            if len(k) >= 4:
                keymap.setdefault(k, set()).add(sym)
    exact = {k: next(iter(v)) for k, v in keymap.items() if len(v) == 1}
    keys = sorted(exact, key=len, reverse=True)
    pat = re.compile(r"\b(" + "|".join(re.escape(k) for k in keys) + r")\b") if keys else None
    acr = {"IPO", "GST", "RBI", "FII", "FPI", "DII", "CEO", "CFO", "USA", "GDP", "NSE", "BSE", "SEBI", "NCLT", "PSU", "EBITDA", "MSCI", "FTSE", "QIP", "OFS", "USFDA", "ANDA", "EIR", "OAI", "PLI", "DAC", "CRR", "NBFC", "FMCG", "INDIA", "LTD"}
    tick = sorted((s for s in names if len(s) >= 3 and s.isupper() and s not in acr and s.lower() not in COMMON), key=len, reverse=True)
    sym_pat = re.compile(r"\b(" + "|".join(re.escape(s) for s in tick) + r")\b") if tick else None

    def match(text):
        out = []
        t = " ".join(_norm(text)) + " | " + " ".join(re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).split())
        if pat:
            for m in pat.finditer(t):
                s = exact[m.group(1)]
                if s not in out:
                    out.append(s)
        if sym_pat:
            for m in sym_pat.finditer(text or ""):        # ticker written in capitals, e.g. "HFCL", "NMDC"
                if m.group(1) not in out:
                    out.append(m.group(1))
        return out[:4]
    return match


# ------------------------------------------------------------------ rules
# (type, direction, plain meaning, what to check next, pattern)  direction: +1 positive, -1 negative, 0 neutral, None review
RULES = [
    ("IPO news", 0, "News about a new share sale (IPO). Not about an already-listed stock's business.",
     "If a listed parent owns the IPO company, check how much value it adds to the parent.",
     r"\b(IPO|initial public offering|price band|anchor investors?|grey market premium|GMP|listing day|subscribed \d)\b"),
    ("Drug / product approval", 1, "Regulator approved a medicine or product: a new market opens.",
     "Size of the market for that product; how many rivals already sell it.",
     r"\b(CHMP|positive opinion|EMA approval|marketing authori[sz]ation|DCGI approval|CDSCO approval|launch(es)? generic|approval (for|to market))\b"),
    ("Status upgrade", 1, "Government gave the PSU a higher status (more freedom to invest).",
     "What the company can now do that it could not before.",          # the status must be GIVEN, not just mentioned ("Maharatna PSU declares dividend")
     r"\b(grants?|granted|gets?|got|confer(s|red)?|accorded|elevated|upgraded|awarded|earns?|attains?|achieves?|bestowed)\b.{0,30}\b(maharatna|navratna|miniratna)\b"
     r"|\b(maharatna|navratna|miniratna)\b (status|tag) (to|for|granted|conferred|accorded)\b|\bnew (maharatna|navratna|miniratna)\b"),
    # --- look-alikes that used to be read as catalysts (Dec 2026 clean-up): neutral, not business changes
    ("Product launch", 0, "A new retail product or scheme: small for the company unless it opens a big new business line.",
     "How big could it be vs yearly sales? Usually nothing to do.",
     r"\b(launch(es|ed)?|introduces?|unveils?|rolls? out)\b.{0,50}\b((deposit|savings|annuity|pension|loyalty|EMI|exchange) (scheme|plan|account)|fixed deposit|annuity|credit card|debit card|app|variant|edition|smartphone|SUV|scooter|motorcycle|collection|NFO|new fund offer)\b|\bannuity deposit\b"),
    ("Non-core stake (sports)", 0, "Money put into a sports team or league: not the company's main business.",
     "Size vs the company's cash and profit; is it a distraction from the core business?",
     r"\b(RCB|Royal Challengers|IPL|WPL|Women'?s Premier League|cricket|(sports?|cricket|IPL|team) franchise|football club|Pro Kabaddi|sports? (team|league))\b"),
    ("Beyond guidance", 1, "Something big that management's own forecast did not include: the forecast can be beaten.",
     "How big vs the guided revenue; when it will be booked.",
     r"\b(not (included|part of|factored) in (the |its )?(guidance|outlook)|over and above (the |its )?(guidance|order book)|upside to (the |its )?guidance|beyond (the |its )?guidance)\b"),
    # --- the catalysts that move small and mid caps
    ("Order win", 1, "New order or contract: future revenue is now visible.",
     "Order size vs yearly sales, execution period, margin; was it already in guidance?",
     # a win verb must sit next to an order word ("who will win?", "receives award", "awarded the Padma Bhushan" are not orders)
     r"\b(bags?|bagged|wins?|won|secures?|secured|receives?|received|bags|awarded)\b.{0,60}\b(orders?|contracts?|projects?|tenders?|LoA|LoI|letters? of (award|intent)|mandates?|work)\b"
     r"|\b(letter of (award|intent)|LoA|LoI|purchase order|work order|contract worth|orders? (worth|valued|from)|order of (rs\.?|₹|inr) ?\d)\b"),
    ("Capacity expansion", 1, "More capacity or a new plant: growth once it runs.",
     "Commissioning date, capex vs current sales, how it is funded, utilisation.",
     r"\b(capacity expansion|expand(s|ing)? capacity|new (plant|facility|unit|line)|commission(s|ed|ing)|commercial production|greenfield|brownfield|capex of|capex plan|starts? production)\b"),
    ("Demerger / value unlock", 1, "Splitting or merging businesses so hidden value shows up.",
     "Record date, share ratio, which part carries debt or losses.",
     r"\b(demerger|de-merger|demerge|spin[- ]?off|scheme of arrangement|value unlock|hive[- ]off|amalgamation|merger of)\b"),
    ("Guidance raised", 1, "Management expects more than before.",
     "New vs old guidance; is the new order book behind it?",
     r"\b(raises?|raised|ups|upgrades?|hikes?|revises? up(ward)?)\b.{0,30}\b(guidance|outlook|forecast)\b|guidance (raised|upgraded)"),
    ("Strong results", 1, "Results better than before.",
     "Is the jump from operations or one-offs (other income, tax write-back)? Margin trend.",
     r"\b(net profit|profit|pat|revenue|ebitda|earnings)\b.{0,40}\b(jumps?|surges?|soars?|rises?|climbs?|grows?|up \d|doubles?|triples?|beats?|zooms?)\b|\b(record (profit|revenue|quarter))\b"),
    ("Promoter buying", 1, "Promoters raising their stake: insiders back the business.",
     "Size vs market cap; open-market or preferential; price paid vs today.",
     r"\bpromoters?( group| entity)?\b.{0,20}\b(buys?|bought|increases?|raises?|hikes?|acquires?|ups)\b.{0,25}\b(stake|shares|holding)\b|creeping acquisition\b"),
    ("Pledge released", 1, "Promoters freed pledged shares: lower forced-selling risk.",
     "How much pledge is left?", r"\b(release of pledge|pledge (released|revoked|revocation)|revokes? pledge)\b"),
    ("Rating upgrade", 1, "Credit or broker rating raised.",
     "Who upgraded, from what to what, why.", r"\b(upgrades?|upgraded|raised to buy|rating upgrade|outlook (revised|raised) to positive)\b"),
    ("Buyback", 1, "Company buying back its own shares.",
     "Buyback price vs market price, size vs market cap, tender or open market.", r"\bbuy[- ]?back\b"),
    ("USFDA clearance", 1, "US regulator cleared a plant or product (pharma).",
     "Which plant, its share of US sales; EIR / approval status.", r"\b(EIR|establishment inspection report|zero observations?|no observations?|ANDA approval|USFDA (approval|nod)|final approval from (the )?USFDA|tentative approval)\b"),
    ("Fund raise by quality investors", 1, "QIP / preferential subscribed by large funds: money for growth.",
     "Issue price vs market, dilution %, who subscribed, use of funds.", r"\b(QIP|qualified institutions? placement|preferential (issue|allotment)|fund ?rais(e|ing))\b.{0,60}\b(oversubscribed|subscribed|raises?|completes?|closes?)\b"),
    ("Index inclusion", 1, "Will be added to a big index: passive money buys it.",
     "Effective date, expected inflow vs daily volume.", r"\b(inclusion|included|added) (in|to) (the )?(MSCI|FTSE|Nifty|Sensex|index)\b"),
    ("Bonus / split", 0, "More shares, same business: no change in value.",
     "Record date only.", r"\b(bonus (issue|shares)|stock split|sub-division|split of shares)\b"),
    ("Dividend", 0, "Dividend declared.", "Yield vs price; record date.", r"\b(dividend)\b"),
    # --- negatives
    ("Rating downgrade", -1, "Credit or broker rating cut.", "Who downgraded and why; debt maturities.",
     r"\b(downgrades?|downgraded|cut to (sell|reduce|hold)|rating downgrade|outlook (revised|cut) to negative)\b"),
    ("Auditor / key person exit", -1, "Auditor, CFO or CEO resigned: possible governance issue.",
     "Reason given in the letter; any reservations by the auditor.",
     r"\b(auditor|statutory auditor|CFO|chief financial officer|CEO|managing director|independent director|company secretary|director|KMP|key managerial|senior management|senior managerial|chief \w+ officer|C[A-Z]O)\b.{0,40}\b(resigns?|resigned|quits?|steps? down|resignation|cessation)\b|\b(resignation|cessation)\b.{0,15}\bof\b.{0,30}\b(auditor|director|KMP|key managerial|CFO|CEO|senior managerial|senior management|chief \w+ officer|C[A-Z]O)\b"),
    ("Promoter selling / pledge", -1, "Promoters selling or pledging shares.",
     "Stake sold %, reason, pledge share of holding.",
     r"\bpromoters?( group| entity)?\b.{0,20}\b(sells?|sold|offloads?|trims?|cuts?|divests?|dilutes?)\b.{0,25}\b(stake|shares|holding)\b|offer for sale|\bOFS\b|pledge (created|creation|invoked|invocation)|creates? pledge\b"),
    ("Regulator / tax action", -1, "SEBI order, penalty, tax demand, raid or legal case.",
     "Amount vs net worth; appealable? already provided for?",
     r"\b(SEBI (order|bans?|penalty|show cause)|penalty|fined|show[- ]cause|tax demand|GST (demand|notice)|income tax (raid|search|demand)|ED (raid|probe)|search and seizure|CBI|insolvency|NCLT admits|default(ed|s)? on)\b"),
    ("USFDA problem", -1, "US regulator found problems at a pharma plant.",
     "Plant's share of US sales; number of observations; warning letter or OAI?",
     r"\b(warning letter|import alert|OAI|official action indicated|form 483|483 (with|observations?)|\d+ observations?)\b"),
    ("Plant disruption", -1, "Fire, accident, strike or shutdown at a plant.",
     "Plant's share of output; insurance; days lost.",
     r"\b(fire|blast|explosion|accident|strike|lockout|shut ?down|suspends? (operations|production)|halts? (operations|production))\b"),
    ("Weak results", -1, "Results worse than before.",
     "One-off or trend? Margin and order book.",
     r"\b(net profit|profit|pat|revenue|ebitda|earnings|margin)\b.{0,40}\b(falls?|fell|drops?|dropped|declines?|declined|slumps?|plunges?|tanks?|misses?|halves|down \d)\b|\b(net loss|posts? loss|swings? to loss|widens? loss)\b"),
    ("Guidance cut", -1, "Management expects less than before.", "Old vs new guidance and the reason.",
     r"\b(cuts?|lowers?|lowered|trims?|slashes?|reduces?|revises? down(ward)?)\b.{0,30}\b(guidance|outlook|forecast)\b|guidance (cut|lowered)"),
    ("Big investment plan", 1, "Company plans a large investment to grow the business.",
     "Investment size vs market cap and yearly sales; how it is funded; when it starts earning.",
     r"\b(to invest|will invest|plans? to invest|investment of|invests?)\b.{0,40}(crore|cr\b|bn|billion)|\b(expansion|new plant|new facility)\b.{0,40}(crore|cr\b)"),
    ("Broker view", 0, "A broker's buy/sell call: an opinion, not a change in the business.",
     "What fact is the call based on? Check it yourself.",
     r"\b(broker.?s call|target price|price target|brokerages?|initiates? coverage|maintains? (buy|sell|hold)|(buy|sell|accumulate|reduce),? (says|recommends)|stocks? to (buy|watch)|top picks?)\b"),
    ("Price move only", 0, "News about the share price moving, not about the business.",
     "Nothing new about the business. Use the chart.",
     r"\b(52[- ]week (high|low)|hits? (upper|lower) circuit|shares? (jump|surge|rally|fall|slump|tank|gain|rise|decline|plunge)s?|stocks? (to watch|in focus|in news)|top (gainers|losers)|nifty|sensex|market (wrap|close|today)|closing bell|opening bell|stock market today)\b"),
    # --- routine filings: neutral, shown only if asked
    ("Routine filing", 0, "A routine exchange filing with no business change.", "Nothing to do.",
     r"\b(trading window|closure of trading window|newspaper (publication|advertisement)|loss of share certificate|duplicate share|intimation of (board )?meeting|board meeting intimation|investor (meet|conference)|analyst(s|/institutional investor)? meet|AGM|annual general meeting|postal ballot|record date|certificate under regulation|compliance certificate|regulation 74|reg\.? 74|change in (registered )?address|book closure|e-voting|scrutini[sz]er|security cover|ESOP|ESOS|employee stock|restricted stock units?|RSUs?|stock options?|appointment of|appoints?|re-?appointment|alteration of (articles|memorandum)|amendment (to|of|in) (the )?(articles|memorandum|AOA|MOA)|AOA|MOA|rumou?r verification|clarification (on|sought)|spurt in volume|allotment of (equity )?shares (under|pursuant)|investor presentation|earnings call|con(ference)?[- ]call|transcript|audio recording|general updates?|press release|copy of newspaper|disclosure under regulation 31|credit rating)\b"),
]
RULES_C = [(a, b, c, d, re.compile(p, re.I)) for a, b, c, d, p in RULES]

# sector-level news: pattern -> (sectors helped, sectors hurt, meaning)
SECTOR_RULES = [
    (r"\bcrude\b.{0,40}\b(falls?|drops?|slumps?|plunges?|eases?|lower)\b|\boil prices? (fall|drop|slump|ease)", ["Oil marketing (OMCs)", "Paints", "Aviation", "Tyres", "Chemicals"], ["Upstream oil (ONGC, Oil India)"], "Cheaper crude: input costs fall."),
    (r"\bcrude\b.{0,40}\b(rises?|jumps?|surges?|spikes?|soars?|higher)\b|\boil prices? (rise|jump|surge|spike)", ["Upstream oil (ONGC, Oil India)"], ["Oil marketing (OMCs)", "Paints", "Aviation", "Tyres"], "Costlier crude: input costs rise."),
    (r"\b(repo rate|policy rate)\b.{0,30}\b(cut|reduced|lowers?)\b|\brate cut\b", ["Banks & NBFCs", "Real estate", "Autos"], [], "Lower interest rates: cheaper loans."),
    (r"\b(repo rate|policy rate)\b.{0,30}\b(hike|raised|increase)\b|\brate hike\b", [], ["Banks & NBFCs", "Real estate", "Autos"], "Higher interest rates: costlier loans."),
    (r"\b(CRR|cash reserve ratio)\b.{0,30}\b(cut|reduced|lowers?)\b|\bcuts? (the )?(CRR|cash reserve ratio)", ["Banks & NBFCs"], [], "More money for banks to lend."),
    (r"\b(PLI|production linked incentive)\b", ["Sector named in the scheme"], [], "Government incentive for local manufacturing."),
    (r"\banti[- ]dumping\b|\bsafeguard duty\b", ["Domestic makers of the product"], ["Users of the imported product"], "Duty on cheap imports protects local makers."),
    (r"\b(import duty|customs duty)\b.{0,30}\b(cut|reduced|lowers?)\b", ["Users of the imported item"], ["Domestic makers of the item"], "Cheaper imports."),
    (r"\bdefen[cs]e (order|contract|ministry|acquisition council|DAC)\b|\bDAC (approves|clears)\b", ["Defence"], [], "New defence spending approved."),
    (r"\brailway(s)? (budget|capex|order|tender)|vande bharat|kavach\b", ["Railways"], [], "Railway spending."),
    (r"\b(steel|metal) prices?\b.{0,30}\b(rise|jump|surge|firm)", ["Metals"], ["Autos", "Capital goods", "Consumer durables"], "Metal prices up."),
    (r"\b(monsoon|rainfall)\b.{0,30}\b(normal|above normal|good|surplus)\b", ["FMCG", "Agri inputs", "Tractors", "Two-wheelers"], [], "Good monsoon lifts rural demand."),
    (r"\b(monsoon|rainfall)\b.{0,30}\b(deficit|below normal|weak|delayed)\b", [], ["FMCG", "Agri inputs", "Tractors", "Two-wheelers"], "Weak monsoon hurts rural demand."),
    (r"\brupee\b.{0,30}\b(falls?|weakens?|slumps?|record low|depreciat)", ["IT services", "Pharma exporters", "Textile exporters"], ["Oil marketing (OMCs)", "Importers"], "Weaker rupee helps exporters."),
    (r"\b(US )?(fed|federal reserve)\b.{0,30}\b(cuts?|lowers?)\b", ["IT services", "Banks & NBFCs"], [], "Lower US rates: more foreign money for emerging markets."),
    (r"\b(tariff|tariffs)\b.{0,40}\b(india|indian)\b", [], ["Exporters to the US"], "US tariffs on Indian goods."),
    (r"\bFII|FPI\b.{0,40}\b(buy|inflow|net buyers)\b", ["Large caps"], [], "Foreign money coming in."),
    (r"\bFII|FPI\b.{0,40}\b(sell|outflow|net sellers)\b", [], ["Large caps"], "Foreign money going out."),
]
SECTOR_RULES_C = [(re.compile(p, re.I), a, b, c) for p, a, b, c in SECTOR_RULES]

AMT = re.compile(r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d+)?)\s*(crore|cr\.?|lakh|lakhs|bn|billion|mn|million)\b|([\d,]+(?:\.\d+)?)\s*(crore|cr)\b", re.I)


def amount_cr(text):
    """Largest rupee amount in the text, in crore."""
    best = None
    for m in AMT.finditer(text or ""):
        num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        u = unit.lower().rstrip(".")
        v = v / 100 if u.startswith("lakh") else v * 100 if u in ("bn", "billion") else v / 10 if u in ("mn", "million") else v
        best = v if best is None else max(best, v)
    return best


ONE_OFF = re.compile(r"\b(exceptional (gain|item|income)|one[- ]?(off|time) (gain|income|item)|other income|tax (write[- ]?back|credit|reversal)|deferred tax|sale of (land|investment|stake))\b", re.I)


# how long a piece of news is likely to matter (value lens: is the problem temporary or permanent?)
DURATION = {
    "Order win": "Lasting", "Capacity expansion": "Lasting", "Demerger / value unlock": "Lasting", "Guidance raised": "Lasting",
    "Beyond guidance": "Lasting", "Big investment plan": "Lasting", "Drug / product approval": "Lasting", "Status upgrade": "Lasting",
    "Index inclusion": "Short-lived", "Buyback": "Short-lived", "Rating upgrade": "Lasting", "Rating downgrade": "Lasting",
    "Auditor / key person exit": "Lasting", "Guidance cut": "Lasting", "USFDA problem": "Lasting until cleared",
    "Plant disruption": "Temporary", "Weak results": "Check: one quarter or a trend?", "Strong results": "Check: one quarter or a trend?",
    "Results with one-off gain": "Temporary", "Regulator / tax action": "Check: one-time or ongoing?", "Promoter buying": "Lasting",
    "Promoter selling / pledge": "Lasting", "Pledge released": "Lasting", "Fund raise by quality investors": "Lasting",
}


# ------------------------------------------------------------------ false-positive guards (added Dec 2026)
# An obituary or tribute is not a business change, whatever else the article mentions (an L&T founder's obituary was read as "Order win").
OBIT = re.compile(r"\b(passes away|passed away|pass(es|ed)? on|dies|died|death of|demise|obituary|condolences?|tributes?|mourns?|last rites|funeral|(his|her) passing)\b", re.I)
OBIT_TAG = ("Obituary / tribute", 0, "A death or a tribute: no change in the business.", "Nothing to do. Look for a separate filing if the company names a successor.")
# One article listing many stocks ("Stocks to watch", "Stocks to buy and sell"): never a stock-specific catalyst.
ROUNDUP = re.compile(r"\b(\d+\s+)?(stocks?|shares?) (to|that) (watch|buy|sell|buy and sell|buy or sell|keep an eye on|bet on)\b|\bbuzzing stocks\b|\btop (\d+ )?(stock )?picks\b"
                     r"|\bstocks? in (focus|news)\b|\bstocks? on .{0,20}radar\b|\bmarket (wrap|live|today)\b|\bstocks? to buy (today|tomorrow|for)\b", re.I)
ROUNDUP_TAG = ("Stocks-to-watch roundup", 0, "One article listing many stocks: not news about any single company.",
               "Open the article and find the line about your stock; it is usually one sentence.")
# A broker cutting weight / exiting is not an upgrade, even if the same article "upgrades" something else.
NEG_PORT = re.compile(r"\b(cuts? (its )?(weight|exposure|allocation)|cut weight|reduces? (its )?(weight|exposure)|trims?|trimmed|exits?|exited|underweight|downgrades?|downgraded|cut to (sell|reduce|hold))\b", re.I)
_BROKER_VIEW = next((r for r in RULES if r[0] == "Broker view"), None)


def _rule_match(text):
    for typ, d, meaning, check, rx in RULES_C:
        if rx.search(text or ""):
            return typ, d, meaning, check
    return None


def classify(text, title=None):
    """First matching company rule wins (they are ordered: catalysts and red flags before routine).
    The headline is read first: background lines in the summary ("its last-quarter net loss widened") must not
    re-label an article whose headline is about something else ("shares jump 8% to record high").
    A profit jump that leans on one-off income is sent to Review instead of Positive."""
    text = text or ""
    head = title if title is not None else text
    if ROUNDUP.search(head):
        return ROUNDUP_TAG
    head_hit = _rule_match(head)
    if not (head_hit and head_hit[1] == -1) and OBIT.search(text):    # a red flag in the headline ("fire, 2 workers died") still wins
        return OBIT_TAG
    hit = head_hit or _rule_match(text)
    if not hit:
        return None, None, "No rule matched: read it yourself.", "Open the source."
    typ, d, meaning, check = hit
    if typ == "Strong results" and ONE_OFF.search(text):
        return "Results with one-off gain", None, "Profit is up, but partly from one-off income, not the business.", "Take out the one-off: is core profit still growing?"
    if typ == "Rating upgrade" and NEG_PORT.search(text) and _BROKER_VIEW:
        return _BROKER_VIEW[0], _BROKER_VIEW[1], "A broker's portfolio change with cuts as well as adds: an opinion, not an upgrade.", _BROKER_VIEW[3]
    return typ, d, meaning, check


# ------------------------------------------------------------------ stock tags that should not stick
# A listed broker named only because it is GIVING a call on another company ("MOFSL says", "Motilal Oswal's Buy call").
BROKERS = {"MOTILALOFS": r"motilal oswal|MOFSL", "360ONE": r"360 ?ONE", "ANGELONE": r"angel one|angel broking", "JMFINANCIL": r"JM financial",
           "IIFL": r"IIFL", "IIFLCAPS": r"IIFL", "NUVAMA": r"nuvama", "ANANDRATHI": r"anand rathi", "GEOJIT": r"geojit", "EMKAY": r"emkay",
           "CHOICEIN": r"choice (broking|equity|institutional)", "SMCGLOBAL": r"SMC global", "KOTAKBANK": r"kotak (securities|institutional equities|neo|mutual fund|MF)",
           "PRUDENT": r"prudent corporate", "MONARCH": r"monarch networth"}
_CALL = r"(\s*(?:'s|’s)|\s+(?:capital|securities|broking|says?|said|sees?|is|are|remains?|expects?|initiates?|maintains?|reiterates?|upgrades?|downgrades?|identifies|recommends?|suggests?|picks?|study|report|tags?|ups|raises?|cuts?|turns?|has|bullish|bearish|top|mutual fund|MF|AMC|asset management|equity|institutional|research|analysts?|believes?|likes?|prefers?|names?|adds?|assigns?|retains?|values?)\b)"
_SELF = r"[^.;|:]{0,25}\b(shares?|stock price|share price|Q[1-4]|quarter|results?|net profit|has informed|financial services limited|board)\b"
BROKER_RX = {s: (re.compile(r"(?<![A-Za-z0-9])(" + p + r")(?![A-Za-z0-9])" + _CALL, re.I), re.compile(r"(?<![A-Za-z0-9])(" + p + r")" + _SELF, re.I)) for s, p in BROKERS.items()}
IPO_OWN = re.compile(r"\b(parent|subsidiary|arm|unit of|promoter|stake sale|offer for sale|OFS|selling shareholder|demat)\b", re.I)


def clean_syms(syms, text, typ):
    """Drop stock tags that are only a passing mention: a broker giving a call on someone else, or a listed peer
    named in an IPO comparison ("Atomberg vs Havells after stellar IPO listing")."""
    syms = list(syms or [])
    if not syms:
        return syms
    if typ == "IPO news" and not IPO_OWN.search(text or ""):
        return []
    out = []
    for s in syms:
        rx = BROKER_RX.get(s)
        if rx and rx[0].search(text or "") and not rx[1].search(text or ""):
            continue
        out.append(s)
    return out


# ------------------------------------------------------------------ feeds that are not market news
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
PIB_ECON = re.compile(r"\b(economy|economic|GDP|inflation|trade|export|import|tariff|duty|tax|GST|budget|fiscal|PLI|cabinet approves|investment|infrastructure|railways?|"
                      r"defen[cs]e (procurement|acquisition|order|ministry)|DAC|power|energy|coal|oil|gas|steel|cement|pharma|manufacturing|industr\w*|MSME|bank\w*|finance|"
                      r"crore|disinvestment|PSU|CPSE|telecom|semiconductor|electronics|automobile|EV|solar|renewable|mining|minerals?|fertili[sz]er|FTA|free trade|CCI|"
                      r"competition commission|RBI|SEBI|IBC|insolvency|capex|shipbuilding|ports?)\b", re.I)
PIB_ECON_HI = re.compile(r"(पीएलआई|सीसीआई|PLI|CCI|मुक्त व्यापार|व्यापार समझौत|निर्यात|आयात|निवेश|करोड़ रुपये|विनिर्माण|उद्योग|अर्थव्यवस्था|मुद्रास्फीति|जीडीपी|जीएसटी|"
                         r"बजट|मंत्रिमंडल ने मंजूरी|बैंक|आरबीआई|सेबी|दिवाला|इस्पात|सीमेंट|कोयला|सेमीकंडक्टर|इलेक्ट्रॉनिक्स विनिर्माण|बंदरगाह|जहाज निर्माण|रक्षा खरीद|"
                         r"नवीकरणीय ऊर्जा|सौर ऊर्जा|उर्वरक|खनिज|खनन)")
WORLD_MKT = re.compile(r"\b(market|stocks?|shares?|economy|economic|inflation|interest rates?|central bank|federal reserve|fed|ECB|bank of (england|japan)|GDP|recession|"
                       r"tariffs?|trade (deal|war|talks)|oil|crude|gold|dollar|bonds?|yields?|earnings|profits?|revenue|sales|merger|acquisition|takeover|deal|"
                       r"nvidia|apple|microsoft|amazon|google|alphabet|tesla|meta|openai|chips?|semiconductors?|AI|india|china|billion|bn|fined|bank|IPO|"
                       r"jobs|unemployment|wages|prices)\b", re.I)
WORLD_LIFESTYLE = re.compile(r"\b(christmas|families|family|soft play|cyclists?|pension forecast|what should i do|food and fuel vouchers|rough sleepers|"
                             r"licen[cs]e fee|charity|sexual|kardashian|squishy|harvest|warm|my £|travelodge|house of lords|burnham|PM's plan|cost of living)\b", re.I)


PIB_SKIP_HI = re.compile(r"(जब्ती|जब्त|गिरफ्तार|दीक्षांत|श्रद्धांजलि|लोक सभा अध्यक्ष|संविधान|भूमिपूजन|भूमि पूजन|संवाद में|विद्यार्थियों)")


def is_noise(src, title):
    """Releases with no bearing on Indian stocks: PIB's political / cultural notes (mostly in Hindi) and BBC's
    UK lifestyle stories. RBI, SEBI and every company / market feed are never filtered."""
    src = src or ""
    t = title or ""
    if src.startswith("PIB"):
        if len(DEVANAGARI.findall(t)) > len(t) * 0.3:
            return bool(PIB_SKIP_HI.search(t)) or not PIB_ECON_HI.search(t)
        return not PIB_ECON.search(t)
    if src.startswith("BBC"):
        return bool(WORLD_LIFESTYLE.search(t)) or not WORLD_MKT.search(t)
    return False


def reread(store, names):
    """Re-read every stored item with today's rules: label, sector view and (for news, not filings) the stocks it names."""
    match = build_matcher(names) if names else None
    for v in store.get("items", {}).values():
        text = v["t"] + ". " + v.get("s", "")
        typ, d, meaning, check = classify(text, v["t"])
        v.update({"type": typ, "d": d, "mean": meaning, "check": check, "sec": sector_view(text)})
        if not v.get("bse"):
            syms = (match(v.get("co", "") + " " + v["t"]) or match(text)) if match else v.get("syms", [])
            v["syms"] = clean_syms(syms, text, typ)
    return store


def sector_view(text):
    out = []
    for rx, up, down, meaning in SECTOR_RULES_C:
        if rx.search(text or ""):
            out.append({"up": up, "down": down, "why": meaning})
    return out


# ------------------------------------------------------------------ big-investor moves
DEFAULT_INVESTORS = [{"name": "3P Investment (Prashant Jain)", "grp": "Famous investor", "al": ["3P Investment", "3P India Equity Fund", "Prashant Jain"]}]
BUY_W = re.compile(r"\b(acquir\w*|buys?|buying|bought|laps? up|snaps? up|picks? up|increase[sd]?|raises? (its )?stake|ups (its )?stake|adds?|added|purchas\w*|hikes? stake|invests?|invested|subscribes?|bets? on)\b", re.I)
SELL_W = re.compile(r"\b(sells?|selling|sold|halves|offload\w*|reduce[sd]?|trims?|trimmed|cuts? (its )?stake|pares?|exits?|exited|dilutes?|dispos\w*|OFS|offer for sale)\b", re.I)
DEAL_W = re.compile(r"\b(bulk deals?|block deals?|stake sale|picks? up .{0,20}stake|buys? .{0,25}stake|sells? .{0,25}stake|raises? stake|cuts? stake|offloads?)\b", re.I)


def load_investors(cfg_dir):
    """config/investors.txt: 'Display name | Group | alias; alias' per line."""
    p = os.path.join(cfg_dir, "investors.txt")
    out = []
    try:
        for l in open(p, encoding="utf-8"):
            l = l.strip()
            if not l or l.startswith("#"):
                continue
            parts = [x.strip() for x in l.split("|")]
            al = [a.strip() for a in (parts[2] if len(parts) > 2 else parts[0]).split(";") if a.strip()]
            out.append({"name": parts[0], "grp": parts[1] if len(parts) > 1 else "Famous investor", "al": al})
    except Exception:
        pass
    for d in out or DEFAULT_INVESTORS:              # whole words only ("LIC" must not match "public")
        d["rx"] = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(a) for a in d["al"]) + r")(?![A-Za-z0-9])",
                             0 if any(len(a) <= 4 and a.isupper() for a in d["al"]) else re.I)
    return out or DEFAULT_INVESTORS


def investor_of(text, investors):
    for d in investors:
        if d["rx"].search(text or ""):
            return d
    return None


def move_action(text):
    b, sl = BUY_W.search(text or ""), SELL_W.search(text or "")
    if b and not sl:
        return "Bought / added"
    if sl and not b:
        return "Sold / reduced"
    if b and sl:
        return "Bought / added" if b.start() < sl.start() else "Sold / reduced"
    return "Mentioned"


INST = re.compile(r"\b(MUTUAL FUND|\bMF\b|FUND|INSURANCE|ASSURANCE|PENSION|INVESTMENT AUTHORITY|SOVEREIGN|CAPITAL|PARTNERS|SECURITIES|ASSET|INVESTMENTS?|TRUST|LIMITED|LTD|PTE|LLC|LP|PLC|MAURITIUS|SICAV|OPPORTUNIT)", re.I)
PROP = re.compile(r"\b(HRTI|GRAVITON|JUNOMONETA|QE SECURITIES|NK SECURITIES|MICROCURVES|IRAGE|SILVERLEAF|ALPHAGREP|TOWER RESEARCH|JANE STREET|ELIXIR|SHARE INDIA|SMC GLOBAL|PACE STOCK|BRIGHT GLOBAL|KREDENT|DIVIT)\b", re.I)


def fetch_deals(sess, investors, log=print):
    """NSE's official daily bulk and block deal files: every large trade with the client's name."""
    out = []
    for kind, url in (("Bulk deal", "https://nsearchives.nseindia.com/content/equities/bulk.csv"),
                      ("Block deal", "https://nsearchives.nseindia.com/content/equities/block.csv")):
        try:
            r = sess.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            df = pd.read_csv(io.BytesIO(r.content))
        except Exception as ex:
            log(f"[news] {kind}s: failed ({type(ex).__name__}: {str(ex)[:100]})")
            continue
        df.columns = [re.sub(r"\s+", " ", str(c)).strip().lower() for c in df.columns]
        col = lambda *ks: next((c for c in df.columns if any(k in c for k in ks)), None)
        cd, cs, cn, cb, cq, cp = col("date"), col("symbol"), col("client"), col("buy"), col("quantity"), col("price")
        if not all([cs, cn, cb, cq, cp]):
            log(f"[news] {kind}s: unexpected columns {list(df.columns)[:8]}")
            continue
        df = df[[c for c in (cd, cs, cn, cb, cq, cp) if c]].dropna(subset=[cs, cn])
        df["_q"] = pd.to_numeric(df[cq].astype(str).str.replace(",", ""), errors="coerce")
        df["_p"] = pd.to_numeric(df[cp].astype(str).str.replace(",", ""), errors="coerce")
        both = df.groupby([cs, cn])[cb].nunique()
        for _, x in df.iterrows():
            sym, cl, side = str(x[cs]).strip(), str(x[cn]).strip(), str(x[cb]).strip().upper()
            if both.get((x[cs], x[cn]), 1) > 1 or PROP.search(cl):
                continue                                    # bought and sold the same day: a day trader, not an investor
            val = (x["_q"] or 0) * (x["_p"] or 0) / 1e7
            inv = investor_of(cl, investors)
            if not inv and (val < 5 or not INST.search(cl)):
                continue                                    # small trades by individuals we do not track
            try:
                w = datetime.strptime(str(x[cd]).strip(), "%d-%b-%Y").strftime("%Y-%m-%d 17:00") if cd else datetime.now(IST).strftime("%Y-%m-%d 17:00")
            except Exception:
                w = datetime.now(IST).strftime("%Y-%m-%d 17:00")
            act = "Bought / added" if side.startswith("B") else "Sold / reduced"
            qty = x["_q"] or 0
            qtxt = f"{qty / 1e5:,.1f} lakh" if qty >= 1e5 else f"{qty:,.0f}"
            out.append({"inv": inv["name"] if inv else cl.title(), "grp": inv["grp"] if inv else ("Fund house" if re.search(r"MUTUAL|\bMF\b", cl, re.I) else "Institution"),
                        "act": act, "kind": kind, "val": round(val, 1), "syms": [sym], "w": w, "src": "NSE " + kind.lower() + "s",
                        "u": "https://www.nseindia.com/report-detail/display-bulk-and-block-deals",
                        "t": f"{cl.title()} {'bought' if act.startswith('B') else 'sold'} {qtxt} shares of {sym} at ₹{(x['_p'] or 0):,.2f} (₹{val:,.1f} Cr) in a {kind.lower()}"})
    return out


# ------------------------------------------------------------------ the store
def _key(it):
    return hashlib.md5(((it.get("u") or "") + "|" + it["t"].lower()).encode()).hexdigest()[:14]


def load_store(data_dir):
    p = os.path.join(data_dir, "news_store.json")
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {"items": {}}


def save_store(data_dir, store):
    with open(os.path.join(data_dir, "news_store.json"), "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"))


def bse_codes(data_dir, sess):
    """BSE scrip code -> NSE symbol, refreshed weekly (matched by ISIN)."""
    p = os.path.join(data_dir, "bse_codes.json")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 7 * 86400:
        try:
            return json.load(open(p))
        except Exception:
            pass
    out = {}
    try:
        hdr = dict(UA, Referer="https://www.bseindia.com/", Origin="https://www.bseindia.com")
        r = sess.get("https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?Group=&Scripcode=&industry=&segment=Equity&status=Active", headers=hdr, timeout=60)
        data = r.json()
        if isinstance(data, dict):
            data = data.get("Table") or next((v for v in data.values() if isinstance(v, list)), [])
        e = sess.get("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", headers=UA, timeout=30)
        el = pd.read_csv(io.BytesIO(e.content))
        el.columns = [c.strip().upper() for c in el.columns]
        isin_sym = dict(zip(el["ISIN NUMBER"].astype(str).str.strip(), el["SYMBOL"].astype(str).str.strip()))
        for rec in data:
            code = str(rec.get("SCRIP_CD") or rec.get("ScripCode") or "")
            sym = isin_sym.get(str(rec.get("ISIN_NUMBER") or rec.get("ISIN") or "").strip())
            if code and sym:
                out[code] = sym
        if len(out) > 1000:
            json.dump(out, open(p, "w"))
    except Exception as ex:
        print("[news] bse codes:", type(ex).__name__, ex, flush=True)
    return out


def collect(data_dir, cfg_dir, names, log=print):
    """Fetch all sources, classify new items, merge into the store. Returns (store, per-source report)."""
    sess = requests.Session()
    store = load_store(data_dir)
    items = store.setdefault("items", {})
    match = build_matcher(names)
    codes = bse_codes(data_dir, sess)
    report = []
    investors = load_investors(cfg_dir)
    srcs = list(load_sources(cfg_dir))
    famous = [d["al"][0] for d in investors if d["grp"] == "Famous investor"]
    for i in range(0, len(famous), 6):                 # news searches for the famous names, six per search
        q = requests.utils.quote("(" + " OR ".join(f'"{a}"' for a in famous[i:i + 6]) + ") (stake OR buys OR sells OR acquires OR holding) when:30d")
        srcs.append((f"Investor watch {i // 6 + 1}", "rss", f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en", "company"))
    q = requests.utils.quote('("bulk deal" OR "block deal" OR "picks up stake" OR "buys stake" OR "sells stake" OR "offloads stake") NSE when:7d')
    srcs.append(("Investor watch: big deals", "rss", f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en", "company"))
    for name, kind, url, scope in srcs:
        t0 = time.time()
        try:
            got = fetch_bse(name, url, scope, sess) if kind == "bse" else fetch_rss(name, url, scope, sess)
            new = 0
            for it in got:
                k = _key(it)
                if k in items:
                    continue
                if name.startswith("Investor watch") and not investor_of(it["t"] + ". " + it.get("s", ""), investors) and not DEAL_W.search(it["t"]):
                    continue                            # the news search is loose: keep only items that name the investor
                if is_noise(name, it["t"]):
                    continue                            # PIB political / cultural notes, BBC lifestyle stories
                text = it["t"] + ". " + it.get("s", "")
                typ, d, meaning, check = classify(text + (" " + it.get("sub", "") if it.get("sub") else ""), it["t"])
                syms, bse = [], False
                if it.get("code") and codes.get(it["code"]):
                    syms, bse = [codes[it["code"]]], True
                if not syms:
                    syms = clean_syms(match(it.get("co", "") + " " + it["t"]) or match(text), text, typ)
                w = it.get("w") or datetime.now(IST)
                items[k] = {"t": it["t"][:300], "s": it.get("s", "")[:300], "u": it.get("u", ""), "src": name, "scope": scope,
                            "w": w.strftime("%Y-%m-%d %H:%M"), "type": typ, "d": d, "mean": meaning, "check": check,
                            "syms": syms, "amt": amount_cr(text), "sec": sector_view(text), "co": it.get("co", ""),
                            "bse": bse, "cat": (it.get("cat") or "") + (" / " + it["sub"] if it.get("sub") else "")}
                new += 1
            report.append({"src": name, "ok": True, "got": len(got), "new": new, "sec": round(time.time() - t0, 1)})
            log(f"[news] {name}: {len(got)} items, {new} new")
        except Exception as ex:
            report.append({"src": name, "ok": False, "err": f"{type(ex).__name__}: {str(ex)[:120]}"})
            log(f"[news] {name}: failed ({type(ex).__name__}: {str(ex)[:120]})")
        time.sleep(0.3)
    for k in [k for k, v in items.items() if v["src"].startswith("Investor watch") and not investor_of(v["t"] + ". " + v.get("s", ""), investors) and not DEAL_W.search(v["t"])]:
        items.pop(k)
    for k in [k for k, v in items.items() if is_noise(v.get("src"), v["t"])]:
        items.pop(k)
    reread(store, names)                               # re-read old items with today's rules
    moves = store.setdefault("moves", {})            # kept for a year: what big investors bought or sold
    for k, v in items.items():
        text = v["t"] + ". " + v.get("s", "")
        n = investor_of(text, investors)
        if n and (DEAL_W.search(text) or move_action(text) != "Mentioned"):
            moves[k] = {"inv": n["name"], "grp": n["grp"], "act": move_action(text), "kind": "News", "t": v["t"], "u": v.get("u", ""),
                        "w": v["w"], "syms": v.get("syms", []) or (moves.get(k) or {}).get("syms", []), "src": v["src"]}
        elif not n and v["src"].startswith("Investor watch") and DEAL_W.search(text) and v.get("syms"):
            moves[k] = {"inv": "Big deal (news)", "grp": "Deal news", "act": move_action(text), "kind": "News", "t": v["t"], "u": v.get("u", ""),
                        "w": v["w"], "syms": v.get("syms", []), "src": v["src"]}
    try:
        deals = fetch_deals(sess, investors, log)
        for dl in deals:
            moves.setdefault(hashlib.md5((dl["t"] + dl["w"]).encode()).hexdigest()[:14], dl)
        report.append({"src": "NSE bulk & block deals", "ok": True, "got": len(deals), "new": len(deals)})
        log(f"[news] NSE bulk & block deals: {len(deals)} investor-sized trades")
    except Exception as ex:
        report.append({"src": "NSE bulk & block deals", "ok": False, "err": f"{type(ex).__name__}: {str(ex)[:120]}"})
    ycut = (datetime.now(IST) - timedelta(days=365)).strftime("%Y-%m-%d")
    store["moves"] = {k: v for k, v in moves.items() if v["w"][:10] >= ycut}
    cut = (datetime.now(IST) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    store["items"] = {k: v for k, v in items.items() if v["w"][:10] >= cut}
    store["report"] = report
    store["fetched"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    save_store(data_dir, store)
    return store


# ------------------------------------------------------------------ what the page gets
def build(store, days=7, cap=1500):
    """Turn the store into docs/data/news.json: items of the last `days` days (routine filings counted, not listed),
    plus a per-stock tally so the page can rank 'good news + strong chart'."""
    cut = (datetime.now(IST) - timedelta(days=days)).strftime("%Y-%m-%d")
    rows, routine, noise = [], 0, 0
    for v in store.get("items", {}).values():
        if v["w"][:10] < cut:
            continue
        if is_noise(v.get("src"), v.get("t")):
            noise += 1
            continue
        if v.get("type") == "Routine filing":
            routine += 1
            continue
        if v.get("type") is None and not v.get("syms") and v.get("scope") == "company":
            continue                                    # unreadable filing of an unknown company: noise
        lab = "pos" if v.get("d") == 1 else "neg" if v.get("d") == -1 else "neu" if v.get("d") == 0 else "rev"
        if v.get("type") is None and not v.get("syms") and not v.get("sec"):
            lab = "neu"                                  # general news that names no listed company
        if lab == "neu" and v.get("sec"):
            ups = any(x["up"] for x in v["sec"]); downs = any(x["down"] for x in v["sec"])
            lab = "neu"
        if v.get("d") is None and v.get("sec"):
            lab = "sec"                                  # macro news that moves sectors
        rows.append({"t": v["t"], "s": v.get("s", "")[:220], "u": v.get("u", ""), "src": v["src"], "w": v["w"], "l": lab,
                     "ty": v.get("type") or "", "m": v.get("mean", ""), "c": v.get("check", ""), "y": v.get("syms", []),
                     "a": v.get("amt"), "sec": v.get("sec", []), "co": v.get("co", ""), "sc": v.get("scope", ""),
                     "du": DURATION.get(v.get("type") or "", "Cyclical" if v.get("sec") and v.get("d") is None else "")})
    rows.sort(key=lambda r: r["w"], reverse=True)
    rows = rows[:cap]
    tally = {}
    for r in rows:
        for s in r["y"]:
            t = tally.setdefault(s, {"pos": 0, "neg": 0, "n": 0, "types": []})
            t["n"] += 1
            if r["l"] == "pos":
                t["pos"] += 1
            elif r["l"] == "neg":
                t["neg"] += 1
            if r["ty"] and r["ty"] not in t["types"]:
                t["types"].append(r["ty"])
    mv, seen, deals, dup = [], set(), {}, 0
    for m in sorted(store.get("moves", {}).values(), key=lambda m: (m["w"][:10], m.get("kind") != "News", len(m["t"])), reverse=True):
        if m.get("kind") == "News":                      # many papers report the same deal: show it once a day
            key = (m["inv"], tuple(sorted(m.get("syms") or [])) or m["t"][:40], m["w"][:10])
            if key in seen:
                continue
            seen.add(key)
        elif m.get("kind") in ("Bulk deal", "Block deal"):
            # NSE lists a large block trade in BOTH the bulk and the block file: same date, stock, client, side and value = one trade
            who = re.split(r" (?:bought|sold) ", m.get("t", ""), maxsplit=1)[0].strip().lower()
            key = (m["w"][:10], tuple(m.get("syms") or []), who, m.get("act"), m.get("val"))
            if key in deals:
                deals[key]["kind"] = "Block + bulk deal"
                dup += 1
                continue
            m = dict(m)
            deals[key] = m
        mv.append(m)
    mv = mv[:600]
    return {"fetched": store.get("fetched", ""), "items": rows, "tally": tally, "routine": routine, "noise": noise, "dup_deals": dup,
            "report": store.get("report", []), "days": days, "moves": mv}


def sample(names):
    """Made-up items for testing the page layout (used with --sample)."""
    syms = list(names)[:40]
    tpl = [("{c} bags Rs 850 crore order from Indian Railways", "company"),
           ("{c} commissions new plant, doubles capacity", "company"),
           ("{c} board approves demerger of its power business", "company"),
           ("{c} Q2 net profit jumps 48% on strong margins", "company"),
           ("{c}: CFO resigns citing personal reasons", "company"),
           ("USFDA issues warning letter to {c} unit", "company"),
           ("{c} raises FY27 revenue guidance to 25% growth", "company"),
           ("{c} promoters sell 3% stake via block deal", "company"),
           ("{c}: Closure of trading window", "company"),
           ("{c} announces investor meet schedule", "company")]
    macro = ["Crude oil prices slump 4% on supply glut", "RBI keeps repo rate unchanged, cuts CRR", "Rupee falls to record low against dollar",
             "Defence Acquisition Council approves proposals worth Rs 79,000 crore", "Government extends PLI scheme for electronics"]
    store = {"items": {}, "fetched": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
             "report": [{"src": "Sample", "ok": True, "got": 60, "new": 60, "sec": 0.1}]}
    now = datetime.now(IST)
    for i, s in enumerate(syms):
        t, scope = tpl[i % len(tpl)]
        title = t.format(c=names[s] or s)
        typ, d, m, c = classify(title)
        store["items"]["s%d" % i] = {"t": title, "s": "", "u": "https://www.bseindia.com/corporates/ann.html", "src": "Sample",
                                      "scope": scope, "w": (now - timedelta(hours=i * 3)).strftime("%Y-%m-%d %H:%M"), "type": typ,
                                      "d": d, "mean": m, "check": c, "syms": [s], "amt": amount_cr(title), "sec": [], "co": names[s]}
    for j, (s_, act) in enumerate(list(zip(syms[:3], ["acquires additional 1.5 lakh shares", "raises stake to 7.3%", "trims stake to 6.3%"]))):
        title = f"3P Investment Managers {act} in {names[s_] or s_}"
        store.setdefault("moves", {})[f"mv{j}"] = {"inv": "3P Investment (Prashant Jain)", "grp": "Famous investor", "kind": "News", "act": move_action(title), "t": title, "u": "", "src": "Sample",
                                                    "w": (now - timedelta(days=j * 9)).strftime("%Y-%m-%d %H:%M"), "syms": [s_]}
    for j, title in enumerate(macro):
        typ, d, m, c = classify(title)
        store["items"]["m%d" % j] = {"t": title, "s": "", "u": "", "src": "Sample", "scope": "macro",
                                      "w": (now - timedelta(hours=j * 5)).strftime("%Y-%m-%d %H:%M"), "type": typ, "d": d, "mean": m,
                                      "check": c, "syms": [], "amt": amount_cr(title), "sec": sector_view(title), "co": ""}
    return store
