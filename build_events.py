"""Build the event table: one row per S&P 500 addition, with its announcement date.

Source: Wikipedia "Historical components of the S&P 500" (saved in data/wiki_hist.html).
- Effective date and added ticker come from the changes table.
- The announcement date comes from the row's citations: the S&P DJI press release
  ("X Set to Join S&P 500") or a news article, dated the day the change was made public.
  This is the point-in-time date: the first day anyone could trade on the news.

Run: python -P build_events.py data/wiki_hist.html data/events.csv
"""
import io
import re
import sys

import pandas as pd
from bs4 import BeautifulSoup

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_MDY = re.compile(rf"\b({MONTHS}) (\d{{1,2}}), (\d{{4}})")   # March 4, 2016
DATE_DMY = re.compile(rf"\b(\d{{1,2}}) ({MONTHS}) (\d{{4}})")    # 4 March 2016
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")            # 2016-03-04
# Dates that are not publication dates: when the page was read or archived.
NOT_PUBLISHED = re.compile(r"(Retrieved|Archived from the original on|archived from the original on|Archived)\s+"
                           rf"(({MONTHS}) \d{{1,2}}, \d{{4}}|\d{{1,2}} ({MONTHS}) \d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})")
# A citation counts as the announcement only if its title is about joining the index.
ABOUT_JOINING = re.compile(r"join|replace|to be added|added to|enter|inclusion|S&P 500", re.I)


def publication_date(text):
    """First date in a citation that is not a 'Retrieved' or 'Archived' date."""
    text = NOT_PUBLISHED.sub(" ", text)
    found = []
    for m in DATE_MDY.finditer(text):
        found.append((m.start(), pd.Timestamp(f"{m.group(1)} {m.group(2)} {m.group(3)}")))
    for m in DATE_DMY.finditer(text):
        found.append((m.start(), pd.Timestamp(f"{m.group(2)} {m.group(1)} {m.group(3)}")))
    for m in DATE_ISO.finditer(text):
        found.append((m.start(), pd.Timestamp(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")))
    return min(found)[1] if found else None


def main(html_path, out_path):
    html = open(html_path, encoding="utf-8").read()
    soup = BeautifulSoup(html, "lxml")

    # Footnote [n] is the n-th item of the reference list (Wikipedia numbers them in order of first use).
    refs = [li.get_text(" ", strip=True) for li in soup.select("ol.references > li")]

    table = pd.read_html(io.StringIO(html))[0]
    table.columns = ["effective", "ticker", "name", "removed_ticker", "removed_name", "reason", "refs"]
    table["effective"] = pd.to_datetime(table["effective"])
    adds = table[table["ticker"].notna()].copy()

    rows = []
    for _, r in adds.iterrows():
        notes = re.findall(r"\[(\d+)\]", f"{r['refs']} {r['reason']}")
        best, best_title = None, ""
        for n in notes:
            text = refs[int(n) - 1]
            title = re.search(r'"([^"]+)"', text)
            title = title.group(1) if title else text[:120]
            date = publication_date(text)
            # Keep a citation dated before the effective date and at most 45 days before it.
            if date is None or not ABOUT_JOINING.search(title):
                continue
            if not (r["effective"] - pd.Timedelta(days=45) <= date < r["effective"]):
                continue
            if best is None or date < best:       # earliest public date = the announcement
                best, best_title = date, title
        rows.append({
            "effective": r["effective"].date(),
            "ticker": r["ticker"],
            "name": r["name"],
            "removed_ticker": r["removed_ticker"],
            "reason": r["reason"],
            "announced": best.date() if best is not None else None,
            "source_title": best_title,
            "press_release": "Set to Join" in best_title or "set to join" in best_title.lower(),
        })

    events = pd.DataFrame(rows).sort_values("effective")
    events.to_csv(out_path, index=False)
    recent = events[pd.to_datetime(events["effective"]) >= "2010-01-01"]
    print(f"{len(events)} additions, {len(recent)} since 2010, "
          f"{recent['announced'].notna().sum()} of those with an announcement date")
    by_year = recent.groupby(pd.to_datetime(recent["effective"]).dt.year).agg(
        events=("ticker", "size"), dated=("announced", lambda s: s.notna().sum()))
    print(by_year.to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
