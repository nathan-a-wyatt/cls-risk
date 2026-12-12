"""Helpers for downloading data from NDAWN (North Dakota Agricultural Weather Network).

Approach adapted from fun/ndawn_retrieve.R in the ND Delta T project
(https://github.com/raproulx/nddeltat): NDAWN serves CSV tables at
https://ndawn.ndsu.nodak.edu/table.csv with query parameters.
"""
from __future__ import annotations

import io
import time
from typing import Iterable

import pandas as pd
import requests

BASE = "https://ndawn.ndsu.nodak.edu/table.csv"
HEADERS = {"User-Agent": "cls-risk (github.com/nathan-a-wyatt/cls-risk)"}

# NDAWN hourly variable codes (English units: deg F, inches)
HOURLY_VARS = {
    "hdt": "air_temp_f",      # Avg Air Temp
    "hdrh": "rh_pct",         # Avg Rel Hum
    "hdr": "rain_in",         # Total Rainfall
    "hddp": "dewpoint_f",     # Avg Dew Point
}


def _get(params: list[tuple[str, str]], tries: int = 5) -> str:
    last = None
    for i in range(tries):
        try:
            r = requests.get(BASE, params=params, headers=HEADERS, timeout=300)
            if r.status_code == 200 and r.text.startswith("Data from"):
                return r.text
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:  # network hiccup
            last = str(e)
        time.sleep(10 * (i + 1))
    raise RuntimeError(f"NDAWN request failed after {tries} tries: {last}")


def _parse(text: str) -> pd.DataFrame:
    lines = text.splitlines()
    header = next(l for l in lines[:6] if l.startswith("Station Name"))
    start = lines.index(header) + 2  # skip the units line
    cols, seen = [], {}
    for h in header.split(","):
        if h in seen:
            seen[h] += 1
            cols.append(f"{h}.{seen[h]}")
        else:
            seen[h] = 0
            cols.append(h)
    body = "\n".join(l for l in lines[start:] if l.strip())
    if not body:
        return pd.DataFrame(columns=cols)
    return pd.read_csv(io.StringIO(body), header=None, names=cols,
                       na_values=["", "M", "N/A"], low_memory=False)


def _chunks(seq: list, n: int) -> Iterable[list]:
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _key(lat, lon) -> str:
    return f"{float(lat):.4f},{float(lon):.4f}"


def attach_station_ids(df: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    """NDAWN CSV rows carry name/lat/lon but not the numeric id; match on lat/lon."""
    lut = {_key(a, b): sid for sid, a, b in stations[["station_id", "latitude", "longitude"]].itertuples(index=False)}
    df = df.copy()
    df["station_id"] = [lut.get(_key(a, b)) for a, b in zip(df["Latitude"], df["Longitude"])]
    return df[df["station_id"].notna()].assign(station_id=lambda d: d["station_id"].astype(int))


def fetch_hourly(station_ids: list[int], begin: str, end: str, stations: pd.DataFrame,
                 batch: int = 10) -> pd.DataFrame:
    """Hourly temp, RH, rain and dew point. Hour stamps are CST hour-ending (100..2400)."""
    out = []
    for grp in _chunks(list(station_ids), batch):
        params = [("station", str(s)) for s in grp]
        params += [("variable", v) for v in HOURLY_VARS]
        params += [("ttype", "hourly"), ("quick_pick", ""), ("begin_date", begin), ("end_date", end)]
        df = _parse(_get(params))
        if df.empty:
            continue
        df = attach_station_ids(df, stations)
        ren = {"Avg Air Temp": "air_temp_f", "Avg Rel Hum": "rh_pct",
               "Total Rainfall": "rain_in", "Avg Dew Point": "dewpoint_f"}
        df = df.rename(columns=ren)
        date = pd.to_datetime(dict(year=df["Year"], month=df["Month"], day=df["Day"]))
        df["ts_end_cst"] = date + pd.to_timedelta(df["Hour"].astype(int) // 100, unit="h")
        out.append(df[["station_id", "ts_end_cst"] + list(ren.values())])
    if not out:
        return pd.DataFrame(columns=["station_id", "ts_end_cst"] + list(HOURLY_VARS.values()))
    res = pd.concat(out, ignore_index=True)
    for c in HOURLY_VARS.values():
        res[c] = pd.to_numeric(res[c], errors="coerce")
    return res.sort_values(["station_id", "ts_end_cst"]).reset_index(drop=True)


def fetch_div(station_ids: list[int], end: str, stations: pd.DataFrame, batch: int = 20) -> pd.DataFrame:
    """NDAWN's own Sugarbeet Cercospora Daily Infection Values (season starts ~Jun 15)."""
    out = []
    for grp in _chunks(list(station_ids), batch):
        params = [("ttype", "sbc")] + [("station", str(s)) for s in grp] + [("end_date", end)]
        df = _parse(_get(params))
        if df.empty:
            continue
        df = attach_station_ids(df, stations)
        df["date"] = pd.to_datetime(dict(year=df["Year"], month=df["Month"], day=df["Day"])).dt.strftime("%Y-%m-%d")
        df = df.rename(columns={
            "Daily Infection Value": "div",
            "Two-Day Total Infection Value": "div_2day",
            "14-Day Accumulated Infection Values": "div_14day",
            "21-Day Accumulated Infection Values": "div_21day",
            "Season Total Infection Values": "div_season",
            "Daily Infection Value Flag": "div_flag",
        })
        out.append(df[["date", "station_id", "div", "div_flag", "div_2day", "div_14day", "div_21day", "div_season"]])
    if not out:
        return pd.DataFrame()
    return pd.concat(out, ignore_index=True)
