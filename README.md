# Nasdaq range forecast

How many points will the Nasdaq move from high to low in its next regular session (9:30 to 16:00 New York)?

```
python3 nq_range.py --file qqq_daily.csv --vix 17.2 --spy-gamma negative --qqq-gamma negative --event fed --nq 25950
python3 nq_range.py --price 26000 --yesterday 260 --week 280 --month 340 --vix 15.5 --qqq-gamma negative
python3 nq_range.py --price 26000 --yesterday 260 --week 280 --month 340 --vix 15.5 --qqq-gamma negative --night 240                   # just before the open
python3 nq_range.py --price 26000 --yesterday 260 --week 280 --month 340 --vix 15.5 --qqq-gamma negative --so-far 230 --at 12:00      # during the session
python3 -m pytest
```
`--file` takes daily candles with columns high, low, close (a TradingView export works). Use QQQ or NDX: their daily candles cover the regular session only. NQ's cover the whole night too. `--night` is NQ's high minus low from 18:00 the evening before to 9:29 New York.

## On TradingView
`tradingview/nq_range_forecast.pine` puts the forecast on your chart, so there's nothing to type except the gamma signs and the big releases.
1. Open an NQ1! or MNQ1! chart of 15 minutes or less, then Pine Editor, paste the file, Add to chart.
2. In its settings, pick last night's QQQ and SPY gamma sign, and Fed, CPI or Jobs if there is one.
3. The table shows the expected range, the 50% and 80% bands, and how much of it is used up. It adds the range of the night at 9:30 by itself (on a chart with extended hours), updates every half hour from 10:00 to 15:30, and shows how often a new high or low still comes. It also marks weak closes (bottom fifth of the session at 15:55) and has an alert for them. On a 15-minute chart those are read at 16:00.

It was run in PineTS, an open-source Pine engine, on real Nasdaq bars from July to November 2026: the same numbers as the Python model at every half hour of every session with full history, on 5 and 15-minute charts. It hasn't been checked on TradingView itself.
It needs about a month of history on the chart's symbol. The first sessions use fewer than 22 days.

## What it uses
| Input | Effect on the forecast, everything else equal |
|---|---|
| Ranges of the last 1, 5 and 22 sessions, and VIX | the base |
| Negative SPY dealer gamma at the last close | +11% |
| Negative QQQ dealer gamma at the last close | +10% |
| Fed decision day / CPI day / jobs report day | +24% / +18% / +8% |
| A night twice as wide (18:00 to 9:29), at 9:30 only | +16% |

**Gamma sign:** open interest x gamma, calls plus, puts minus, every expiry after today.

## How it was tested
- **SPY gamma, strict test:** on years kept aside (2008 to 2010 and 2019 to 2025), Nasdaq ranges after negative gamma were 8.8% wider than recent volatility, ranges, VIX and QQQ option prices predicted. t = 4.27, needed 3.90 after counting every earlier test. A second program gives 4.16, and official QQQ highs and lows give 4.61.
- **QQQ gamma:** spotted after those years were open, then locked and tested on 2026: +12.7%, t = 2.6.
- **The tool:** forecasting each year from 2015 to 2025 with only earlier years, its squared error is 23% below the 14-day average range (t = 9.4). The 80% band held on 80% of days from 2019 to 2025 (built on 2008 to 2018) and on 83% in 2026.
- **The night, strict test:** on years kept aside (2005 to June 2010, and 20 March to November 2026) a night twice as wide went with a 16% wider day, on top of the other inputs. t = 8.6, needed 4.2. A second program gives 8.2, and 2005 to 2010 alone 8.2. The idea is from Febo (October 2026), who found it on 2010 to March 2026.
- **During the session:** built on 2011 to 2018, checked on 2019 to November 2026.

| | Evening before | 9:30, with the night | 10:00 | 12:00 | 14:00 | 15:30 |
|---|---|---|---|---|---|---|
| Typical miss | 25% | 24% | 22% | 18% | 13% | 4% |
| The 80% band held on | 82% | 82% | 81% | 78% | 76% | 72% of days |
| High and low of the day both in | | | 0% | 19% | 40% | 65% of days |

The night helps most on CPI days: since 2019 the evening forecast alone was 16% too low on them, with the night 4%. From 10:00 on it adds nothing, because the session's own range says it all.

- **Limits:** the typical miss the evening before is still about 25%. It says nothing about direction. One-day options already price in most of the gamma effect.

## Who did what

This is an AI-assisted project. Claude wrote most of the code, ran the tests and drafted this page. I set the questions, and I use the project to learn how a strategy is tested properly.

## Files
- `model.json`: the coefficients, built on April 2011 to 12 December 2025
- `tradingview/nq_range_forecast.pine`: the same tool as a TradingView indicator

Chains: github.com/anahatsingh-ui/options-dataset-hist (MIT) and github.com/oceanyang2024/qqq-option (MIT). Research, not financial advice.
