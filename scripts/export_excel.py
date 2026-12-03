#!/usr/bin/env python3
"""Zet de dagwaarden uit WeerKempen_jaren_<jaar>.xlsx om naar data/dagwaarden.csv.

Eenmalig (of opnieuw na correcties in Excel):
    python scripts/export_excel.py /pad/naar/WeerKempen_jaren_2026.xlsx

De datum volgt uit het rijnummer (rij 2 = 1 januari), net zoals de formules in het
werkboek: kolom A bevat in sommige bladen datums van een sjabloonjaar.
Kolommen worden op hun kop gezocht (TMIN, TMAX, Ptot, WMAX); 2020 heeft geen WMAX.
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import openpyxl
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weerdata  # noqa: E402

KOPPEN = {"TMIN": "tmin", "TMAX": "tmax", "PTOT": "neerslag", "WMAX": "windstoot"}


def number(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("excel", type=Path)
    p.add_argument("--tot", type=dt.date.fromisoformat, help="laatste dag die meegaat")
    args = p.parse_args()

    wb = openpyxl.load_workbook(args.excel, data_only=True, read_only=True)
    rows = []
    for name in wb.sheetnames:
        if not (name.isdigit() and len(name) == 4):
            continue
        jaar = int(name)
        ws = wb[name]
        data = list(ws.iter_rows(values_only=True))
        kop = {str(h).strip().upper(): i for i, h in enumerate(data[0]) if h is not None}
        cols = {naam: kop.get(k) for k, naam in KOPPEN.items()}
        n_dagen = 366 if pd.Timestamp(jaar, 12, 31).dayofyear == 366 else 365
        for i in range(n_dagen):
            r = data[1 + i] if 1 + i < len(data) else ()
            vals = {naam: (number(r[c]) if c is not None and c < len(r) else None)
                    for naam, c in cols.items()}
            if vals["tmin"] is None and vals["tmax"] is None:
                continue
            dag = dt.date(jaar, 1, 1) + dt.timedelta(days=i)
            if args.tot and dag > args.tot:
                continue
            rows.append({"datum": pd.Timestamp(dag), **vals})
    df = pd.DataFrame(rows).set_index("datum")
    weerdata.save(df)
    print(f"{len(df)} dagen weggeschreven ({df.index.min():%d/%m/%Y} – {df.index.max():%d/%m/%Y}) "
          f"naar {weerdata.CSV_PATH.relative_to(weerdata.ROOT)}")


if __name__ == "__main__":
    main()
