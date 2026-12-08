"""
Chart-pattern finder. Each function looks at one stock's daily bars and returns what it found, with the
lines to draw on the chart and a trade plan. Patterns:

  falling_channel   price falling inside two parallel down-sloping lines, then closing above the upper line
  retest            horizontal resistance broken, price comes back to it, holds, and buyers step in again
  retest_ema        the same, but the retest lands on the 50-day EMA too (two supports in one place)
  rectangle         price boxed between a flat top and a flat bottom, then a close above the top on volume
  launch_rest       Launch, Rest, Release: a strong run on heavy volume, then a long quiet rest (5+ days) that holds the
                    10/21-day line with shrinking candles and drying volume, then a close above the rest on volume
  launch_coil       the PARAS type: a quiet base, a sudden launch on big volume, then 2-3 tiny days holding near
                    the high, often just under an old resistance. The tight pause after the launch is the tell.

"Early" versions (price pressing the line but not through it yet) are returned too, marked early=True.
"""
import numpy as np


def _fit(y):
    x = np.arange(len(y), dtype=float)
    m, b = np.polyfit(x, y, 1)
    return m, b


def _clusters(idx, gap=3):
    """How many separate touches: indices more than `gap` bars apart count as different touches."""
    if len(idx) == 0:
        return 0
    n, last = 1, idx[0]
    for i in idx[1:]:
        if i - last > gap:
            n += 1
        last = i
    return n


def _strong_close(o, h, l, c):
    rng = max(h - l, 1e-9)
    return c >= o and (c - l) >= 0.6 * rng


def overhead(h, T, price, look=250, skip=30, k=5):
    """Nearest old swing high above today's price (a peak higher than the 5 bars each side), or nan."""
    a = max(k, T - look)
    peaks = [h[i] for i in range(a, T - skip) if h[i] == h[i] and h[i] >= np.nanmax(h[i - k:i + k + 1]) and h[i] > price]
    return min(peaks) if peaks else np.nan


