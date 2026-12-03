#!/usr/bin/env python3
"""Neemt de dagwaarden uit WeerKempen_jaren_<jaar>.xlsx over in data/dagwaarden.csv.

Excel gaat altijd voor: elke dag die in het werkboek staat, krijgt de waarden uit Excel
(ook lege velden). Dagen die enkel in de CSV staan (bv. al opgehaald door GitHub maar nog
niet in Excel), blijven behouden.

    python scripts/export_excel.py /pad/naar/WeerKempen_jaren_2026.xlsx [--proef]

De datum volgt uit het rijnummer (rij 2 = 1 januari), net zoals de formules in het
werkboek: kolom A bevat in sommige bladen datums van een sjabloonjaar.
Kolommen worden op hun kop gezocht (TMIN, TMAX, Ptot, WMAX); 2020 heeft geen WMAX.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import openpyxl
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weerdata as w  # noqa: E402

KOPPEN = {"TMIN": "tmin", "TMAX": "tmax", "PTOT": "neerslag", "WMAX": "windstoot"}
VELDEN = w.COLUMNS[1:]


def number(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def read_excel(path: Path) -> pd.DataFrame:
    """Alle dagen met een Tmin of Tmax uit de jaarbladen ('2010', '2011', ...)."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = []
    for name in wb.sheetnames:
        if not (name.isdigit() and len(name) == 4):
            continue
        jaar = int(name)
        data = list(wb[name].iter_rows(values_only=True))
        if not data:
            continue
        kop = {str(h).strip().upper(): i for i, h in enumerate(data[0]) if h is not None}
        cols = {naam: kop.get(k) for k, naam in KOPPEN.items()}
        n_dagen = pd.Timestamp(jaar, 12, 31).dayofyear
        for i in range(n_dagen):
            r = data[1 + i] if 1 + i < len(data) else ()
            vals = {naam: (number(r[c]) if c is not None and c < len(r) else None)
                    for naam, c in cols.items()}
            if vals["tmin"] is None and vals["tmax"] is None:
                continue
            rows.append({"datum": pd.Timestamp(dt.date(jaar, 1, 1) + dt.timedelta(days=i)), **vals})
    wb.close()
    return pd.DataFrame(rows, columns=["datum", *VELDEN]).set_index("datum").astype(float)


def merge(csv: pd.DataFrame, excel: pd.DataFrame) -> pd.DataFrame:
    """Excel gaat voor; dagen die enkel in de CSV staan, blijven behouden."""
    out = csv.reindex(csv.index.union(excel.index)).astype(float)
    out.loc[excel.index, VELDEN] = excel[VELDEN].values
    return out


def _fmt(v) -> str:
    return "" if pd.isna(v) else f"{v:g}"


def changes(old: pd.DataFrame, new: pd.DataFrame) -> list[tuple[pd.Timestamp, str]]:
    """Dagen die verschillen, met een korte beschrijving (vergelijking zoals in de CSV)."""
    out = []
    for d in new.index:
        a = old.loc[d] if d in old.index else None
        diffs = []
        for f in VELDEN:
            va = "" if a is None else _fmt(a[f])
            vb = _fmt(new.loc[d, f])
            if va != vb:
                diffs.append(f"{f} {va or '–'} → {vb or '–'}")
        if diffs:
            out.append((d, ", ".join(diffs)))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("excel", type=Path)
    p.add_argument("--proef", action="store_true", help="enkel tonen wat er zou veranderen")
    args = p.parse_args()

    csv = w.load()
    new = merge(csv, read_excel(args.excel))
    diff = changes(csv, new)
    for d, txt in diff[:50]:
        print(f"{d:%d/%m/%Y}: {txt}")
    if len(diff) > 50:
        print(f"... en nog {len(diff) - 50} dagen")
    if not diff:
        print("Geen verschillen met Excel.")
    elif not args.proef:
        w.save(new)
        print(f"{len(diff)} dag(en) bijgewerkt in {w.CSV_PATH.relative_to(w.ROOT)}")


if __name__ == "__main__":
    main()
