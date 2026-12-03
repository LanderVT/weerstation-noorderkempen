#!/usr/bin/env python3
"""Haalt ontbrekende volledige dagen op bij Weather Underground en voegt ze toe aan
data/dagwaarden.csv. Dagen die de laatste 10 dagen nog ontbraken, worden opnieuw geprobeerd.

    WU_API_KEY=... python scripts/update_data.py
"""

import datetime as dt
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weerdata as w  # noqa: E402

TZ = ZoneInfo("Europe/Brussels")
HERKANSING = 10   # zoveel dagen terug worden gaten opnieuw geprobeerd
MAX_DAGEN = 60    # per run (de API laat 30 oproepen per minuut en 1500 per dag toe)


def main():
    df = w.load()
    gisteren = dt.datetime.now(TZ).date() - dt.timedelta(days=1)
    laatste = df.index.max().date()
    start = min(laatste + dt.timedelta(days=1), gisteren - dt.timedelta(days=HERKANSING - 1))
    bekend = set(df.index.date)
    todo = [d for d in (start + dt.timedelta(days=i) for i in range((gisteren - start).days + 1))
            if d not in bekend][:MAX_DAGEN]
    if not todo:
        print(f"Niets op te halen: data t.e.m. {laatste:%d/%m/%Y}.")
        return

    key = w.api_key()
    nieuw = {}
    for i, dag in enumerate(todo):
        if i:
            time.sleep(2.1)
        d = w.fetch_day(dag, key)
        if d is None:
            print(f"{dag:%d/%m/%Y}: nog geen gegevens bij {w.STATION}")
            continue
        nieuw[pd.Timestamp(dag)] = [d.tmin, d.tmax, d.neerslag, d.windstoot]
        print(f"{dag:%d/%m/%Y}: Tmin {d.tmin} °C, Tmax {d.tmax} °C, "
              f"neerslag {d.neerslag} mm, windstoot {d.windstoot} km/u")

    if nieuw:
        extra = pd.DataFrame.from_dict(nieuw, orient="index", columns=w.COLUMNS[1:])
        extra.index.name = "datum"
        w.save(pd.concat([df, extra]))
        print(f"{len(nieuw)} dag(en) toegevoegd.")


if __name__ == "__main__":
    main()
