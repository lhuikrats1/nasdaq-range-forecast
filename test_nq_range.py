import json, math
from pathlib import Path

import pandas as pd
import pytest

import nq_range as nq

MODEL = json.loads((Path(nq.__file__).parent / "model.json").read_text())
CALM = dict(price=25000, yesterday=300, week=320, month=350, vix=16)


def test_forecast_is_the_formula_in_the_model_file():
    f = nq.forecast(**CALM, spy_gamma="negative", qqq_gamma="positive", event="fed")
    c = MODEL["coefficients"]
    size = lambda points: math.log(points / 25000 * 100)
    by_hand = c["constant"] + c["yesterday"] * size(300) + c["week"] * size(320) + c["month"] * size(350) + c["vix"] * math.log(16) \
        + c["spy_gamma_negative"] + c["fed"]
    assert f["expected"] == pytest.approx(math.exp(by_hand) / 100 * 25000)


def test_negative_gamma_and_big_events_widen_the_forecast():
    calm = dict(**CALM, spy_gamma="positive", qqq_gamma="positive")
    base = nq.forecast(**calm)["expected"]
    one = nq.forecast(**CALM, spy_gamma="positive", qqq_gamma="negative")["expected"]
    both = nq.forecast(**CALM, spy_gamma="negative", qqq_gamma="negative")["expected"]
    assert both > one * 1.05 > base * 1.10
    assert nq.forecast(**calm, event="fed")["expected"] > nq.forecast(**calm, event="jobs")["expected"] > base


def test_unknown_gamma_sits_between_the_two():
    for which in ("spy_gamma", "qqq_gamma"):
        n, u, p = (nq.forecast(**CALM, **{which: g})["expected"] for g in ("negative", "unknown", "positive"))
        assert p < u < n


def test_bands_are_nested_and_scale_with_the_price():
    f = nq.forecast(**CALM)
    assert f["low80"] < f["low50"] < f["expected"] < f["high50"] < f["high80"]
    double = nq.forecast(price=50000, yesterday=600, week=640, month=700, vix=16)
    assert double["expected"] == pytest.approx(2 * f["expected"])


def test_chance_of_beating_a_size():
    f = nq.forecast(**CALM)
    assert nq.chance_above(f, f["low80"]) == pytest.approx(0.9, abs=0.01)
    assert nq.chance_above(f, f["high80"]) == pytest.approx(0.1, abs=0.01)
    assert nq.chance_above(f, 1) == 1 and nq.chance_above(f, 1e6) == 0


def test_averages_come_from_the_last_22_sessions_of_a_file(tmp_path):
    days = pd.bdate_range("2026-01-01", periods=30)
    table = pd.DataFrame({"time": days, "open": 25000, "high": [25100 + i for i in range(30)], "low": 25000, "close": 25050})
    table.to_csv(tmp_path / "nq.csv", index=False)
    x = nq.from_file(tmp_path / "nq.csv")
    assert x["price"] == 25050 and x["yesterday"] == 129
    assert x["week"] == pytest.approx(127) and x["month"] == pytest.approx(sum(range(108, 130)) / 22)


def test_too_short_a_file_and_bad_words_are_refused(tmp_path):
    pd.DataFrame({"high": [2.0] * 5, "low": [1.0] * 5, "close": [1.5] * 5}).to_csv(tmp_path / "short.csv", index=False)
    with pytest.raises(ValueError, match="22"):
        nq.from_file(tmp_path / "short.csv")
    with pytest.raises(ValueError, match="gamma"):
        nq.forecast(**CALM, qqq_gamma="minus")
    with pytest.raises(ValueError, match="event"):
        nq.forecast(**CALM, event="earnings")


def test_update_during_the_day_is_the_formula_for_that_half_hour():
    evening = nq.forecast(**CALM)
    size = lambda points: math.log(points / 25000 * 100)
    for clock in ("10:00", "12:30", "15:30"):
        c = MODEL["during_the_day"][clock]["coefficients"]
        by_hand = c["constant"] + c["evening_forecast"] * size(evening["expected"]) + c["range_so_far"] * size(200)
        assert nq.forecast(**CALM, so_far=200, at=clock)["expected"] == pytest.approx(max(math.exp(by_hand) / 100 * 25000, 200))


def test_the_later_it_gets_the_narrower_the_band():
    spread = [f["high80"] / f["low80"] for f in (nq.forecast(**CALM, so_far=250, at=t) for t in MODEL["during_the_day"])]
    evening = nq.forecast(**CALM)
    assert spread == sorted(spread, reverse=True) and spread[0] < evening["high80"] / evening["low80"]


def test_the_session_never_ends_smaller_than_it_already_is():
    f = nq.forecast(**CALM, so_far=2000, at="11:00")
    assert f["low80"] >= 2000 and f["expected"] >= 2000
    assert nq.chance_above(f, 1999) == 1


def test_chance_of_any_new_high_or_low_falls_during_the_day():
    chances = [nq.chance_above(nq.forecast(**CALM, so_far=250, at=t), 250) for t in ("10:00", "12:00", "14:00", "15:30")]
    assert chances == sorted(chances, reverse=True)
    assert chances[-1] <= 1 - MODEL["during_the_day"]["15:30"]["already_final"]


def test_only_half_hours_of_the_session_are_accepted():
    for clock in ("9:30", "12:15", "16:00"):
        with pytest.raises(ValueError, match="at must be"):
            nq.forecast(**CALM, so_far=200, at=clock)


def test_update_before_the_open_is_the_formula_for_the_night():
    size = lambda points: math.log(points / 25000 * 100)
    c = MODEL["before_the_open"]["coefficients"]
    by_hand = c["constant"] + c["evening_forecast"] * size(nq.forecast(**CALM)["expected"]) + c["night_range"] * size(210)
    assert nq.forecast(**CALM, night=210)["expected"] == pytest.approx(math.exp(by_hand) / 100 * 25000)


def test_a_night_twice_as_wide_makes_a_day_about_a_sixth_wider():
    quiet, wild = (nq.forecast(**CALM, night=points)["expected"] for points in (150, 300))
    assert 1.12 < wild / quiet < 1.22


def test_the_day_can_be_smaller_than_the_night():
    f = nq.forecast(**CALM, night=1500)
    assert f["low80"] < 1500 and 0 < nq.chance_above(f, 1500) < 1


def test_the_night_only_counts_before_the_open():
    with pytest.raises(ValueError, match="night"):
        nq.forecast(**CALM, night=200, so_far=150, at="10:00")
