"""Download daily prices (Yahoo, split and dividend adjusted) for every added stock and SPY.

Also records Yahoo's company name for each symbol, so a ticker that now belongs to
another company (tickers get reused) is caught before it pollutes the study.
Incremental: symbols already in the price file are not downloaded again.

Run: python -P fetch_prices.py data/events.csv data/prices.pkl data/yahoo_names.csv ticker_fixes.csv
"""
import os
import sys
import time

import pandas as pd
import yfinance as yf


def yahoo_symbols(events, fixes):
    """Wikipedia ticker -> Yahoo symbol, after renames; excluded tickers map to None."""
    rename = dict(zip(fixes.loc[fixes.action == "rename", "wiki_ticker"],
                      fixes.loc[fixes.action == "rename", "yahoo_symbol"]))
    excluded = set(fixes.loc[fixes.action == "exclude", "wiki_ticker"])
    out = {}
    for t in events["ticker"]:
        out[t] = None if t in excluded else rename.get(t, t.replace(".", "-"))   # BRK.B -> BRK-B
    return out


def main(events_path, prices_path, names_path, fixes_path):
    events = pd.read_csv(events_path, parse_dates=["effective", "announced"])
    events = events[(events["effective"] >= "2010-01-01") & events["announced"].notna()]
    fixes = pd.read_csv(fixes_path)
    wanted = sorted({s for s in yahoo_symbols(events, fixes).values() if s}) + ["SPY"]

    prices = pd.read_pickle(prices_path) if os.path.exists(prices_path) else {}
    missing = [s for s in wanted if s not in prices]
    if missing:
        raw = yf.download(missing, start="2009-06-01", auto_adjust=True, actions=False,
                          group_by="ticker", threads=True, progress=False)
        for s in missing:
            if s in raw.columns.get_level_values(0):
                df = raw[s].dropna(how="all")
                if len(df):
                    prices[s] = df[["Open", "High", "Low", "Close", "Volume"]]
        pd.to_pickle(prices, prices_path)
    print(f"{sum(s in prices for s in wanted)} of {len(wanted)} symbols have Yahoo data")

    names = pd.read_csv(names_path) if os.path.exists(names_path) else pd.DataFrame(columns=["symbol", "yahoo_name"])
    new = []
    for s in prices:
        if s == "SPY" or s in set(names["symbol"]):
            continue
        try:
            info = yf.Ticker(s).get_info()
            new.append({"symbol": s, "yahoo_name": info.get("longName") or info.get("shortName")})
        except Exception as exc:                # a failed lookup is recorded, not guessed
            new.append({"symbol": s, "yahoo_name": None, "error": str(exc)[:80]})
        time.sleep(0.2)
    names = pd.concat([names, pd.DataFrame(new)], ignore_index=True)
    names.to_csv(names_path, index=False)
    for n in new:
        print("  new name:", n["symbol"], "->", n["yahoo_name"])


if __name__ == "__main__":
    main(*sys.argv[1:5])
