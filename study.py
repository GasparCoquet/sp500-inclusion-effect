"""Event study of S&P 500 additions: run-up and reversal against SPY, net of costs.

Rules are fixed in README.md (written before the first run).
Run: python -P study.py data/events.csv data/prices.pkl ticker_fixes.csv results
"""
import sys

import numpy as np
import pandas as pd

COST = 0.0010                       # 10 bp a side
ROUND_TRIP = 2 * COST               # entry + exit
SPLIT = pd.Timestamp("2019-01-01")  # in sample before, out of sample from (on T0)
PRE_DAYS = 60                       # trading days of history needed before the announcement
HOLD = 5                            # reversal holding period, trading days
MIN_VOL_RATIO = 3.0                 # index-trade footprint: volume on T0 vs its pre-announcement median


def load(events_path, prices_path, fixes_path):
    events = pd.read_csv(events_path, parse_dates=["effective", "announced"])
    events = events[(events["effective"] >= "2010-01-01") & events["announced"].notna()].copy()
    fixes = pd.read_csv(fixes_path)
    rename = dict(zip(fixes.loc[fixes.action == "rename", "wiki_ticker"],
                      fixes.loc[fixes.action == "rename", "yahoo_symbol"]))
    excluded = set(fixes.loc[fixes.action == "exclude", "wiki_ticker"])
    events["symbol"] = [None if t in excluded else rename.get(t, t.replace(".", "-"))
                        for t in events["ticker"]]
    return events, pd.read_pickle(prices_path)


def event_row(ev, px, spy, days):
    """Returns of one event, or the reason it is dropped."""
    a, e = ev.announced, ev.effective
    i_entry = days.searchsorted(a, side="right")     # first trading day strictly after the announcement
    i_a = i_entry - 1                                # last close before the news (S&P announces after the close)
    i_t0 = days.searchsorted(e, side="left") - 1     # last trading day before the effective date: index funds buy at its close
    if i_t0 + HOLD >= len(days):
        return {"drop": "not yet happened"}
    if i_a - PRE_DAYS < 0 or i_t0 < i_a:
        return {"drop": "dates out of range"}

    s = px.reindex(days)
    need = [i_a - PRE_DAYS, i_a, i_entry, i_t0, i_t0 + HOLD]
    if s["Close"].iloc[need].isna().any() or s["Open"].iloc[i_entry] != s["Open"].iloc[i_entry]:
        return {"drop": "no prices around the event"}   # spin-offs, new listings, gaps

    vol_before = s["Volume"].iloc[i_a - PRE_DAYS:i_a].median()
    vol_ratio = s["Volume"].iloc[i_t0] / vol_before if vol_before > 0 else np.nan

    c, o = s["Close"], s["Open"]
    sc, so = spy["Close"], spy["Open"]
    out = {
        "t0": days[i_t0],
        "days_held": i_t0 - i_entry + 1,
        "vol_ratio": vol_ratio,
        # the jump between the last close before the news and the next open: nobody can trade it
        "gap_ex": (o.iloc[i_entry] / c.iloc[i_a] - 1) - (so.iloc[i_entry] / sc.iloc[i_a] - 1),
        # reversal: short the stock at the T0 close, cover HOLD days later; long SPY against it
        "rev_ex": -((c.iloc[i_t0 + HOLD] / c.iloc[i_t0] - 1) - (sc.iloc[i_t0 + HOLD] / sc.iloc[i_t0] - 1)),
    }
    if i_entry <= i_t0:
        # run-up: buy at the first open after the news, sell at the T0 close; short SPY against it
        out["runup_ex"] = (c.iloc[i_t0] / o.iloc[i_entry] - 1) - (sc.iloc[i_t0] / so.iloc[i_entry] - 1)
    else:
        out["runup_ex"] = np.nan                      # announced too late: no day to hold
    out["runup_net"] = out["runup_ex"] - ROUND_TRIP
    out["rev_net"] = out["rev_ex"] - ROUND_TRIP
    return out


