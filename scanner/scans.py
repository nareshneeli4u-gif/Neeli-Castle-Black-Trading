"""The Scans hub, the search index and the one-page profile of every stock.

build() returns
  scans    : list of screens, each {id, name, cat, desc, icon, rows: [{s, note, tags, plan?}]}
  profiles : {symbol: everything the stock page shows}
  bars     : {"d": [dates], "s": {symbol: [o, h, l, c, v, e21, e50]}}  (last BARS sessions)
  index    : [[symbol, name, group], ...] for the search box
"""
import numpy as np
import pandas as pd

BARS = 125


def r1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, d)


def _num(x, d=2):
    return r1(x, d)


CHECKS = [
    ("stage2", "Stage 2 uptrend"), ("rs", "RS 80 or more"), ("focus", "In a focus industry or theme"),
    ("ext", "Not extended"), ("high", "Within 15% of 52-week high"), ("tight", "Tight last 10 days"),
    ("sellers", "No heavy selling"), ("chase", "Not a chase"), ("liq", "Liquid (₹10 Cr+/day)"), ("smooth", "Smooth trend"),
]


def build(x):
    c, o, h, l, v = x["c"], x["o"], x["h"], x["l"], x["v"]
    e10, e21, e50, s50, s150 = x["e10"], x["e21"], x["e50"], x["s50"], x["s150"]
    v50, hi52, lo52 = x["v50"], x["hi52"], x["lo52"]
    M, syms, names, dates, T = x["M"], x["syms"], x["names"], x["dates"], x["T"]
    AP = x["AP"]
    group_of, themes_of = AP.get("group_of", {}), AP.get("themes_of", {})
    focus_ind, focus_th = set(AP["focus"].get("industry", [])), set(AP["focus"].get("theme", []))
    rs_prev = x["rs_prev"].reindex(syms)

    rngp = (h - l) / c * 100                                            # daily range in %
    dn_heavy = ((c < c.shift(1)) & (v > v50 * 1.5)).iloc[-20:].sum()

    scans = []

    def add(sid, name, cat, icon, desc, rows):
        scans.append({"id": sid, "name": name, "cat": cat, "icon": icon, "desc": desc, "rows": rows})

    def row(s, note="", tags=None, plan=None):
        d = {"s": s, "note": note, "tags": tags or []}
        if plan:
            d["plan"] = {k: _num(plan.get(k)) for k in ("entry", "stop", "t2", "t3") if plan.get(k) is not None}
        return d

    # ---------------------------------------------------------------- new: tight coil
    tight = []
    rng_avg50 = rngp.iloc[-55:-5].mean()
    for s in syms:
        r = M.loc[s]
        if pd.isna(r["e21"]) or pd.isna(r["e50"]) or T < 60:
            continue
        e21_up = e21[s].iloc[-1] > e21[s].iloc[-11]
        trend = (r["stage2"] or (r["close"] > r["e21"] > r["e50"])) and e21_up
        if not trend or r["r63"] < 15:
            continue
        ext = (r["close"] / r["e21"] - 1) * 100
        if not (-1.0 <= ext <= 6.0):
            continue
        hh, ll = h[s].iloc[-5:].max(), l[s].iloc[-5:].min()
        box = (hh - ll) / r["close"] * 100
        avg_d = rngp[s].iloc[-5:].mean()
        normal = rng_avg50[s]
        if pd.isna(normal) or normal <= 0:
            continue
        if not (avg_d <= normal * 0.7 and box <= max(4.0, normal * 2.2)):
            continue
        if r["vdry5"] > 0.95:
            continue
        hi20 = h[s].iloc[-20:].max()
        if r["close"] < hi20 * 0.92:
            continue
        n_tight = 0
        for k in range(1, 11):
            if rngp[s].iloc[-k] <= normal * 0.75:
                n_tight += 1
            else:
                break
        plan = {"entry": hh * 1.002, "stop": ll * 0.995}
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"])
        plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        sc = (normal / max(avg_d, 0.1)) * 10 + (1 - r["vdry5"]) * 20 + n_tight * 3 + (r["rs"] or 0) / 5
        tight.append((sc, row(s, f"{n_tight} tight day{'s' if n_tight != 1 else ''} in a {box:.1f}% box (normal day {normal:.1f}%), "
                                 f"volume {r['vdry5']:.1f}× normal, {ext:+.1f}% from the 21 EMA after +{r['r63']:.0f}% in 3 months",
                                 ["Tight coil"], plan)))
    tight.sort(key=lambda z: -z[0])
    add("tight", "Tight coil", "Swing", "≋", "Tiny candles on a rising 21 EMA after a strong run, volume drying up: the spring is wound.",
        [t[1] for t in tight[:60]])

    # ---------------------------------------------------------------- new: second leg (study of winners)
    winners = []
    W = min(len(c), 150)
    cc = c.iloc[-W:]
    for s in syms:
        r = M.loc[s]
        if pd.isna(r["e21"]) or pd.isna(r["e50"]):
            continue
        col = cc[s].values
        if np.isnan(col[-1]) or len(col) < 60:
            continue
        lowroll = pd.Series(col).rolling(35, min_periods=20).min().values
        gain = col / lowroll - 1
        upto = len(col) - 15                       # the burst must be at least 3 weeks old
        if upto <= 40 or np.all(np.isnan(gain[:upto])):
            continue
        i_pk = int(np.nanargmax(gain[:upto]))
        g = gain[i_pk]
        if not (g >= 0.6):
            continue
        peak = np.nanmax(col[i_pk:])
        i_top = i_pk + int(np.nanargmax(col[i_pk:]))
        if len(col) - 1 - i_top < 10:              # still making new highs every day: not a rest yet
            continue
        after = col[i_top:]
        dd = (np.nanmin(after) / peak - 1) * 100
        now_off = (col[-1] / peak - 1) * 100
        e21_up = e21[s].iloc[-1] > e21[s].iloc[-11]
        if dd < -30 or now_off < -8 or not (r["close"] > r["e21"] and r["close"] > r["e50"] and e21_up):
            continue
        rest = len(col) - 1 - i_top
        winners.append((g * 100 - now_off, row(s, f"+{g * 100:.0f}% burst ({dates[-W + i_pk].strftime('%b')}), rested {rest} days "
                                                   f"with a {abs(dd):.0f}% dip, now {abs(now_off):.1f}% below the high, above rising 21 & 50 EMA",
                                                   ["Second leg"])))
    winners.sort(key=lambda z: -z[0])
    add("winners", "Second leg (study of winners)", "Swing", "⇈",
        "Stocks that made a big burst (+60% or more), rested calmly above rising 21 & 50 EMAs, and are back near the high: leaders setting up again.",
        [w[1] for w in winners[:50]])

    # ---------------------------------------------------------------- Tight-spot VCP (Pierpont / @VCPScanner) + Schaap ADX
    # Wilder DMI(13, 8) for every stock
    up, dn = h.diff(), -l.diff()
    pdm = up.where((up > dn) & (up > 0), 0.0)
    mdm = dn.where((dn > up) & (dn > 0), 0.0)
    tr = np.maximum(h - l, np.maximum((h - c.shift(1)).abs(), (l - c.shift(1)).abs()))
    atr13 = tr.ewm(alpha=1 / 13, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / 13, adjust=False).mean() / atr13
    mdi = 100 * mdm.ewm(alpha=1 / 13, adjust=False).mean() / atr13
    adx = (100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)).ewm(alpha=1 / 8, adjust=False).mean()
    sma10 = c.rolling(10).mean()
    s200 = x.get("s200")
    mk = x.get("market_gate")              # (True/False/None, text)
    gate_txt = f" Market gate: {mk[1]}." if mk else ""

    def tick(p):
        return round(round(p / 0.05) * 0.05, 2)

    vcp, adxp, adxt = [], [], []
    for s in syms:
        r = M.loc[s]
        if len(c) < 200 or pd.isna(r["e21"]):
            continue
        cl, hs, ls = c[s].values, h[s].values, l[s].values
        n = len(cl)
        a_now, a_prev = adx[s].iloc[-1], adx[s].iloc[-2]
        p_now, m_now = pdi[s].iloc[-1], mdi[s].iloc[-1]
        adx_ok = bool(p_now > m_now and p_now > 25 and a_now > 15 and a_now > a_prev)
        # --- Tight-spot VCP
        liq = r["close"] > 100 and v50[s].iloc[-1] >= 2e5 and r["turn"] >= 20
        trend = s200 is not None and pd.notna(s200[s].iloc[-1]) and s50[s].iloc[-1] > s200[s].iloc[-1] and r["close"] > s50[s].iloc[-1]
        if liq and trend and n >= 260:
            win = hs[n - 126:n - 59]
            if len(win) and not np.all(np.isnan(win)):
                j = int(np.nanargmax(win)); bpos = n - 126 + j; base_high = win[j]
                hi52v = np.nanmax(hs[-252:])
                prior_low = np.nanmin(ls[max(0, bpos - 126):bpos]) if bpos > 0 else np.nan
                since_low = np.nanmin(ls[bpos:])
                h10, l10 = np.nanmax(hs[-10:]), np.nanmin(ls[-10:])
                box = (h10 - l10) / r["close"] * 100
                if (base_high >= 0.95 * hi52v and pd.notna(prior_low) and base_high >= 1.30 * prior_low and since_low >= 0.65 * base_high
                        and r["close"] >= 0.85 * base_high and h10 <= 0.97 * base_high and box <= 10):
                    trig, stop = tick(h10 * 1.001), tick(l10)
                    lim = tick(min(base_high - 0.05, stop / 0.92))
                    if stop < trig <= lim:
                        risk = (trig - stop) / trig * 100
                        rsv = 0.4 * (cl[-1] / cl[-64] - 1) + 0.6 * (cl[-1] / cl[-127] - 1) if n > 127 else 0
                        tags = ["Tight-spot VCP"] + (["ADX ✓"] if adx_ok else [])
                        plan = {"entry": trig, "stop": stop, "t2": tick(trig * 1.10), "t3": tick(trig * 1.20)}
                        vcp.append((rsv, row(s, f"10-day box {box:.1f}% tucked {(1 - h10 / base_high) * 100:.1f}% under the base high ₹{base_high:,.2f}; "
                                                f"buy-stop ₹{trig:,.2f}, limit ₹{lim:,.2f}, stop ₹{stop:,.2f} ({risk:.1f}% risk); "
                                                f"ADX {a_now:.0f}, +DI {p_now:.0f}, -DI {m_now:.0f}", tags, plan)))
        # --- ADXpress: momentum emergence (20-day high, +DI thrust, ADX waking up, 2-5 bar pause near the 5/10 SMA)
        if n > 30 and r["turn"] >= 5:
            hi20 = pd.Series(hs).rolling(20).max().values
            made = [k for k in range(2, 7) if hs[-k] >= hi20[-k] - 1e-9]       # a 20-day high 2-6 bars ago
            pause_ok = bool(made) and hs[-1] < np.nanmax(hs[-7:-1]) and abs(cl[-1] / sma10[s].iloc[-1] - 1) <= 0.03
            if pause_ok and r["close"] > r["e50"] and pdi[s].iloc[-6:].max() > 25 and p_now > m_now and a_now > 15 and a_now > adx[s].iloc[-4]:
                k = made[0]; ph, pl_ = np.nanmax(hs[-k:]), np.nanmin(ls[-k:])
                plan = {"entry": tick(ph * 1.001), "stop": tick(pl_ * 0.995)}
                plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                adxp.append((r["rs"] or 0, row(s, f"20-day high {k - 1} bar{'s' if k > 2 else ''} ago, now pausing near the 10 SMA; "
                                                  f"+DI {p_now:.0f} over -DI {m_now:.0f}, ADX {a_now:.0f} rising", ["ADXpress"], plan)))
        # --- ADXtender: trend continuation (ADX was > 25, cools off, -DI stays below +DI, dip to the 21 EMA)
        if n > 30 and r["turn"] >= 5:
            a10 = adx[s].iloc[-11:]
            cool = a10.max() > 25 and a_now < adx[s].iloc[-4]
            di_ok = bool((mdi[s].iloc[-10:] < pdi[s].iloc[-10:]).all())
            touch = np.nanmin(ls[-3:]) <= e21[s].iloc[-1] * 1.02 and cl[-1] >= e21[s].iloc[-1] * 0.98
            if cool and di_ok and touch and r["close"] > r["e50"] and r["stage2"] and (r["rs"] or 0) >= 70:
                plan = {"entry": tick(hs[-1] * 1.001), "stop": tick(min(np.nanmin(ls[-3:]), e21[s].iloc[-1]) * 0.99)}
                plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                adxt.append((r["rs"] or 0, row(s, f"Trend ADX peaked {a10.max():.0f}, now cooling to {a_now:.0f}; -DI never crossed +DI; "
                                                  f"dipped to the 21 EMA. Buy only when price turns up over ₹{plan['entry']:,.2f}", ["ADXtender"], plan)))
    vcp.sort(key=lambda z: -z[0]); adxp.sort(key=lambda z: -z[0]); adxt.sort(key=lambda z: -z[0])
    add("tightspot", "Tight-spot VCP (buy tight, sell loose)", "Swing", "◳",
        "Pierpont / @VCPScanner rules: a 3–6 month base whose high is near the 52-week high, after a 30%+ run, no deeper than 35%; "
        "now a quiet 10-day box (≤10%) tucked 3%+ under the base high. Buy-stop at the box top, stop at the box low, max ~8% risk. "
        "Exit: sell 3/4 at +10%, trail 1/4 until a close below the 50 SMA, sell all after 20 days if +10% never came. "
        "Liquidity: price ₹100+, 2 lakh shares and ₹20 Cr a day. 'ADX ✓' = Schaap's DMI(13,8) also confirms. Earnings filter not applied (no earnings data)." + gate_txt,
        [v_[1] for v_ in vcp[:40]])
    add("adxpress", "ADXpress (momentum emergence)", "Swing", "⇡",
        "Schaap's ADXcellence: a fresh 20-day high, +DI above 25 and above -DI, ADX over 15 and rising, then a 2–5 bar pause near the 10 SMA. "
        "Buy when price breaks the pause high; stop under the pause low.", [v_[1] for v_ in adxp[:50]])
    add("adxtender", "ADXtender (trend continuation)", "Swing", "⇢",
        "Schaap's ADXcellence: an established trend (ADX was above 25) pulls back to the 21 EMA while ADX cools and -DI never crosses above +DI. "
        "Buy when price turns back up over the day's high.", [v_[1] for v_ in adxt[:50]])

    # ---------------------------------------------------------------- institutional footprint + sellers dried up
    # Learned from SFCTECH, PARASHLTH, AARTIDRUGS, SIGACHI, SAILIFE, MOLBIO, MOTILALOFS, RAYMOND, AONESTEELS:
    #  1 footprint  : a big-volume up day (2.5x+ normal, close in the upper half) in the last 3-60 sessions
    #  2 no sellers : since then no heavy-volume down day; red days on light volume
    #  3 dry-up     : the last 5 days the quietest (<= 0.65x normal), last 10 <= 0.85x
    #  4 holding    : never below the footprint day's low; closing within 8% under the resistance
    #  5 tight      : last 5 days in a small box, lows rising
    #  6 riding     : on or above a rising 10 / 21 EMA, above the 50 EMA (new listings excused)
    vavg_all = v.rolling(50, min_periods=12).mean().shift(1)
    rng_pct = (h - l) / c * 100
    acc, wake = [], []
    for s in syms:
        r = M.loc[s]
        if r["turn"] < 5:
            continue
        cl, op, hs, ls, vs = c[s].values, o[s].values, h[s].values, l[s].values, v[s].values
        va = vavg_all[s].values
        n = len(cl)
        if n < 25 or np.isnan(cl[-1]):
            continue
        e10v, e21v, e50v = e10[s].iloc[-1], e21[s].iloc[-1], e50[s].iloc[-1]
        # ---- volume wakes up (PRANAV type): first big volume after many quiet days, closing over the 21 EMA
        if not np.isnan(va[-1]) and va[-1] > 0:
            quiet = np.nanmean(vs[-16:-1]) / va[-1]
            rg = hs[-1] - ls[-1]
            up = cl[-1] / cl[-2] - 1
            if (vs[-1] >= 3 * va[-1] and quiet <= 0.8 and up >= 0.03 and rg > 0 and (cl[-1] - ls[-1]) / rg >= 0.6
                    and pd.notna(e21v) and cl[-1] > e21v and cl[-2] <= e21[s].iloc[-2] * 1.03):
                plan = {"entry": tick(hs[-1] * 1.002), "stop": tick(ls[-1] * 0.995)}
                plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
                wake.append((vs[-1] / va[-1] * (1 - quiet), row(s, f"Volume {vs[-1] / va[-1]:.1f}× normal after 15 quiet days ({quiet:.1f}×); up {up * 100:.1f}% and closed "
                                                                       f"{(cl[-1] / e21v - 1) * 100:+.1f}% over the 21 EMA", ["Volume wakes up"], plan)))
        # ---- footprints in the last 3-60 sessions
        fps = []
        for i in range(max(1, n - 61), n - 2):
            if np.isnan(va[i]) or va[i] <= 0 or np.isnan(cl[i]):
                continue
            rg = hs[i] - ls[i]
            if vs[i] >= 2.5 * va[i] and cl[i] > cl[i - 1] and rg > 0 and (cl[i] - ls[i]) / rg >= 0.5:
                fps.append(i)
        if not fps:
            continue
        j = max(fps, key=lambda i: vs[i] / va[i])           # the strongest footprint
        last_fp = fps[-1]
        base_v = va[j]
        mult = vs[j] / base_v
        hv_year = vs[j] >= np.nanmax(vs[max(0, n - 250):n])   # highest volume in a year (HVY)
        # 2 no sellers
        ca, prev, va_ = cl[j + 1:], cl[j:n - 1], vs[j + 1:]
        red = ca < prev
        drop = ca / prev - 1
        if np.any(red & (va_ > 1.5 * base_v) & (drop <= -0.02)):
            continue
        red_v = va_[red].mean() / base_v if red.any() else 0.0
        if red_v > 0.9:
            continue
        # 3 dry-up
        d5, d10 = np.nanmean(vs[-5:]) / base_v, np.nanmean(vs[-10:]) / base_v
        if d5 > 0.65 or d10 > 0.85:
            continue
        # 4 holding
        if np.nanmin(ls[j + 1:]) < ls[j] * 0.99:
            continue
        res = np.nanmax(hs[max(0, n - 61):n - 1])            # resistance: the high of the base
        off = (cl[-1] / res - 1) * 100
        if off < -8 or off > 2:
            continue
        # 5 tight, lows rising
        box5 = (np.nanmax(hs[-5:]) - np.nanmin(ls[-5:])) / cl[-1] * 100
        normal = np.nanmean(rng_pct[s].values[-40:-5]) if n > 45 else np.nanmean(rng_pct[s].values[:-5])
        if np.isnan(normal) or box5 > max(6.0, 2.5 * normal):
            continue
        hl = np.nanmin(ls[-5:]) >= np.nanmin(ls[-15:-5]) * 0.99 if n > 15 else True
        if not hl:
            continue
        # 6 riding the EMAs
        if pd.notna(e21v) and (cl[-1] < e21v * 0.99 or e21v < e21[s].iloc[-6] * 0.995):
            continue
        if pd.notna(e50v) and cl[-1] < e50v:
            continue
        on10 = pd.notna(e10v) and cl[-1] >= e10v * 0.99
        # score (out of 100)
        sc = (min(mult, 8) / 8 * 20 + (10 if hv_year else 0) + (1 - min(d5, 1)) * 20 + (1 - min(red_v, 1)) * 10
              + (8 + off) / 8 * 15 + max(0, 1 - box5 / max(6.0, 2.5 * normal)) * 10 + (5 if on10 else 0)
              + (r["rs"] or 0) / 100 * 10 + (5 if len(fps) >= 2 else 0))
        tight_lo = np.nanmin(ls[-5:])
        entry = res * 1.002 if off >= -4 else np.nanmax(hs[-5:]) * 1.002
        plan = {"entry": tick(entry), "stop": tick(max(tight_lo, ls[j]) * 0.995)}
        if plan["entry"] <= plan["stop"]:
            continue
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        grade = "A+" if sc >= 72 else "A" if sc >= 60 else "B"
        tags = [f"Grade {grade}", "Footprint"] + (["Highest volume in a year"] if hv_year else []) + ([f"{len(fps)} footprints"] if len(fps) >= 2 else [])
        acc.append((sc, row(s, f"Score {sc:.0f}/100. Footprint {dates[j - n].strftime('%d %b')}: {mult:.1f}× volume up-day"
                               f"{' (highest in a year)' if hv_year else ''}. Since: no heavy selling (red days {red_v:.1f}×), "
                               f"last 5 days {d5:.1f}× volume, held above the footprint low, lows rising, 5-day box {box5:.1f}%"
                               f"{', riding the 10 EMA' if on10 else ''}. {abs(off):.1f}% {'under' if off < 0 else 'over'} resistance ₹{res:,.2f}",
                               tags, plan)))
    acc.sort(key=lambda z: -z[0])
    wake.sort(key=lambda z: -z[0])
    add("sellers_dry", "Sellers dried, institutions in (high probability)", "Swing", "◉",
        "All six must be true: (1) an institutional footprint: an up-day on 2.5×+ volume in the last 3 months; (2) no heavy-volume selling since; "
        "(3) the last 5 days the quietest (≤0.65× volume); (4) price never broke the footprint low and sits within 8% of resistance; "
        "(5) a tight 5-day box with rising lows; (6) on a rising 10/21 EMA, above the 50 EMA. Scored out of 100 and graded A+ / A / B, best first. "
        "Buy on a move over resistance with volume; stop under the 5-day low.",
        [z[1] for z in acc[:40]])
    add("vol_wake", "Volume wakes up", "Swing", "⚡",
        "The first big-volume day (3×+) after 15 quiet days, closing strongly above the 21 EMA (PRANAV type). Often the start of a move. "
        "Buy above today's high, stop under today's low.", [z[1] for z in wake[:40]])

    # ---------------------------------------------------------------- "3 Patti" style (rebuilt from Screeningmantis' columns)
    # What all 15 of their 08-Dec-2026 picks share:
    #   card 1  trend   : price above the 10, 20, 50 (and 200) EMA, 0-22% above the 20 EMA, 10 EMA crossed above 20 EMA in the last ~25 days
    #   card 2  breakout: first close above the latest swing (fractal) high on 2x+ volume in the last 1-8 sessions, still holding
    #   card 3  rest    : today's volume at or below the 9-day average, RSI 50+, price at or above the daily pivot (PP)
    from .rotation import rsi14
    ema20 = c.ewm(span=20, adjust=False).mean()
    ema200 = c.ewm(span=200, adjust=False, min_periods=150).mean()
    rsi = rsi14(c)
    rsi_ma_ = rsi.rolling(14).mean()
    lvl_ind = {d["name"]: d for d in AP["levels"].get("industry", [])}
    lvl_th = {d["name"]: d for d in AP["levels"].get("theme", [])}
    lvl_sec = {d["name"]: d for d in AP["levels"].get("sector", [])}
    n_ind_ = max(1, len(lvl_ind))
    import re as _re
    etf = _re.compile(r"(BEES|ETF|IETF|NIFTY|SENSEX|SML\d|MID\d|LIQUID|GILT|GOLD\d|SILVER\d)")
    patti = []
    for s in syms:
        r = M.loc[s]
        nm = names.get(s, "")
        if r["turn"] < 3 or etf.search(s) or "ETF" in nm.upper() or "FUND" in nm.upper():
            continue
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        n = len(cl)
        if n < 40 or np.isnan(cl[-1]):
            continue
        E10, E20, E50 = e10[s].values, ema20[s].values, e50[s].values
        E200 = ema200[s].iloc[-1]
        # card 1: trend
        if not (cl[-1] > E10[-1] and cl[-1] > E20[-1] and cl[-1] > E50[-1]) or E10[-1] <= E20[-1]:
            continue
        if pd.notna(E200) and cl[-1] < E200:
            continue
        f20 = (cl[-1] / E20[-1] - 1) * 100
        if f20 > 21:
            continue
        cross = None
        for k in range(0, 30):
            if E10[-2 - k] <= E20[-2 - k]:
                cross = k + 1
                break
        # (the 10x20 cross age is shown, not required)
        # card 2: a breakout CANDLE in the last 1-8 sessions: up 5%+ that day on 2x+ the 20-day volume,
        # closing above the prior 10-day high (their "BO gain" is 6-20% and "BO vol" 2x+ for all 15 picks of 08-Dec)
        bo = None
        for k in range(2, 6):            # skip yesterday: their picks all broke out 2+ sessions ago
            i = n - 1 - k
            if i < 25:
                break
            av = np.nanmean(vs[i - 20:i])
            dchg = cl[i] / cl[i - 1] - 1
            lvl = np.nanmax(hs[i - 10:i])
            if av > 0 and vs[i] >= 2.0 * av and dchg >= 0.05 and cl[i] > lvl:
                bo = (i, lvl, vs[i] / av)
                break
        if bo is None:
            continue
        i, lvl, bovol = bo
        bday = (cl[i] / cl[i - 1] - 1) * 100
        if cl[-1] < lvl * 0.97:
            continue
        gain = (cl[-1] / lvl - 1) * 100
        if gain > 25:
            continue
        # card 3: resting quietly, momentum healthy, above the daily pivot
        v19 = vs[-1] / np.nanmean(vs[-10:-1]) if np.nanmean(vs[-10:-1]) > 0 else 9
        if v19 > 1.15:
            continue
        rv = rsi[s].iloc[-1]
        if not (rv >= 50 and rv >= rsi_ma_[s].iloc[-1]):
            continue
        pp = (hs[-2] + ls[-2] + cl[-2]) / 3
        r1_ = 2 * pp - ls[-2]
        piv = "above R1" if cl[-1] > r1_ else "near R1" if cl[-1] >= r1_ * 0.99 else "between PP and R1"
        # booming sector?
        grp = group_of.get(s, r["sector"])
        gi = lvl_ind.get(grp) or lvl_sec.get(r["sector"])
        hot_th = [t for t in themes_of.get(s, []) if t in focus_th]
        hot = grp in focus_ind or bool(hot_th) or (gi is not None and (gi.get("money") in ("Accumulating", "Improving")) and gi["rank"] <= max(10, n_ind_ // 3))
        plan = {"entry": tick(np.nanmax(hs[-3:]) * 1.002)}
        plan["stop"] = tick(max(np.nanmin(ls[-3:]), lvl * 0.97) * 0.995)
        if plan["entry"] <= plan["stop"]:
            plan["stop"] = tick(np.nanmin(ls[-5:]) * 0.99)
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        gtxt = f"{grp} #{gi['rank']}" + (f", money {gi['money'].lower()}" if gi and gi.get("money") else "") if gi else grp
        tags = ["3 Patti"] + (["🔥 Booming sector"] if hot else [])
        patti.append((rv, hot, row(s, f"Breakout candle {dates[i - n].strftime('%d %b')}: {bday:+.1f}% on {bovol:.1f}× volume, now {gain:+.1f}% vs the breakout level; "
                                     f"10×20 EMA cross {f'{cross} days ago' if cross else 'over a month ago'}; {f20:.1f}% over the 20 EMA; RSI {rv:.0f}; "
                                     f"volume today {v19:.1f}× the 9-day average; price {piv}. Sector: {gtxt}"
                                     + (f"; hot theme {', '.join(hot_th)}" if hot_th else ""), tags, plan)))
    patti.sort(key=lambda z: -z[0])                         # RSI high to low, as Screeningmantis sorts
    live_list = [z[2]["s"] for z in patti]
    # ---- one-time self-check against Screeningmantis' 3 Patti list of 08-Dec-2026
    calib = None
    try:
        calib = _patti_calibrate(syms, M, names, c, h, l, v, e10, ema20, e50, ema200, rsi, dates, live_list)
    except Exception as ex:
        calib = {"error": f"{type(ex).__name__}: {ex}"}
    add("patti3", "3 Patti (all)", "Swing", "♠",
        "Rebuilt from the Screeningmantis '3 Patti' columns and checked against their 08-Dec list: (1) trend: above the 10/20/50/200 EMA with the 10 EMA over the 20 EMA, no more than 21% over the 20 EMA; "
        "(2) breakout candle: up 5%+ in a day on 2×+ volume, closing over the 10-day high, 2 to 5 days ago, and still holding; "
        "(3) rest: today's volume no more than ~the 9-day average, RSI 50+ and above its own 14-day average. Sorted by RSI. "
        "Not their exact code: a close copy built from what their table shows.", [z[2] for z in patti[:60]])
    add("patti3_hot", "3 Patti in booming sectors", "Swing", "♠",
        "The 3 Patti list kept only for stocks whose industry or theme is hot today: a focus industry/theme on the A+ page, "
        "or a top-ranked industry where money flow is accumulating or improving. As their own users say: strong sector first, then the stock.",
        [z[2] for z in patti if z[1]][:40])

    # ---------------------------------------------------------------- prior leg + base (MAHABANK / SBIN / INDHOTEL type)
    # "Study the prior leg first": the base is only interesting if the move before it proved demand.
    from .rotation import rsi14 as _rsi14
    rsi_all = _rsi14(c)
    va50 = v.rolling(50, min_periods=20).mean()
    legs, legscan = {}, []
    for s in syms:
        r = M.loc[s]
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        n = len(cl)
        if n < 80 or np.isnan(cl[-1]):
            continue
        # base = everything since the highest high of the last 36 sessions (today excluded, so a stock
        # breaking out of its base today - MAHABANK / INDHOTEL on 09-Dec - still shows its base)
        win = hs[n - 36:n - 1]
        top_i = n - 36 + int(np.nanargmax(win))
        top = hs[top_i]
        # the base starts where price FIRST reached the top zone (within 3% of the high), not at the last poke above it
        pk = top_i
        for j in range(n - 36, top_i + 1):
            if hs[j] >= top * 0.97:
                pk = j
                break
        base_days = n - 1 - pk
        # leg = from the lowest low in the 50 sessions before that peak, up to the peak
        lo_win = ls[max(0, pk - 50):pk + 1]
        lo = max(0, pk - 50) + int(np.nanargmin(lo_win))
        leg_days = pk - lo
        if leg_days < 5 or not ls[lo] > 0:
            legs[s] = {"grade": "Weak", "text": "no clear prior leg: the recent high came straight out of the low"}
            continue
        peak, low = top, ls[lo]
        leg_pct = (peak / low - 1) * 100
        pre = va50[s].values[lo]
        leg_vol = np.nanmean(vs[lo + 1:pk + 1]) / pre if pre and pre > 0 else np.nan
        ups = np.mean(np.diff(cl[lo:pk + 1]) > 0) * 100
        base_low = np.nanmin(ls[pk + 1:n - 1]) if base_days > 1 else peak
        retr = (peak - base_low) / (peak - low) if peak > low else 1
        base_vol = np.nanmean(vs[pk + 1:]) / np.nanmean(vs[lo + 1:pk + 1]) if base_days > 0 else np.nan
        strong = leg_pct >= 25 or (leg_pct >= 20 and leg_days <= 30)
        grade = ("Strong" if strong and (np.isnan(leg_vol) or leg_vol >= 1.2) and ups >= 50
                 else "Fair" if leg_pct >= 15 else "Weak")
        legs[s] = {"grade": grade, "pct": r1(leg_pct, 0), "days": int(leg_days), "vol": r1(leg_vol), "ups": r1(ups, 0),
                   "base_days": int(base_days), "retr": r1(retr * 100, 0), "base_vol": r1(base_vol, 2),
                   "text": f"+{leg_pct:.0f}% in {leg_days} days ({dates[lo - n].strftime('%d %b')} → {dates[pk - n].strftime('%d %b')}), "
                           f"volume {leg_vol:.1f}× normal, {ups:.0f}% up-days"
                           + (f"; base {base_days} days, gave back {retr * 100:.0f}% of the leg" if base_days > 0 else "; still making highs (no base yet)")}
        # ---- the scan: strong leg, then a constructive base close to the high
        if grade != "Strong" or not (7 <= base_days <= 35) or retr > 0.40:
            continue
        e21v = e21[s].iloc[-1]
        if pd.isna(e21v) or cl[-1] < e21v * 0.99 or e21v < e21[s].iloc[-6]:
            continue
        off = (cl[-1] / peak - 1) * 100
        if off < -8:
            continue
        broke = cl[-1] > peak
        sl_ = slice(-6, -1) if broke else slice(-5, None)          # judge tightness on the days before a breakout candle
        box5 = (np.nanmax(hs[sl_]) - np.nanmin(ls[sl_])) / cl[-2 if broke else -1] * 100
        normal = np.nanmean(((h[s] - l[s]) / c[s] * 100).values[-60:-5])
        if box5 > max(6.0, 2.5 * normal):
            continue
        if broke and (cl[-1] / peak - 1) * 100 > 6:              # already ran too far today: no chase
            continue
        rv = rsi_all[s].iloc[-1]
        if rv < 50 or r["turn"] < 5:
            continue
        plan = {"entry": tick((peak if off >= -4 and not broke else np.nanmax(hs[-5:])) * 1.002), "stop": tick(max(np.nanmin(ls[-5:]), e21v * 0.97) * 0.995)}
        if plan["entry"] <= plan["stop"]:
            plan["stop"] = tick(np.nanmin(ls[-5:]) * 0.99)
        plan["t2"] = plan["entry"] + 2 * (plan["entry"] - plan["stop"]); plan["t3"] = plan["entry"] + 3 * (plan["entry"] - plan["stop"])
        sc = leg_pct / max(leg_days, 5) * 10 + (1 - retr) * 30 + (8 + off) * 2 + (1 - min(base_vol if base_vol == base_vol else 1, 1)) * 15 + (r["rs"] or 0) / 5
        legscan.append((sc, row(s, f"Prior leg: {legs[s]['text']}. {'Breaking out of the base today' if broke else f'Now {abs(off):.1f}% under the base high ₹{peak:,.2f}'}, "
                                   f"above the rising 21 EMA, 5-day range {box5:.1f}%, RSI {rv:.0f}",
                                ["Strong prior leg"] + (["Breakout"] if broke else []), plan)))
    legscan.sort(key=lambda z: -z[0])
    add("prior_leg", "Strong prior leg + tight base", "Swing", "↗▭",
        "Study the prior leg first: a move of +20–25% or more within about 10 weeks on rising volume proves demand; then a 1.5–7 week base that "
        "gives back less than 40% of the leg, holds the rising 21 EMA and sits within 8% of the high (MAHABANK, SBIN, INDHOTEL type). "
        "Buy over the base high, stop under the last 5 days' low.", [z[1] for z in legscan[:80]])

    # ---------------------------------------------------------------- existing lists as scans
    add("aplus", "A+ setups", "Swing", "A+", "Stage 2 leaders in the hottest industries and themes that passed every check.",
        [row(d["sym"], d["label"] + " · " + (d["why"] or ""), [d["label"]], d) for d in AP["aplus"] + AP["more"]])
    add("top10", "Top 10 breakouts", "Swing", "★", "The ten most beautiful breakout setups across the market.",
        [row(d["sym"], ("Breakout today" if d["kind"] == "breakout" else "Ready at pivot") + f" · beauty {d['beauty']}", ["Top 10"], d["plan"]) for d in x["top10"]])
    for kind, name, icon, desc in (("breakout", "Breakout today", "↗", "Closed above its pivot today on strong volume."),
                                   ("ready", "Ready at pivot", "◎", "Tight and within a few % of the pivot: a buy-stop candidate."),
                                   ("pullback", "Pullback to EMA", "↘", "Leaders resting on a rising 10/21-day EMA.")):
        add(kind, name, "Swing", icon, desc, [row(d["sym"], d["why"], [name], d["plan"]) for d in x["swing"] if d["kind"] == kind])

    PN = {"falling_channel": ("Falling channel breakout", "⧄"), "rectangle": ("Rectangle breakout", "▭"), "retest": ("Breakout + retest", "↺"),
          "retest_ema": ("Retest at 50 EMA", "∽"), "launch_rest": ("Launch · Rest · Release", "⤴"), "launch_coil": ("Launch and coil (PARAS type)", "⟳")}
    for p, (name, icon) in PN.items():
        rows = [row(d["sym"], ("Forming · " if d["early"] else "") + d["note"], [name] + (["Early"] if d["early"] else []), d.get("plan")) for d in x["patterns"] if d["p"] == p]
        add("pat_" + p, name, "Setups & patterns", icon, "Pattern found on the daily chart. 'Early' means still forming.", rows)
    CT = {"tight": "Contracting base (VCP)", "coc": "Change of character", "rslead": "RS line leading", "ppv": "Pocket pivots",
          "dry": "Volume dry-up at EMA", "nr7": "NR7 inside day"}
    CI = {"tight": "◫", "coc": "⤻", "rslead": "⇡", "ppv": "▴", "dry": "◌", "nr7": "▮"}
    for t, name in CT.items():
        rows = [row(d["sym"], d["notes"][d["tags"].index(t)], [name]) for d in x["cooking"] if t in d["tags"]]
        add("cook_" + t, name, "Setups & patterns", CI[t], "Early signs that something is cooking.", rows)
    add("ipo", "IPO bases", "Setups & patterns", "✦", "Recent listings basing near or breaking out of their post-listing high.",
        [row(d["sym"], (d["notes"] or [""])[0], ["IPO"]) for d in x["ipos"] if set(d.get("tags") or []) & {"ipo_break", "ipo_base", "ipo_first"}])
    add("weekly", "Weekly setups (positional)", "Setups & patterns", "W", "Weekly-candle breakouts, tight weeks and 10-week pullbacks.",
        [row(d["sym"], (d["notes"] or [""])[0], ["Weekly"], d.get("plan")) for d in x["positional"]])
    add("monthly", "Monthly setups (investment)", "Setups & patterns", "M", "Monthly-candle breakouts and long bases for investing.",
        [row(d["sym"], (d["notes"] or [""])[0], ["Monthly"]) for d in x["invest"]])

    # ---------------------------------------------------------------- strength & leadership
    st2 = M[M["stage2"]]
    add("stage2", "Stage 2 stocks", "Strength", "②", "All stocks in a Stage 2 uptrend, strongest RS first.",
        [row(s, f"RS {int(M.at[s, 'rs'])} · {M.at[s, 'from_high']:.1f}% from high", ["Stage 2"]) for s in st2.sort_values("rs", ascending=False).index])
    if T > 12:
        t0 = T - 10
        was = (c.iloc[t0] > s150.iloc[t0]) & (s50.iloc[t0] > s150.iloc[t0]) & (c.iloc[t0] > s50.iloc[t0])
        new2 = [s for s in st2.index if not bool(was.get(s, False))]
        add("new_stage2", "Just entered Stage 2", "Strength", "⇗", "Turned into a Stage 2 uptrend in the last two weeks.",
            [row(s, f"RS {int(M.at[s, 'rs'])} · 3M {M.at[s, 'r63']:+.0f}%", ["New Stage 2"]) for s in sorted(new2, key=lambda s: -M.at[s, "rs"])])
    nh = M[(M["from_high"] >= -3)].sort_values("rs", ascending=False)
    add("near_high", "Near 52-week high", "Strength", "⤒", "Within 3% of the 52-week high.",
        [row(s, f"{M.at[s, 'from_high']:.1f}% from the high · RS {int(M.at[s, 'rs'])}", ["52w high"]) for s in nh.index if pd.notna(M.at[s, "rs"])])
    mom = M[M["rs"] >= 90].sort_values("r63", ascending=False)
    add("momentum", "High momentum", "Strength", "➚", "RS 90+, ranked by the 3-month gain.",
        [row(s, f"3M {M.at[s, 'r63']:+.0f}% · 6M {M.at[s, 'r126']:+.0f}% · RS {int(M.at[s, 'rs'])}", ["Momentum"]) for s in mom.index])
    mkt5 = float(M["r5"].median())
    beat = M[(M["r5"] - mkt5 >= 5) & (M["close"] > M["e21"])].sort_values("r5", ascending=False)
    add("beat", "Strong in a weak week" if mkt5 < 0 else "Beating the market this week", "Strength", "⇑",
        f"Up at least 5 points more than the average stock this week (average stock {mkt5:+.1f}%).",
        [row(s, f"Week {M.at[s, 'r5']:+.1f}% vs market {mkt5:+.1f}%", ["Outperformer"]) for s in beat.index[:60]])
    if M["deliv"].notna().any():
        dl = M[(M["deliv"] >= 1.8 * M["deliv_avg"]) & (M["chg"] > 0) & (M["deliv"] >= 40)].sort_values("deliv", ascending=False)
        add("delivery", "Delivery spike", "Strength", "⬒", "Delivery % today at least 1.8× its 20-day average on an up day: real buying, not just trading.",
            [row(s, f"Delivery {M.at[s, 'deliv']:.0f}% vs avg {M.at[s, 'deliv_avg']:.0f}% · up {M.at[s, 'chg']:.1f}%", ["Delivery"]) for s in dl.index[:60]])
    rng_t = (M["close"] - M["low_today"]) / (M["high_today"] - M["low_today"]).replace(0, np.nan)
    vb = M[(M["vtoday"] >= 2.5) & (M["chg"] >= 3) & (rng_t >= 0.6)].sort_values("vtoday", ascending=False)
    add("volspike", "Volume breakout", "Strength", "▌", "Up 3%+ today on 2.5× normal volume, closing near the high of the day.",
        [row(s, f"Up {M.at[s, 'chg']:.1f}% on {M.at[s, 'vtoday']:.1f}× volume", ["Volume"]) for s in vb.index[:60]])

    # ---------------------------------------------------------------- groups
    lead_rows = []
    for lv, title in (("industry", "industry"), ("theme", "theme")):
        for d in AP["levels"].get(lv, []):
            if d.get("focus"):
                for s in d.get("leaders", []):
                    lead_rows.append(row(s, f"Leader of {d['name']} (#{d['rank']} {title}, {d.get('q') or ''})", ["Group leader"]))
    seen = set()
    add("leaders", "Hot-group leaders", "Groups", "♛", "The top Stage 2 stocks of the focus industries and themes.",
        [r for r in lead_rows if not (r["s"] in seen or seen.add(r["s"]))])

    scans = [s for s in scans if s["rows"] is not None]
    member = {}
    for sc in scans:
        for r in sc["rows"]:
            member.setdefault(r["s"], []).append(sc["id"])

    # ---------------------------------------------------------------- profiles
    lv_rows = {lv: {d["name"]: d for d in AP["levels"].get(lv, [])} for lv in ("sector", "industry", "theme")}
    n_ind = len(AP["levels"].get("industry", []))
    ap_state = {d["sym"]: ("A+", None) for d in AP["aplus"] + AP["more"]}
    ap_state.update({d["sym"]: ("near", d["flags"][0][1]) for d in AP["near"]})
    plans = {}
    for d in x["swing"]:
        plans.setdefault(d["sym"], (d["kind"], d["plan"]))
    for sc in scans:
        for r in sc["rows"]:
            if r.get("plan") and r["s"] not in plans:
                plans[r["s"]] = (sc["name"], r["plan"])
    for d in AP["aplus"] + AP["more"]:
        plans[d["sym"]] = ("A+ · " + d["label"], {"entry": d["entry"], "stop": d["stop"], "t2": d["t2"], "t3": d["t3"]})
    grp_members = {}
    for s in syms:
        grp_members.setdefault(group_of.get(s, M.at[s, "sector"]), []).append(s)

    profiles, index = {}, []
    for s in syms:
        r = M.loc[s]
        grp = group_of.get(s, r["sector"])
        ths = themes_of.get(s, [])
        ext21 = (r["close"] / r["e21"] - 1) * 100 if pd.notna(r["e21"]) else None
        ext50 = (r["close"] / r["e50"] - 1) * 100 if pd.notna(r["e50"]) else None
        rsv = int(r["rs"]) if pd.notna(r["rs"]) else None
        chk = {
            "stage2": (bool(r["stage2"]), r["stage"]),
            "rs": (rsv is not None and rsv >= 80, f"RS {rsv if rsv is not None else '–'}"),
            "focus": (grp in focus_ind or any(t in focus_th for t in ths), grp if grp in focus_ind else next((t for t in ths if t in focus_th), f"{grp} is not hot now")),
            "ext": (ext21 is not None and ext21 <= 10 and (ext50 or 0) <= 25, f"{ext21:+.1f}% vs 21 EMA" if ext21 is not None else "–"),
            "high": (r["from_high"] >= -15 if pd.notna(r["from_high"]) else False, f"{r['from_high']:.1f}% from high" if pd.notna(r["from_high"]) else "–"),
            "tight": (r["rng10"] <= 12 if pd.notna(r["rng10"]) else False, f"10-day swing {r['rng10']:.1f}%" if pd.notna(r["rng10"]) else "–"),
            "sellers": (int(dn_heavy.get(s, 0)) < 3, f"{int(dn_heavy.get(s, 0))} heavy down days in a month"),
            "chase": (r["chg"] <= 7 and r["r21"] <= 40, f"today {r['chg']:+.1f}%, month {r['r21']:+.0f}%"),
            "liq": (r["turn"] >= 10 if pd.notna(r["turn"]) else False, f"₹{r['turn']:.0f} Cr/day" if pd.notna(r["turn"]) else "–"),
            "smooth": (r["r2"] >= 0.6 if pd.notna(r["r2"]) else False, f"straightness {r['r2']:.2f}" if pd.notna(r["r2"]) else "–"),
        }
        ind_row = lv_rows["industry"].get(grp) or lv_rows["sector"].get(r["sector"])
        peers = [p for p in sorted(grp_members.get(grp, []), key=lambda p: -(M.at[p, "rs"] if pd.notna(M.at[p, "rs"]) else -1)) if p != s][:6]
        st = ap_state.get(s)
        pl = plans.get(s)
        profiles[s] = {
            "name": names.get(s, ""), "sector": r["sector"], "group": grp, "themes": ths,
            "close": _num(r["close"]), "chg": r1(r["chg"]), "r5": r1(r["r5"]), "r21": r1(r["r21"]), "r63": r1(r["r63"]), "r126": r1(r["r126"]),
            "rs": rsv, "rsd": (rsv - int(rs_prev[s])) if rsv is not None and pd.notna(rs_prev.get(s)) else None,
            "stage": r["stage"], "stage2": bool(r["stage2"]), "from_high": r1(r["from_high"]),
            "hi52": _num(hi52[s].iloc[-1]), "lo52": _num(lo52[s].iloc[-1]),
            "ema": {k: r1((r["close"] / r[k] - 1) * 100) if pd.notna(r[k]) else None for k in ("e10", "e21", "e50", "e200")},
            "atrp": r1(r["atrp"]), "turn": r1(r["turn"], 0), "vtoday": r1(r["vtoday"]), "vdry": r1(r["vdry"], 2),
            "deliv": r1(r["deliv"], 0), "deliv_avg": r1(r["deliv_avg"], 0), "rng10": r1(r["rng10"]), "r2": r1(r["r2"], 2),
            "pivot": _num(r["pivot"]), "below": r1(r["below"]),
            "checks": [[k, bool(chk[k][0]), str(chk[k][1])] for k, _ in CHECKS],
            "leg": legs.get(s),
            "scans": member.get(s, []),
            "ap": list(st) if st else None,
            "plan": {"from": pl[0], **{k: _num(v_) for k, v_ in pl[1].items() if k in ("entry", "stop", "t2", "t3")}} if pl else None,
            "grp": {"name": grp, "rank": ind_row["rank"] if ind_row else None, "of": n_ind if grp in lv_rows["industry"] else len(lv_rows["sector"]),
                    "q": ind_row.get("q") if ind_row else None, "hot": grp in focus_ind},
            "th": [{"name": t, "rank": lv_rows["theme"][t]["rank"] if t in lv_rows["theme"] else None, "q": lv_rows["theme"].get(t, {}).get("q"), "hot": t in focus_th} for t in ths],
            "peers": [[p, int(M.at[p, "rs"]) if pd.notna(M.at[p, "rs"]) else None, r1(M.at[p, "r21"]), bool(M.at[p, "stage2"])] for p in peers],
        }
        index.append([s, names.get(s, ""), grp, 1 if r["stage2"] else 0, rsv])

    # ---------------------------------------------------------------- bars (kept small: rounded prices,
    # volume in hundreds, and only the starting value of each EMA; the page works the EMAs out itself)
    nb = min(BARS, len(c))
    def pr(z):
        if z is None or pd.isna(z):
            return None
        z = float(z)
        return round(z, 1) if z >= 1000 else round(z, 2)
    bars = {"d": [d.strftime("%d %b %y") for d in dates[-nb:]], "s": {}}
    for s in syms:
        seed = lambda e: pr(e[s].iloc[-nb - 1]) if len(e) > nb else None
        bars["s"][s] = [[pr(z) for z in o[s].iloc[-nb:]], [pr(z) for z in h[s].iloc[-nb:]], [pr(z) for z in l[s].iloc[-nb:]],
                        [pr(z) for z in c[s].iloc[-nb:]], [int(round(z / 100)) if pd.notna(z) else 0 for z in v[s].iloc[-nb:]],
                        seed(e21), seed(e50)]
    return {"scans": scans, "profiles": profiles, "bars": bars, "index": index, "calib": calib}


REF_PATTI = {"2026-12-08": ["HEGAM", "KRISHNADEF", "SYNCOMF", "NAHARSPING", "SHYAMMETL", "GMMPFAUDLR", "MTARTECH", "DWARKESH",
                            "DHANBANK", "URBANCO", "TCPLPACK", "NETWEB", "ANDHRSUGAR", "JAGRAN", "INDNIPPON"]}


def _patti_calibrate(syms, M, names, c, h, l, v, e10, e20, e50, e200, rsi, dates, LIVE_PATTI=()):
    """Try many versions of each 3 Patti rule; report which combination best reproduces the reference list."""
    import itertools
    day = dates[-1].strftime("%Y-%m-%d")
    ref = REF_PATTI.get(day)
    if not ref:
        return {"day": day, "note": "no reference list for this day"}
    S = [s for s in syms]
    n = len(c)
    rsi_ma = rsi.rolling(14).mean()
    from .rotation import rsi14 as _r14
    wc = c.resample("W-FRI").last()
    wr = _r14(wc)
    wrs = (wr.iloc[-1] >= wr.rolling(14).mean().iloc[-1]).to_dict()
    feats, comp = {}, {}
    def fr(hs, j, k):
        return all(hs[j] > hs[j - t] for t in range(1, k + 1)) and all(hs[j] > hs[j + t] for t in range(1, k + 1))
    for s in S:
        cl, hs, ls, vs = c[s].values, h[s].values, l[s].values, v[s].values
        if np.isnan(cl[-1]) or n < 70:
            continue
        E10, E20, E50, E200 = e10[s].values, e20[s].values, e50[s].values, e200[s].values
        d = {}
        # trend options
        d["t_10_20_50"] = bool(cl[-1] > E10[-1] and cl[-1] > E20[-1] and cl[-1] > E50[-1])
        d["t_20_50"] = bool(cl[-1] > E20[-1] and cl[-1] > E50[-1])
        d["t_10_20"] = bool(cl[-1] > E10[-1] and cl[-1] > E20[-1])
        d["t_200"] = bool(np.isnan(E200[-1]) or cl[-1] > E200[-1])
        d["al_10gt20"] = bool(E10[-1] > E20[-1])
        cross = None
        for k in range(0, 40):
            if E10[-2 - k] <= E20[-2 - k]:
                cross = k + 1; break
        d["cross"] = cross
        d["f20"] = float((cl[-1] / E20[-1] - 1) * 100)
        d["rsi"] = float(rsi[s].iloc[-1]); d["rsi_ma"] = float(rsi_ma[s].iloc[-1])
        av9 = np.nanmean(vs[-10:-1]); d["v19"] = float(vs[-1] / av9) if av9 > 0 else 9.0
        pp = (hs[-2] + ls[-2] + cl[-2]) / 3; d["pp"] = bool(cl[-1] >= pp)
        d["pp_same"] = bool(cl[-1] >= (hs[-1] + ls[-1] + cl[-1]) / 3)
        d["wrsi"] = bool(wrs.get(s, False))
        # breakout options: (definition, first-close-only) -> days ago, volume multiple, gain
        bos = {}
        for name_, kind in (("hi20", 20), ("hi50", 50), ("fr2", -2), ("fr3", -3), ("fr5", -5)):
            for first in (True, False):
                got = None
                for kk in range(1, 13):
                    i = n - 1 - kk
                    if i < 60:
                        break
                    if kind > 0:
                        lvl = np.nanmax(hs[i - kind:i])
                    else:
                        k_ = -kind; lvl = None
                        for j in range(i - k_ - 1, max(i - 80, k_), -1):
                            if fr(hs, j, k_):
                                lvl = hs[j]; break
                        if lvl is None:
                            continue
                    if cl[i] > lvl and (not first or cl[i - 1] <= lvl):
                        av = np.nanmean(vs[i - 20:i])
                        got = (kk, float(vs[i] / av) if av > 0 else 0.0, float((cl[-1] / lvl - 1) * 100))
                        break
                bos[f"{name_}{'_first' if first else ''}"] = got
        for dc in (0.04, 0.05, 0.06):
            got = None
            for kk in range(1, 13):
                i = n - 1 - kk
                if i < 60:
                    break
                av = np.nanmean(vs[i - 20:i])
                if av > 0 and vs[i] >= 1.5 * av and cl[i] / cl[i - 1] - 1 >= dc and cl[i] > np.nanmax(hs[i - 10:i]):
                    got = (kk, float(vs[i] / av), float((cl[-1] / cl[i] - 1) * 100))
                    break
            bos[f"candle{int(dc * 100)}"] = got
        d["bo"] = bos
        feats[s] = d
    # combine options
    keys = list(feats.keys())
    opts = {
        "trend": ["t_10_20_50", "t_20_50"],
        "t200": [True, False],
        "align": [False],
        "cross": [None],
        "bo": ["candle4", "candle5", "candle6", "fr3_first"],
        "bowin": [5, 8],
        "bomin": [1, 2],
        "hold": [None, -3.0],
        "bovol": [1.5, 2.0],
        "v19": [None, 1.15],
        "rsi": ["ma", "ma55"],
        "pp": ["none", "prev", "same"],
        "wrsi": [False, True],
        "f20": [21],
    }
    names_ = list(opts.keys())
    res = []
    refset = set(ref)
    for combo in itertools.product(*opts.values()):
        o = dict(zip(names_, combo))
        hit = []
        for s in keys:
            d = feats[s]
            if not d[o["trend"]]:
                continue
            if o["t200"] and not d["t_200"]:
                continue
            if o["align"] and not d["al_10gt20"]:
                continue
            if o["cross"] and (d["cross"] is None or d["cross"] > o["cross"]):
                continue
            b = d["bo"][o["bo"]]
            if not b or b[0] > o["bowin"] or b[0] < o["bomin"] or b[1] < o["bovol"]:
                continue
            if o["hold"] is not None and o["bo"].startswith("candle") and b[2] < o["hold"]:
                continue
            if o["v19"] and d["v19"] > o["v19"]:
                continue
            if o["rsi"] == "50" and not d["rsi"] >= 50:
                continue
            if o["rsi"].startswith("ma") and not d["rsi"] >= d["rsi_ma"]:
                continue
            if o["rsi"] in ("ma55", "ma60") and d["rsi"] < float(o["rsi"][2:]):
                continue
            if o["pp"] == "prev" and not d["pp"]:
                continue
            if o["pp"] == "same" and not d["pp_same"]:
                continue
            if o["wrsi"] and not d["wrsi"]:
                continue
            if o["f20"] and d["f20"] > o["f20"]:
                continue
            hit.append(s)
        got = len(refset & set(hit))
        f1 = 2 * got / (len(hit) + len(ref)) if hit else 0
        res.append((f1, got, len(hit), o, sorted(refset & set(hit))))
    res.sort(key=lambda z: -z[0])
    best = [{"f1": round(r[0], 3), "matched": r[1], "of": len(ref), "total": r[2], "rules": r[3], "matched_names": r[4]} for r in res[:25]]
    best.insert(0, {"live_rule_list": LIVE_PATTI, "live_matched": sorted(refset & set(LIVE_PATTI)), "live_total": len(LIVE_PATTI)})
    refinfo = {}
    for s in ref:
        d = feats.get(s)
        if d is None:
            refinfo[s] = "not in our liquid list" if s not in M.index else "not enough history"
        else:
            refinfo[s] = {k: (round(x, 2) if isinstance(x, float) else x) for k, x in d.items() if k != "bo"}
            refinfo[s]["bo"] = {k: ([round(y, 2) if isinstance(y, float) else y for y in b] if b else None) for k, b in d["bo"].items()}
    return {"day": day, "reference": ref, "best": best, "ref_features": refinfo}
