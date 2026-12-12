# Cercospora Leaf Spot Risk — North Dakota & Minnesota

Live site: **https://nathan-a-wyatt.github.io/cls-risk/**

A Quarto website, published free on GitHub Pages, that maps Cercospora leaf spot (CLS) risk for sugar beet at NDAWN weather stations:

* **NDAWN DIV**: NDAWN's own Sugarbeet Cercospora Daily Infection Values (downloaded, not recomputed).
* **Infection onset risk (EXPERIMENTAL)**: a new model for the *start* of infection in spring, based on warm (>50 °F) leaf-wetness periods from rain and dew. Several versions are shown side by side.

Modeled on [ND Delta T](https://github.com/raproulx/nddeltat) by R. A. Proulx.

## How it updates

`.github/workflows/update-and-publish.yml` runs daily at 19:15 UTC from May through September (and on Oct 1). It:

1. downloads the season's NDAWN hourly data and DIV (`src/update.py`),
2. recomputes the onset model for **the whole season** with the current parameters,
3. writes `data/archive/<season>/onset_<season>.csv`, `ndawn_div_<season>.csv` and `model_params_used.yml`, then commits them,
4. builds the JSON files the pages read (`src/build_site_data.py`) and renders and deploys the site.

To run it by hand, open **Actions → Update data and publish → Run workflow**. You can also enter a past season (e.g. `2025`) to rebuild it.
Pushing changes to the pages or config also republishes the site. That run doesn't download new data, so re-run the workflow with "fetch" checked to apply new parameters.

## Editing model parameters

Every threshold and weight lives in **`config/model_params.yml`**, with comments explaining each one:

* `season.start` / `season.end`: season window. Cumulative favorable-day counts start at `start`.
* `defaults.wetness`: what makes an hour "wet": rain threshold, rain carry-over hours, RH threshold, dew-point-depression threshold, and an optional night-only restriction for dew.
* `defaults.temperature.min_f` (50 °F) and `optimum_f` (80 °F).
* `defaults.favorable_day.min_wet_hours`: the run of warm wet hours must be **longer** than this (4).
* `defaults.index`: the base score, weights, scaling, and risk-class breakpoints for the 0–10 daily index.

After editing, run the workflow with fetch enabled (and a season, to rebuild past seasons).

## Adding a model version

Add a block under `variants:` in `config/model_params.yml`. List only what differs from `defaults`:

```yaml
variants:
  v4_night_dew:
    label: "v4 dew at night only"
    description: "Dew proxies only count 8 pm - 8 am CST."
    wetness:
      dew_night_only: true
```

The new version appears automatically in the site's model selector, chart, parameter table and archive CSVs (`variant` column).

## Run locally

```bash
pip install -r requirements.txt
python src/update.py --season 2026      # download + compute (about 1-2 min)
python src/build_site_data.py
quarto preview                          # needs Quarto >= 1.4
```

`python src/refresh_stations.py` rebuilds `config/stations.csv` from NDAWN's list of Cercospora stations. Run it each spring to pick up new stations.

## Archive columns (`onset_<season>.csv`)

`date` (noon-to-noon day ending date), `station_id`, `station_name`, `state`, `variant`, `rain_in` (daily total), `wet_hours` (all wet hours), `longest_wet_run_h` (longest run of wet hours >50 °F), `wet_run_mean_temp_f`, `favorable` (0/1), `onset_index` (0–10), `risk_class`, `missing_hours`, `cum_favorable_days`, `favorable_days_7d`, `cum_onset_index`.

## Disclaimer

This is an experimental research product with no warranty. Always confirm risk with field scouting.
