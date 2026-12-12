"""Experimental CLS infection-onset model. All parameters come from config/model_params.yml."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_params(path: Path | None = None) -> dict:
    cfg = yaml.safe_load(open(path or ROOT / "config" / "model_params.yml"))
    cfg["resolved"] = {k: _merge(cfg["defaults"], v or {}) for k, v in cfg["variants"].items()}
    return cfg


def _longest_run(mask: np.ndarray) -> tuple[int, int]:
    """Return (length, start index) of the longest run of True."""
    best, best_start, cur, start = 0, -1, 0, 0
    for i, m in enumerate(mask):
        if m:
            if cur == 0:
                start = i
            cur += 1
            if cur > best:
                best, best_start = cur, start
        else:
            cur = 0
    return best, best_start


def wet_hours(h: pd.DataFrame, p: dict) -> np.ndarray:
    w = p["wetness"]
    rain = h["rain_in"].to_numpy(dtype=float)
    t = h["air_temp_f"].to_numpy(dtype=float)
    rh = h["rh_pct"].to_numpy(dtype=float)
    td = h["dewpoint_f"].to_numpy(dtype=float)
    rain_wet = np.nan_to_num(rain) >= w["rain_threshold_in"]
    k = int(w.get("rain_carryover_hours", 0) or 0)
    if k > 0:
        rw = rain_wet.copy()
        for lag in range(1, k + 1):
            rw[lag:] |= rain_wet[:-lag]
        rain_wet = rw
    dew = np.zeros(len(h), dtype=bool)
    if w.get("use_rh"):
        dew |= np.nan_to_num(rh) >= w["rh_threshold_pct"]
    if w.get("use_dewpoint_depression"):
        dpd = t - td
        dew |= np.where(np.isnan(dpd), False, dpd <= w["dewpoint_depression_f"])
    if w.get("dew_night_only"):
        hr = h["ts_end_cst"].dt.hour.to_numpy()
        hr = np.where(hr == 0, 24, hr)
        night = (hr >= w["night_start_hour_cst"]) | (hr <= w["night_end_hour_cst"])
        dew &= night
    return rain_wet | dew


def run_station(h: pd.DataFrame, cfg: dict, season: int) -> pd.DataFrame:
    """h: hourly rows for ONE station (station_id, ts_end_cst, air_temp_f, rh_pct, rain_in, dewpoint_f)."""
    s_start = pd.Timestamp(f"{season}-{cfg['season']['start']}")
    s_end = pd.Timestamp(f"{season}-{cfg['season']['end']}")
    end_hr = int(cfg["season"]["day_end_hour_cst"])
    # complete hourly grid so gaps count as missing (and break wet runs)
    grid = pd.date_range(s_start - pd.Timedelta(hours=24 - end_hr - 1), s_end + pd.Timedelta(hours=end_hr), freq="h")
    h = h.set_index("ts_end_cst").reindex(grid).rename_axis("ts_end_cst").reset_index()
    # day label: hours ending in (D-1 end_hr:00, D end_hr:00] belong to day D
    h["day"] = (h["ts_end_cst"] - pd.Timedelta(hours=end_hr, minutes=1)).dt.floor("D") + pd.Timedelta(days=1)
    h = h[(h["day"] >= s_start) & (h["day"] <= s_end)]
    missing = (h["air_temp_f"].isna() | h["rh_pct"].isna()).to_numpy()
    days = h["day"].to_numpy()
    t_all = h["air_temp_f"].to_numpy(dtype=float)
    rain_all = h["rain_in"].to_numpy(dtype=float)

    rows = []
    for vkey, p in cfg["resolved"].items():
        wet = wet_hours(h, p)
        qual = wet & (np.nan_to_num(t_all, nan=-999) > p["temperature"]["min_f"])
        ix = p["index"]
        tmin, topt = p["temperature"]["min_f"], p["temperature"]["optimum_f"]
        mw = p["favorable_day"]["min_wet_hours"]
        for d in np.unique(days):
            sel = days == d
            q, t, r = qual[sel], t_all[sel], rain_all[sel]
            n_miss = int(missing[sel].sum() + (24 - sel.sum()))
            run, st = _longest_run(q)
            tmean = float(np.nanmean(t[st:st + run])) if run > 0 else np.nan
            rain = float(np.nansum(r))
            fav = run > mw
            if n_miss > cfg["max_missing_hours"]:
                idx, fav_v = np.nan, np.nan
            elif fav:
                tf = np.clip((tmean - tmin) / (topt - tmin), 0, 1)
                df_ = np.clip((run - mw) / max(ix["full_duration_hours"] - mw, 1e-9), 0, 1)
                rf = np.clip(rain / ix["full_rain_in"], 0, 1)
                wsum = ix["weight_temperature"] + ix["weight_duration"] + ix["weight_rain"]
                wm = (ix["weight_temperature"] * tf + ix["weight_duration"] * df_ + ix["weight_rain"] * rf) / wsum
                idx, fav_v = round(ix["favorable_base"] + (10 - ix["favorable_base"]) * wm, 1), 1
            else:
                idx, fav_v = 0.0, 0
            rows.append(dict(date=pd.Timestamp(d).strftime("%Y-%m-%d"), variant=vkey,
                             rain_in=round(rain, 2), wet_hours=int(wet[sel].sum()),
                             longest_wet_run_h=run, wet_run_mean_temp_f=None if np.isnan(tmean) else round(tmean, 1),
                             favorable=fav_v, onset_index=idx, missing_hours=n_miss))
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.sort_values(["variant", "date"])
    g = out.groupby("variant")
    out["cum_favorable_days"] = g["favorable"].transform(lambda s: s.fillna(0).cumsum()).astype(int)
    out["favorable_days_7d"] = g["favorable"].transform(lambda s: s.fillna(0).rolling(7, min_periods=1).sum()).astype(int)
    out["cum_onset_index"] = g["onset_index"].transform(lambda s: s.fillna(0).cumsum()).round(1)
    return out


def risk_class(idx: float, classes: dict) -> str:
    if idx is None or (isinstance(idx, float) and np.isnan(idx)):
        return "no data"
    if idx >= classes["high"]:
        return "high"
    if idx >= classes["moderate"]:
        return "moderate"
    if idx >= classes["low"]:
        return "low"
    return "none"