def stats(df, col):
    """Mean and t-stat with events on the same T0 averaged into one observation."""
    d = df.dropna(subset=[col])
    g = d.groupby("t0")[col].mean()
    n = len(g)
    if n < 3:
        return {"events": len(d), "dates": n, "mean": np.nan, "t": np.nan, "hit": np.nan}
    return {"events": len(d), "dates": n, "mean": g.mean(),
            "t": g.mean() / (g.std(ddof=1) / np.sqrt(n)), "hit": (g > 0).mean()}


def table(df, title):
    lines = [title]
    for period, mask in [("2010-2018 in sample", df.t0 < SPLIT),
                         ("2019-2026 out of sample", df.t0 >= SPLIT),
                         ("2010-2026 all", df.t0.notna())]:
        sub = df[mask]
        for col, label in [("gap_ex", "announcement gap (untradable)"),
                           ("runup_ex", "run-up gross"), ("runup_net", "run-up net"),
                           ("rev_ex", "reversal gross"), ("rev_net", "reversal net")]:
            r = stats(sub, col)
            lines.append(f"  {period:24s} {label:30s} events {r['events']:3d}  dates {r['dates']:3d}  "
                         f"mean {r['mean'] * 100:+6.2f}%  t {r['t']:+5.2f}  dates>0 {r['hit'] * 100:4.0f}%")
    return lines


def main(events_path, prices_path, fixes_path, out_dir):
    events, prices = load(events_path, prices_path, fixes_path)
    spy = prices["SPY"]
    days = spy.index

    rows, funnel = [], {"dated events since 2010": len(events)}
    for ev in events.itertuples():
        if ev.symbol is None:
            rows.append({"drop": "ticker reused by another company"})
        elif ev.symbol not in prices:
            rows.append({"drop": "no Yahoo data (delisted)"})
        else:
            rows.append(event_row(ev, prices[ev.symbol], spy, days))
    res = pd.concat([events.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    for reason, n in res["drop"].value_counts().items():
        funnel[f"dropped: {reason}"] = n

    kept = res[res["drop"].isna()].copy()
    no_footprint = ~(kept["vol_ratio"] >= MIN_VOL_RATIO)    # a missing ratio is no evidence either: dropped
    funnel[f"dropped: volume on T0 < {MIN_VOL_RATIO:.0f}x (ticker or date wrong)"] = int(no_footprint.sum())
    final = kept[~no_footprint]
    funnel["events in the study"] = len(final)

    res.to_csv(f"{out_dir}/events_returns.csv", index=False)
    lines = ["EVENT FUNNEL"] + [f"  {k:60s} {v}" for k, v in funnel.items()]
    lines += [""] + table(final, "MAIN STUDY (excess return vs SPY, costs 10 bp a side)")
    lines += [""] + table(kept, "ROBUSTNESS: without the volume filter")
    lines += [""] + table(final[final["press_release"]], "ROBUSTNESS: dated by an S&P press release only")

    lines += ["", "BY YEAR OF T0 (event means, net)"]
    by_year = final.groupby(final["t0"].dt.year).agg(
        events=("ticker", "size"), runup_net=("runup_net", "mean"), rev_net=("rev_net", "mean"),
        gap=("gap_ex", "mean"))
    for y, r in by_year.iterrows():
        lines.append(f"  {y}  events {r.events:3.0f}  gap {r.gap * 100:+6.2f}%  "
                     f"run-up net {r.runup_net * 100:+6.2f}%  reversal net {r.rev_net * 100:+6.2f}%")

    lines += ["", "GATE (fixed in README before the first run): out of sample mean > 0 and t >= 3"]
    oos = final[final.t0 >= SPLIT]
    for col, label in [("runup_net", "run-up"), ("rev_net", "reversal")]:
        r = stats(oos, col)
        verdict = "PASS" if r["mean"] > 0 and r["t"] >= 3 else "FAIL"
        lines.append(f"  {label:9s} {verdict}  (mean {r['mean'] * 100:+.2f}%, t {r['t']:+.2f}, {r['dates']} rebalance dates)")

    text = "\n".join(lines)
    open(f"{out_dir}/summary.txt", "w", encoding="utf-8").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:5])
