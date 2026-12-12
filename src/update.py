"""Download NDAWN data for a season, run both models, and write the archive CSVs.

Usage:
  python src/update.py                 # current season, through today (skips if out of season)
  python src/update.py --season 2025   # (re)build a whole past season
  python src/update.py --season 2026 --end 2026-08-15

The whole season is recomputed on each run, so late NDAWN corrections and
parameter changes are always reflected in data/archive/<season>/.
"""
from __future__ import annotations

import argparse
import shutil
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ndawn import fetch_div, fetch_hourly
from onset_model import ROOT, load_params, risk_class, run_station


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int)
    ap.add_argument("--end", help="last date to include (YYYY-MM-DD)")
    a = ap.parse_args()
    cfg = load_params()
    today = date.today()
    season = a.season or today.year
    s_start = date.fromisoformat(f"{season}-{cfg['season']['start']}")
    s_end = date.fromisoformat(f"{season}-{cfg['season']['end']}")
    end = date.fromisoformat(a.end) if a.end else min(s_end, today)
    if end < s_start:
        print(f"Season {season} has not started yet (starts {s_start}); nothing to fetch.")
        return
    stations = pd.read_csv(ROOT / "config" / "stations.csv")
    ids = stations["station_id"].tolist()
    outdir = ROOT / "data" / "archive" / str(season)
    outdir.mkdir(parents=True, exist_ok=True)
    meta = stations[["station_id", "station_name", "state"]]

    # --- NDAWN DIV (NDAWN's own computed values) ---
    div = fetch_div(ids, end.isoformat(), stations)
    if not div.empty:
        div = div[div["date"] <= end.isoformat()].merge(meta, on="station_id")
        div = div[["date", "station_id", "station_name", "state", "div", "div_flag", "div_2day",
                   "div_14day", "div_21day", "div_season"]].sort_values(["date", "station_name"])
        div.to_csv(outdir / f"ndawn_div_{season}.csv", index=False)
        print(f"DIV rows: {len(div)}")

    # --- Hourly data -> onset model (fetch in month-sized pieces) ---
    begin = s_start - timedelta(days=1)
    pieces, cur = [], begin
    while cur <= end:
        nxt = min(end, (pd.Timestamp(cur) + pd.offsets.MonthEnd(0)).date())
        print(f"hourly {cur} .. {nxt}")
        pieces.append(fetch_hourly(ids, cur.isoformat(), nxt.isoformat(), stations))
        cur = nxt + timedelta(days=1)
    hourly = pd.concat(pieces, ignore_index=True).drop_duplicates(["station_id", "ts_end_cst"])
    cfg_season = dict(cfg)
    cfg_season["season"] = dict(cfg["season"], end=end.strftime("%m-%d"))
    res = []
    for sid, h in hourly.groupby("station_id"):
        o = run_station(h.drop(columns="station_id"), cfg_season, season)
        if not o.empty:
            o.insert(1, "station_id", sid)
            res.append(o)
    onset = pd.concat(res, ignore_index=True).merge(meta, on="station_id")
    classes = {k: v["index"]["classes"] for k, v in cfg["resolved"].items()}
    onset["risk_class"] = [risk_class(i, classes[v]) for i, v in zip(onset["onset_index"], onset["variant"])]
    cols = ["date", "station_id", "station_name", "state", "variant", "rain_in", "wet_hours",
            "longest_wet_run_h", "wet_run_mean_temp_f", "favorable", "onset_index", "risk_class",
            "missing_hours", "cum_favorable_days", "favorable_days_7d", "cum_onset_index"]
    onset = onset[cols].sort_values(["date", "variant", "station_name"])
    onset.to_csv(outdir / f"onset_{season}.csv", index=False)
    shutil.copy(ROOT / "config" / "model_params.yml", outdir / "model_params_used.yml")
    print(f"onset rows: {len(onset)}; stations: {onset.station_id.nunique()}; through {end}")


if __name__ == "__main__":
    main()
