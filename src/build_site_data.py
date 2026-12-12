"""Turn data/archive/<season>/*.csv into compact JSON files the web pages read (data/site/)."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

import pandas as pd

from onset_model import ROOT, load_params

ARCH = ROOT / "data" / "archive"
SITE = ROOT / "data" / "site"


def grid(df: pd.DataFrame, col: str, dates: list, sids: list, nd: int = 1):
    p = df.pivot_table(index="date", columns="station_id", values=col, aggfunc="first").reindex(index=dates, columns=sids)
    out = []
    for row in p.itertuples(index=False):
        out.append([None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), nd) for v in row])
    return out


def main():
    cfg = load_params()
    SITE.mkdir(parents=True, exist_ok=True)
    stations = pd.read_csv(ROOT / "config" / "stations.csv")
    seasons = sorted([int(p.name) for p in ARCH.iterdir() if p.is_dir() and (p / f"onset_{p.name}.csv").exists()], reverse=True)
    variants = [dict(key=k, label=v.get("label", k), description=v.get("description", "")) for k, v in cfg["resolved"].items()]
    for s in seasons:
        on = pd.read_csv(ARCH / str(s) / f"onset_{s}.csv")
        dv_path = ARCH / str(s) / f"ndawn_div_{s}.csv"
        dv = pd.read_csv(dv_path) if dv_path.exists() else pd.DataFrame(columns=["date", "station_id"])
        dates = sorted(on["date"].unique())
        sids = sorted(set(on["station_id"]))
        st = stations.set_index("station_id").reindex(sids)
        payload = dict(
            season=s, dates=dates,
            stations=[dict(id=int(i), name=str(r.station_name), state=str(r.state), lat=r.latitude, lon=r.longitude)
                      for i, r in st.iterrows()],
            div={k: grid(dv, c, dates, sids, 0) for k, c in [("div", "div"), ("div2", "div_2day"), ("divs", "div_season")]},
            onset={},
        )
        v1 = on[on["variant"] == on["variant"].iloc[0]]
        payload["rain"] = grid(v1, "rain_in", dates, sids, 2)
        for v in on["variant"].unique():
            d = on[on["variant"] == v]
            payload["onset"][v] = {k: grid(d, c, dates, sids, nd) for k, c, nd in [
                ("idx", "onset_index", 1), ("fav", "favorable", 0), ("run", "longest_wet_run_h", 0),
                ("tmean", "wet_run_mean_temp_f", 1), ("cum", "cum_favorable_days", 0),
                ("fav7", "favorable_days_7d", 0), ("cumidx", "cum_onset_index", 1)]}
        (SITE / f"season-{s}.json").write_text(json.dumps(payload, separators=(",", ":")))
        print("wrote season", s, len(dates), "dates", len(sids), "stations")
    params = {k: {kk: vv for kk, vv in v.items() if kk not in ("label", "description")} for k, v in cfg["resolved"].items()}
    meta = dict(generated=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), seasons=seasons,
                variants=variants, default_variant=cfg.get("default_variant", variants[0]["key"]),
                season_window=cfg["season"], params=params,
                classes={k: v["index"]["classes"] for k, v in cfg["resolved"].items()})
    (SITE / "meta.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
