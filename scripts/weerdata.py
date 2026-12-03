"""Gedeelde functies: dagwaarden lezen/schrijven, Weather Underground en klimatologie."""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "dagwaarden.csv"
COLUMNS = ["datum", "tmin", "tmax", "neerslag", "windstoot"]

STATION = "IMERKS1"
API_URL = "https://api.weather.com/v2/pws/history/daily"
# Neerslag t.e.m. deze waarde (mm) telt als 0: één tik van de regenmeter is meestal dauw of rijp.
NEERSLAG_DREMPEL = 0.2
EERSTE_JAAR = 2010  # begin van de referentieperiode


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------

def load() -> pd.DataFrame:
    """Alle dagwaarden, met datum als index (DatetimeIndex)."""
    df = pd.read_csv(CSV_PATH, parse_dates=["datum"]).set_index("datum").sort_index()
    return df


def save(df: pd.DataFrame) -> None:
    out = df.sort_index().reset_index()
    out["datum"] = out["datum"].dt.strftime("%Y-%m-%d")
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV_PATH, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for row in out[COLUMNS].itertuples(index=False):
            w.writerow([row[0]] + ["" if pd.isna(v) else f"{v:g}" for v in row[1:]])


# --------------------------------------------------------------------------
# Weather Underground (officiële PWS-API, sleutel van de stationseigenaar)
# --------------------------------------------------------------------------

@dataclass
class DayData:
    tmin: float | None
    tmax: float | None
    neerslag: float | None
    windstoot: float | None


def round1(x):
    """Op 1 decimaal, zoals in het weerdagboek (0,25 mm -> 0,2; 1,78 mm -> 1,8)."""
    return None if x is None else round(float(x), 1)


def fetch_day(day: dt.date, api_key: str) -> DayData | None:
    """Dagsamenvatting van het station voor één kalenderdag (lokale tijd)."""
    query = urlencode({
        "stationId": STATION, "format": "json", "units": "m",
        "numericPrecision": "decimal", "date": day.strftime("%Y%m%d"), "apiKey": api_key,
    })
    req = Request(f"{API_URL}?{query}",
                  headers={"Accept": "application/json", "User-Agent": "weerstation-noorderkempen"})
    try:
        with urlopen(req, timeout=30) as resp:
            body = resp.read() if resp.status != 204 else b""
    except HTTPError as e:
        if e.code == 204:
            return None
        raise
    if not body.strip():
        return None
    obs = json.loads(body).get("observations") or []
    obs = [o for o in obs if str(o.get("obsTimeLocal", "")).startswith(day.isoformat())] or obs
    if not obs:
        return None
    m = obs[0].get("metric") or {}
    if m.get("tempHigh") is None or m.get("tempLow") is None:
        return None
    p = round1(m.get("precipTotal"))
    if p is not None and p <= NEERSLAG_DREMPEL:
        p = 0.0
    return DayData(tmin=round1(m.get("tempLow")), tmax=round1(m.get("tempHigh")),
                   neerslag=p, windstoot=round1(m.get("windgustHigh")))


def api_key() -> str:
    key = os.environ.get("WU_API_KEY", "").strip()
    if not key:
        f = Path.home() / ".wu_api_key"
        key = f.read_text().strip() if f.exists() else ""
    if not key:
        raise SystemExit("Geen API-sleutel: zet WU_API_KEY (GitHub: repository secret).")
    return key


# --------------------------------------------------------------------------
# Klimatologie — zelfde definities als in WeerKempen_jaren.xlsx
# (dagen uitgelijnd op dagnummer in het jaar, zoals de rijen in Excel)
# --------------------------------------------------------------------------

def with_doy(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["jaar"] = out.index.year
    out["dag"] = out.index.dayofyear
    out["tgem"] = (out["tmin"] + out["tmax"]) / 2
    out["pcum"] = out.groupby("jaar")["neerslag"].transform(lambda s: s.fillna(0).cumsum())
    return out


def climatology(df: pd.DataFrame, jaar: int) -> pd.DataFrame:
    """Normalen per dagnummer over EERSTE_JAAR .. jaar-1 (zoals blad 'Gemiddelde')."""
    d = with_doy(df)
    ref = d[(d["jaar"] >= EERSTE_JAAR) & (d["jaar"] < jaar)]
    g = ref.groupby("dag")
    clim = pd.DataFrame({
        "tmin": g["tmin"].mean(),
        "tmax": g["tmax"].mean(),
        "neerslag": g["neerslag"].mean(),
        "tmin_record": g["tmin"].min(),
        "tmax_record": g["tmax"].max(),
        "pcum_min": g["pcum"].min(),
        "pcum_max": g["pcum"].max(),
    })
    clim["tgem"] = (clim["tmin"] + clim["tmax"]) / 2
    clim["pcum"] = clim["neerslag"].fillna(0).cumsum()
    return clim.reindex(range(1, 367))


def year_series(df: pd.DataFrame, jaar: int, clim: pd.DataFrame) -> pd.DataFrame:
    """Dagwaarden van één jaar + afwijking t.o.v. de normaal."""
    d = with_doy(df)
    y = d[d["jaar"] == jaar].set_index("dag")
    y["tano"] = y["tgem"] - clim.loc[y.index, "tgem"]
    # gecentreerd 7-daags gemiddelde, zoals AVERAGE(G r-3 : G r+3) in Excel
    y["tano_s"] = y["tano"].rolling(7, center=True, min_periods=1).mean()
    return y


def records(y: pd.DataFrame, clim: pd.DataFrame):
    """Dagnummers waarop het dagrecord geëvenaard of gebroken werd: (warm, koud)."""
    c = clim.reindex(y.index)
    warm = y.index[y["tmax"] >= c["tmax_record"]]
    koud = y.index[y["tmin"] <= c["tmin_record"]]
    return warm, koud


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    """Maandtemperatuur = (gem. Tmin + gem. Tmax) / 2, neerslag = maandsom, per jaar."""
    m = df.groupby([df.index.year, df.index.month]).agg(
        tmin=("tmin", "mean"), tmax=("tmax", "mean"), neerslag=("neerslag", "sum"),
        dagen=("tmax", "count"))
    m.index.names = ["jaar", "maand"]
    m["temp"] = (m["tmin"] + m["tmax"]) / 2
    m["pcum"] = m.groupby(level="jaar")["neerslag"].cumsum()
    return m