def detect(o, h, l, c, v, e50, v50, atr_pct):
    """Arrays end at today. Returns a list of hits (dicts). Lines use bar positions (0 = first bar passed in)."""
    n = len(c)
    T = n - 1
    hits = []
    if n < 80 or np.isnan(c[-70:]).any() or np.isnan(h[-70:]).any() or not v50 or v50 <= 0:
        return hits
    cl = c[T]
    vt = v[T] / v50
    strong = _strong_close(o[T], h[T], l[T], c[T])

    # 1) falling channel breakout (all window sizes; a confirmed breakout beats an early one)
    fc = []
    for W in (20, 30, 45):
        hs, ls = h[T - W:T], l[T - W:T]
        x = np.arange(W, dtype=float)
        mh, bh = _fit(hs)
        ml, bl = _fit(ls)
        top_off = (hs - (mh * x + bh)).max()
        bot_off = (ls - (ml * x + bl)).min()
        up = lambda i: mh * i + bh + top_off
        lo = lambda i: ml * i + bl + bot_off
        if not (mh < 0 and ml < 0):
            continue
        drop = (up(0) - up(W - 1)) / up(0)
        width = (up(W - 1) - lo(W - 1)) / cl
        par = abs(mh - ml) / max(abs(mh), 1e-9)   # 0 = perfectly parallel
        if drop < 0.05 or not (0.04 <= width <= 0.25) or par > 0.8:
            continue
        th = _clusters(np.where(hs >= up(x) * 0.988)[0])
        tl = _clusters(np.where(ls <= lo(x) * 1.012)[0])
        if th < 2 or tl < 2:
            continue
        line_today = up(W)
        lines = [[T - W, up(0), T, line_today, "ch"], [T - W, lo(0), T, lo(W), "ch"]]
        if cl > line_today and c[T - 1] <= up(W - 1) * 1.003 and vt >= 1.2 and strong:
            fc.append({"p": "falling_channel", "early": False, "lines": lines,
                         "note": f"Closed above a {W}-day falling channel on {vt:.1f}x volume (channel fell {drop * 100:.0f}%)",
                       "entry": h[T] * 1.002, "stop": max(min(l[T - 2:T + 1]) * 0.995, line_today * 0.98)})
        elif 0 <= (line_today - cl) / cl <= 0.02:
            fc.append({"p": "falling_channel", "early": True, "lines": lines,
                       "note": f"Pressing the top of a {W}-day falling channel, {(line_today - cl) / cl * 100:.1f}% below it",
                       "entry": line_today * 1.003, "stop": min(l[T - 4:T + 1]) * 0.995})
    if fc:
        hits.append(next((f for f in fc if not f["early"]), fc[0]))

    # 4) rectangle / horizontal channel
    for W in (60, 40, 30, 20):
        hs, ls, cs = h[T - W:T], l[T - W:T], c[T - W:T]
        top, bot = hs.max(), ls.min()
        height = top / bot - 1
        if not (0.04 <= height <= 0.20):
            continue
        m, _ = _fit(cs)
        if abs(m / cs.mean()) > 0.0015:
            continue
        if _clusters(np.where(hs >= top * 0.985)[0]) < 2 or _clusters(np.where(ls <= bot * 1.015)[0]) < 2:
            continue
        lines = [[T - W, top, T, top, "res"], [T - W, bot, T, bot, "sup"]]
        if cl > top and c[T - 1] <= top * 1.005 and vt >= 1.4 and strong:
            hits.append({"p": "rectangle", "early": False, "lines": lines,
                         "note": f"Broke out of a {W}-day box ({height * 100:.0f}% tall) on {vt:.1f}x volume",
                         "entry": h[T] * 1.002, "stop": max(min(l[T - 1:T + 1]), top * 0.96) * 0.995, "target": top * (1 + height)})
        elif 0 <= (top - cl) / cl <= 0.03 and v[T - 4:T + 1].mean() / v50 <= 1.0:
            hits.append({"p": "rectangle", "early": True, "lines": lines,
                         "note": f"Pressing the top of a {W}-day box at ₹{top:,.2f} on quiet volume",
                         "entry": top * 1.003, "stop": max(min(l[T - 4:T + 1]), bot) * 0.995, "target": top * (1 + height)})
        break

    # 2 / 3) horizontal breakout, then a retest that held
    seg = h[T - 70:T - 12]
    R = seg.max()
    if _clusters(np.where(seg >= R * 0.985)[0]) >= 2:
        bo = [i for i in range(T - 12, T - 2) if c[i] > R * 1.01]
        if bo:
            b0 = bo[0]
            pl, pc = l[b0 + 1:T + 1], c[b0 + 1:T + 1]
            k = b0 + 1 + int(np.argmin(pl))
            retested = pl.min() <= R * 1.02 and pc.min() >= R * 0.97
            at_ema = e50[k] == e50[k] and pl.min() <= e50[k] * 1.02 and abs(R / e50[T] - 1) <= 0.05 and cl > e50[T]
            buyer = strong and c[T] > c[T - 1] and (vt >= 1.0 or c[T] > h[T - 1])
            if retested and R * 0.99 <= cl <= R * 1.08:
                first = int(np.where(seg >= R * 0.985)[0][0]) + T - 70
                lines = [[first, R, T, R, "res"]]
                pat = "retest_ema" if at_ema else "retest"
                where = "the old resistance and the 50-day EMA" if at_ema else "the old resistance"
                if buyer:
                    hits.append({"p": pat, "early": False, "lines": lines,
                                 "note": f"Broke ₹{R:,.2f}, came back to test {where}, held, and buyers stepped in today",
                                 "entry": h[T] * 1.002, "stop": pl.min() * 0.99})
                elif l[T] <= R * 1.02:
                    hits.append({"p": pat, "early": True, "lines": lines,
                                 "note": f"Retesting {where} at ₹{R:,.2f} now. Wait for a strong green day.",
                                 "entry": h[T] * 1.002, "stop": pl.min() * 0.99})

    # 6) Launch, Rest, Release
    e21 = None
    def ema(arr, n):
        a, out = 2 / (n + 1), np.empty(len(arr))
        out[0] = arr[0]
        for i in range(1, len(arr)):
            out[i] = a * arr[i] + (1 - a) * out[i - 1] if arr[i] == arr[i] else out[i - 1]
        return out
    seg = h[T - 60:T - 4]
    if np.isfinite(seg).all():
        p_i = T - 60 + int(np.argmax(seg))                 # top of the launch
        lo_win = l[max(0, p_i - 25):p_i]
        if len(lo_win) >= 8:
            L_i = max(0, p_i - 25) + int(np.argmin(lo_win))
            run = h[p_i] / l[L_i] - 1
            pre_v = np.nanmean(v[max(0, L_i - 50):L_i]) if L_i > 10 else v50
            launch_v = np.nanmean(v[L_i:p_i + 1])
            rest_n = T - p_i
            if run >= 0.25 and p_i - L_i >= 4 and pre_v > 0 and launch_v >= 1.3 * pre_v and rest_n >= 6:
                e21 = ema(c[max(0, T - 120):T + 1], 21)[-(rest_n):]
                rc, rh, rl = c[p_i + 1:T + 1], h[p_i + 1:T + 1], l[p_i + 1:T + 1]
                holds = rl.min() >= h[p_i] * 0.75 and np.mean(rc >= e21 * 0.97) >= 0.8
                third = max(2, rest_n // 3)
                rng = rh - rl
                shrinking = np.mean(rng[-third:]) <= 0.7 * np.mean(rng[:third])
                k = min(15, rest_n - 1)
                box_hi, box_lo = h[T - k:T].max(), l[T - k:T].min()
                quiet = np.nanmean(v[T - 5:T]) <= 0.6 * launch_v
                if holds and shrinking and quiet:
                    lines = [[L_i, l[L_i], p_i, h[p_i], "ch"], [T - k, box_hi, T, box_hi, "res"], [T - k, box_lo, T, box_lo, "sup"]]
                    tgt = box_hi + (h[p_i] - l[L_i]) * 0.5
                    stop = box_lo * 0.99
                    if (cl - stop) / cl > 0.12:
                        stop = min(l[T - 5:T + 1]) * 0.99
                    if cl > box_hi and vt >= 1.5 and strong:
                        hits.append({"p": "launch_rest", "early": False, "lines": lines,
                                     "note": f"Released today: closed above a {rest_n}-day rest on {vt:.1f}x volume, after a {run * 100:.0f}% launch",
                                     "entry": h[T] * 1.002, "stop": stop, "target": tgt})
                    elif 0 <= (box_hi - cl) / cl <= 0.04 and (max(h[T - 4:T + 1]) - min(l[T - 4:T + 1])) / cl <= 0.06:
                        hits.append({"p": "launch_rest", "early": True, "lines": lines,
                                     "note": f"Resting {rest_n} days after a {run * 100:.0f}% launch: holding the 21-day line, candles shrinking, volume dried up",
                                     "entry": box_hi * 1.002, "stop": stop, "target": tgt})

    # 5) launch and coil (the PARAS type)
    for coil_n in (2, 3, 4):
        k_end = T - coil_n          # the launch must happen before the coil
        base_h, base_l = h[T - 45:k_end - 3], l[T - 45:k_end - 3]
        btop, bbot = base_h.max(), base_l.min()
        if btop / bbot - 1 > 0.20:
            continue
        launch = [i for i in range(k_end - 6, k_end + 1) if c[i] / c[i - 1] - 1 >= 0.035 and v[i] >= 1.6 * v50 and c[i] > btop * 0.99]
        if not launch:
            continue
        k = launch[0]
        pole_hi = h[k:T + 1].max()
        if pole_hi < btop * 1.05:
            continue
        ch, cl_ = h[T - coil_n + 1:T + 1], l[T - coil_n + 1:T + 1]
        coil_hi, coil_lo = ch.max(), cl_.min()
        tight = (coil_hi - coil_lo) / cl <= max(0.05, 1.6 * atr_pct / 100)
        holds = c[T - coil_n + 1:T + 1].min() >= btop + 0.6 * (pole_hi - btop)
        quiet = v[T - coil_n + 1:T + 1].mean() <= 0.8 * v[k]
        if not (tight and holds and quiet):
            continue
        old_hi = overhead(h, T, cl)
        near_old = old_hi == old_hi and 0 <= old_hi / cl - 1 <= 0.10
        pole = coil_hi - btop
        lines = [[T - 45, btop, k, btop, "sup"], [T - coil_n - 2, coil_hi, T, coil_hi, "res"]]
        if near_old:
            lines.append([T - 60, old_hi, T, old_hi, "old"])
        note = (f"Quiet base, then a launch on {v[k] / v50:.1f}x volume, now {coil_n} tight days holding near the high"
                + (f", right under the old high ₹{old_hi:,.2f}" if near_old else ""))
        hits.append({"p": "launch_coil", "early": True, "lines": lines, "note": note,
                     "entry": coil_hi * 1.002, "stop": coil_lo * 0.995, "target": coil_hi + pole})
        break
    # flag break today: yesterday's coil, today a close above it on volume
    for coil_n in (2, 3):
        k_end = T - 1 - coil_n
        base_h, base_l = h[T - 46:k_end - 3], l[T - 46:k_end - 3]
        btop, bbot = base_h.max(), base_l.min()
        if btop / bbot - 1 > 0.20:
            continue
        launch = [i for i in range(k_end - 6, k_end + 1) if c[i] / c[i - 1] - 1 >= 0.035 and v[i] >= 1.6 * v50 and c[i] > btop * 0.99]
        if not launch:
            continue
        ch, cl_ = h[T - coil_n:T], l[T - coil_n:T]
        coil_hi, coil_lo = ch.max(), cl_.min()
        if (coil_hi - coil_lo) / c[T - 1] > max(0.05, 1.6 * atr_pct / 100):
            continue
        if cl > coil_hi and vt >= 1.5 and strong:
            hits.append({"p": "launch_coil", "early": False, "lines": [[T - 46, btop, launch[0], btop, "sup"], [T - coil_n - 2, coil_hi, T, coil_hi, "res"]],
                         "note": f"Broke out of a {coil_n}-day pause after a volume launch, on {vt:.1f}x volume today",
                         "entry": h[T] * 1.002, "stop": coil_lo * 0.995, "target": coil_hi + (coil_hi - btop)})
            break
    return hits
