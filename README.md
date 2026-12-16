# S&P 500 inclusion effect: is any of it tradable after costs?

When S&P announces that a stock will join the S&P 500, index funds have to buy it on a known
date. This project tests whether a trader who only acts after the news is public can still
profit, on every addition from 2010 to 2026.

## Result

Excess return against SPY, net of 10 bp a side. Events on the same rebalance date are averaged
into one observation before the t-statistic.

| Period | Trade | Events | Rebalance dates | Mean | t |
|---|---|---|---|---|---|
| 2019-2026 (out of sample) | Announcement gap: close before the news to the next open (not tradable) | 107 | 71 | +2.68 % | 5.90 |
| 2019-2026 (out of sample) | **Run-up: next open to the index-fund close** | 106 | 70 | +1.04 % | **1.75** |
| 2019-2026 (out of sample) | **Reversal: short for 5 days after** | 107 | 71 | -0.28 % | **-0.45** |
| 2010-2018 (in sample) | Announcement gap (not tradable) | 83 | 71 | +1.47 % | 4.97 |
| 2010-2018 (in sample) | Run-up | 81 | 69 | -1.35 % | -4.42 |
| 2010-2018 (in sample) | Reversal | 83 | 71 | +0.02 % | 0.04 |

**Both trades fail the gate (t ≥ 3 out of sample).** The inclusion premium is priced in the
overnight gap, in the minutes after S&P's release, which comes after the close. From the next
open there is nothing left at t ≥ 3, and the 5-day reversal is zero. In 2010-2018 buying at the
next open even lost money: the opening price overshot and faded by the effective date, but the
sign flipped after 2019, so that is no rule either.

## Rules, fixed before the first run

- **Events:** every S&P 500 addition since 2010 in Wikipedia's
  [Historical components of the S&P 500](https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500).
- **Announcement date (point in time):** the publication date of the S&P press release or news
  article cited for the change. A citation with only a "Retrieved" date is not used.
- **Entry:** S&P announces after the close, so the first trade is the open of the next trading day.
- **Index-fund day (T0):** the last trading day before the effective date. Index funds buy at its close.
- **Run-up trade:** long the stock, short SPY, from that open to the close of T0.
- **Reversal trade:** short the stock, long SPY, from the close of T0 to the close 5 trading days later.
- **Costs:** 10 bp a side, so 20 bp a round trip on every trade.
- **Split:** in sample 2010-2018, out of sample 2019-2026, on T0.
- **Gate:** a trade passes only with a positive mean and t ≥ 3 out of sample. Nothing is tuned,
  so each trade is a single trial.

## Data checks

| Step | Events |
|---|---|
| Additions since 2010 with an announcement date | 282 |
| No Yahoo prices (delisted, so survivorship) | -43 |
| No prices around the event (spin-offs, new listings) | -31 |
| Not yet happened | -2 |
| No index-fund volume on T0 (volume under 3 times its pre-announcement median) | -16 |
| **Events in the study** | **190** |

- **Reused tickers.** Yahoo maps a ticker to its current owner, so an old ticker can return another
  company's prices (MMI is now Marcus & Millichap, FB is now an ETF). Every ticker was checked
  against Yahoo's company name; renames and exclusions are listed with their reason in
  `ticker_fixes.csv`.
- **Effective dates.** The volume peak falls on T0 for 107 of the 109 out-of-sample events. Before
  2019, about 20 Wikipedia dates are one day late; the volume filter removes most of them.
- **Robustness.** Out of sample, the run-up stays below the gate without the volume filter
  (+0.97 %, t 1.66) and on events dated by an S&P press release only (+0.97 %, t 1.62).

## Caveats

- **Survivorship:** Yahoo has no prices for delisted stocks, so additions later acquired or
  bankrupt are missing.
- **Late dates:** a few rows cite a later release than the first announcement. Tesla is dated
  11/12/2020 instead of 16/11/2020; with the true date the out-of-sample t moves from 1.75 to 1.76.
  Dates are not corrected by hand, since only famous cases would get corrected.

## Run

```
pip install pandas numpy yfinance lxml beautifulsoup4
mkdir data results
curl -A "Mozilla/5.0" -o data/wiki_hist.html "https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500"
python -P build_events.py data/wiki_hist.html data/events.csv
python -P fetch_prices.py data/events.csv data/prices.pkl data/yahoo_names.csv ticker_fixes.csv
python -P study.py data/events.csv data/prices.pkl ticker_fixes.csv results
```

Wikipedia and Yahoo change over time, so a fresh download can give slightly different counts.
The `results` folder holds the run of 16/12/2026.
