"""Rebuild config/stations.csv from NDAWN (stations that have Cercospora DIV).

Run occasionally (e.g., each spring):  python src/refresh_stations.py
Keeps stations in North Dakota, Minnesota and the handful of eastern Montana NDAWN sites.
"""
import html
import re
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from ndawn import BASE, HEADERS, _parse

ROOT = Path(__file__).resolve().parents[1]

page = requests.get("https://ndawn.ndsu.nodak.edu/sugarbeet-cercospora.html", headers=HEADERS, timeout=120).text
opts = re.findall(r'<option value="(\d+)"[^>]*>([^<]+)</option>', page)
seen, stations = set(), []
for sid, label in opts:
    if sid in seen:
        continue
    seen.add(sid)
    stations.append((int(sid), html.unescape(label).strip()))
print(f"{len(stations)} stations listed on NDAWN Cercospora page")

from datetime import timedelta
today = date.today()
cands = [today - timedelta(days=2), date(today.year, 9, 30), date(today.year - 1, 9, 30)]
cands = [d.isoformat() for d in cands if d < today]
rows = []
for sid, label in stations:
    df = pd.DataFrame()
    for end in cands:
        try:
            r = requests.get(BASE, params=[("station", str(sid)), ("variable", "hdt"), ("ttype", "hourly"),
                                           ("quick_pick", ""), ("begin_date", end), ("end_date", end)],
                             headers=HEADERS, timeout=120)
            df = _parse(r.text)
        except Exception as e:  # noqa
            print("retry", sid, label, e)
        if not df.empty:
            break
    if df.empty:
        print("no data", sid, label)
        continue
    first = df.iloc[0]
    name = re.sub(r"\s*\(\d{4}-\)\s*$", "", label)
    state = "MN" if ", MN" in name else ("MT" if ", MT" in name else "ND")
    rows.append(dict(station_id=sid, station_name=name, state=state, ndawn_name=first["Station Name"],
                     latitude=first["Latitude"], longitude=first["Longitude"], elevation_ft=first["Elevation"]))

out = pd.DataFrame(rows).sort_values("station_name")
out.to_csv(ROOT / "config" / "stations.csv", index=False)
print(out.state.value_counts())
