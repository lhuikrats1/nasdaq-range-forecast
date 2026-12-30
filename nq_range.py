"""How big will the next Nasdaq session be? A forecast of the 9:30 to 16:00 New York range, tested on years it wasn't built on.

From a file of daily candles (QQQ or NDX: their daily candles cover the regular session only, NQ's cover the whole night too):
    python3 nq_range.py --file qqq_daily.csv --vix 17.2 --spy-gamma negative --qqq-gamma negative --event fed --nq 25950
By hand, all ranges in points:
    python3 nq_range.py --price 25950 --yesterday 310 --week 340 --month 365 --vix 17.2 --qqq-gamma positive
Just before the open, add the night's range, from 18:00 the evening before to 9:29 New York:
    python3 nq_range.py --price 25950 --yesterday 310 --week 340 --month 365 --vix 17.2 --night 240
During the session, add the range so far at any half hour from 10:00 to 15:30 for a sharper forecast:
    python3 nq_range.py --price 25950 --yesterday 310 --week 340 --month 365 --vix 17.2 --so-far 210 --at 12:00
"""
import argparse
import json
import math
from bisect import bisect_right
from pathlib import Path

import pandas as pd

MODEL = json.loads((Path(__file__).parent / "model.json").read_text())
SIGNS = ("negative", "positive", "unknown")
EVENTS = ("none", "fed", "cpi", "jobs")


def forecast(price, yesterday, week, month, vix, spy_gamma="unknown", qqq_gamma="unknown", event="none", night=None, so_far=None, at="10:00"):
    """Expected range in points with 50% and 80% bands.

    yesterday, week, month: the last session's range and the averages of the last 5 and 22, in points at `price`.
    night: the range from 18:00 the evening before to 9:29, for a forecast just before the open. From 10:00 on it adds nothing to so_far.
    so_far, at: today's range up to a half hour of the session, "10:00" to "15:30" New York time.
    spy_gamma, qqq_gamma: sign of dealer gamma at the last close, from open interest, calls plus and puts minus.
    """
    if spy_gamma not in SIGNS or qqq_gamma not in SIGNS:
        raise ValueError(f"gamma must be one of {', '.join(SIGNS)}")
    if event not in EVENTS:
        raise ValueError(f"event must be one of {', '.join(EVENTS)}")
    if night and so_far:
        raise ValueError("the night only counts before the open: give night or so_far, not both")
    c, usual = MODEL["coefficients"], MODEL["usual_share_negative"]
    share = lambda sign, name: {"negative": 1.0, "positive": 0.0, "unknown": usual[name]}[sign]
    size = lambda points: math.log(points / price * 100)
    centre = (c["constant"] + c["yesterday"] * size(yesterday) + c["week"] * size(week) + c["month"] * size(month)
              + c["vix"] * math.log(vix) + c["spy_gamma_negative"] * share(spy_gamma, "spy")
              + c["qqq_gamma_negative"] * share(qqq_gamma, "qqq") + (c[event] if event != "none" else 0.0))
    q, floor = MODEL["error_percentiles"], 0.0
    final = 0.0
    if night:
        now = MODEL["before_the_open"]
        centre = (now["coefficients"]["constant"] + now["coefficients"]["evening_forecast"] * centre
                  + now["coefficients"]["night_range"] * size(night))
        q = now["error_percentiles"]
    if so_far:
        if at not in MODEL["during_the_day"]:
            raise ValueError(f"at must be one of {', '.join(MODEL['during_the_day'])}")
        now = MODEL["during_the_day"][at]
        centre = (now["coefficients"]["constant"] + now["coefficients"]["evening_forecast"] * centre
                  + now["coefficients"]["range_so_far"] * size(so_far))
        q, floor, final = now["error_percentiles"], so_far, now["already_final"]      # the session can't end smaller than it already is
    points = lambda error: max(math.exp(centre + error) / 100 * price, floor)
    return {"expected": points(0.0), "low50": points(q[25]), "high50": points(q[75]), "low80": points(q[10]), "high80": points(q[90]),
            "centre": math.exp(centre) / 100 * price, "errors": q, "floor": floor, "already_final": final}


def chance_above(f, points):
    """How often a forecast like this one was followed by a range larger than `points`."""
    if points < f["floor"]:
        return 1.0
    most = 1 - f["already_final"]                                          # by the afternoon the range is often final
    q = f["errors"]
    error = math.log(points / f["centre"])
    if error <= q[0]:
        return most
    if error >= q[-1]:
        return 0.0
    k = bisect_right(q, error) - 1
    return min(most, 1 - (k + (error - q[k]) / (q[k + 1] - q[k])) / 100)


def from_file(path):
    """Price and average ranges from daily candles with columns high, low and close, oldest first."""
    d = pd.read_csv(path)
    d.columns = [c.strip().lower() for c in d.columns]
    d = d.dropna(subset=["high", "low", "close"])
    if len(d) < 22:
        raise ValueError(f"the file has {len(d)} sessions, 22 are needed")
    share = (d.high - d.low) / d.close                                   # as a share of each day's price
    price = float(d.close.iloc[-1])
    return {"price": price, "yesterday": float(share.iloc[-1] * price), "week": float(share.iloc[-5:].mean() * price),
            "month": float(share.iloc[-22:].mean() * price)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file")
    for name in ("price", "yesterday", "week", "month", "nq", "night", "so-far"):
        p.add_argument(f"--{name}", type=float)
    p.add_argument("--at", default="10:00", choices=list(MODEL["during_the_day"]), metavar="10:00 to 15:30")
    p.add_argument("--vix", type=float, required=True)
    p.add_argument("--spy-gamma", default="unknown", choices=SIGNS)
    p.add_argument("--qqq-gamma", default="unknown", choices=SIGNS)
    p.add_argument("--event", default="none", choices=EVENTS)
    a = p.parse_args()
    x = from_file(a.file) if a.file else {k: getattr(a, k) for k in ("price", "yesterday", "week", "month")}
    if None in x.values():
        p.error("give --file, or all of --price --yesterday --week --month")
    scale = a.nq / x["price"] if a.nq else 1.0
    if a.night and a.so_far:
        p.error("--night is for before the open, --so-far for 10:00 and later: give one of them")
    f = forecast(**x, vix=a.vix, spy_gamma=a.spy_gamma, qqq_gamma=a.qqq_gamma, event=a.event,
                 night=a.night / scale if a.night else None,
                 so_far=a.so_far / scale if a.so_far else None, at=a.at)
    print(f"Expected range, 9:30 to 16:00 New York: {f['expected'] * scale:.0f} points")
    print(f"Half of days like this: {f['low50'] * scale:.0f} to {f['high50'] * scale:.0f}")
    print(f"8 in 10 days like this: {f['low80'] * scale:.0f} to {f['high80'] * scale:.0f}")
    print(f"Chance of beating the 22-day average ({x['month'] * scale:.0f}): {chance_above(f, x['month']) * 100:.0f}%")
    if a.so_far:
        print(f"By {a.at} the high and low of the day are both in on {f['already_final'] * 100:.0f}% of days")


if __name__ == "__main__":
    main()
