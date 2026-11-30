# Bow River Flow & Calgary Weather

An automated data pipeline and analysis of Bow River flow at Calgary and its relationship with local weather, following the Google Data Analytics process: **Ask → Prepare → Process → Analyze → Share → Act**. A GitHub Actions job collects live river and weather data on a schedule; pandas and numpy clean and analyze it, and the results are in Jupyter notebooks.

---

## Repository layout

| Path | Purpose |
| :--- | :--- |
| `src/collect.py` | **Prepare / Process:** downloads the latest river and weather data and merges it |
| `.github/workflows/collect.yml` | Runs `collect.py` on a schedule and commits the updated CSV |
| `data/bow_river_weather.csv` | Live data, hourly (river flow and level + weather), updated by the workflow |
| `data/bow_river_daily_history.csv` | Daily flow and water level, 1911–2025 (Water Survey of Canada download) |
| `data/weather_daily_history.csv` | Daily Calgary weather, 1940–2025 (created by the historical notebook) |
| `notebooks/01_live_data_exploration.ipynb` | Explores the latest week of hourly data |
| `notebooks/02_historical_analysis.ipynb` | Combines 100+ years of flow with weather and answers the questions below |
| `requirements.txt` | Python packages |

---

## Reproduce

**Quick start (data included):** install the packages, then open `notebooks/02_historical_analysis.ipynb`.

**From scratch:**

```bash
git clone [https://github.com/AlonaSkr/bow-river-flow-weather.git](https://github.com/AlonaSkr/bow-river-flow-weather.git)
cd bow-river-flow-weather
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt  # pandas, numpy, matplotlib, requests, jupyter
python src/collect.py            # -> data/bow_river_weather.csv
jupyter notebook                 # open the notebooks folder

```

The historical flow file comes from the Water Survey of Canada website (station `05BH004`, daily data, `"Date-Data Format (CSV with missing days)"`). Save it as `data/bow_river_daily_history.csv`. Running the weather cell in notebook 02 creates `data/weather_daily_history.csv`.

---

## 1. Ask

* **Business task:** describe how the flow of the Bow River at Calgary changes over the year and over the long term, and how much local weather explains it, while building a pipeline that keeps the data up to date automatically.
* **Questions:**
1. How does flow change through the year?
2. How extreme was the 2013 flood compared with other years?
3. Does Calgary rainfall explain day-to-day changes in flow, and with what delay?
4. Do temperature and winter snowfall help explain flow?
5. Can the live data be collected reliably without manual work?


* **Success criteria:** each question is answered by at least one chart or table in a notebook, and the live pipeline runs on its own and keeps the CSV up to date.

---

## 2. Prepare

### Sources

| Source | What | Notes |
| --- | --- | --- |
| Water Survey of Canada (Environment and Climate Change Canada), station 05BH004 Bow River at Calgary | Real-time flow and water level | Readings about every 5 minutes; the real-time API keeps only the last 30 days |
| Same station | Historical daily flow and water level, 1911–2025 | Downloaded as CSV from the Water Office website |
| Open-Meteo (forecast API) | Hourly temperature, precipitation, snowfall, wind for Calgary (51.05, -114.05) | Free, no API key |
| Open-Meteo (historical archive API) | Daily mean temperature, precipitation and snowfall from 1940 | Free, no API key |

### Profile findings

| Finding | Detail |
| --- | --- |
| **Historical file layout** | A description line above the header; `PARAM = 1` is flow (m³/s), `PARAM = 2` is water level (m); dates are text `yyyy/mm/dd` |
| **Historical flow** | 42,004 daily values, 1911-01-01 → 2025-12-31; 771 missing values (1.8%) |
| **Weather history** | 31,412 days, 1940 → 2025; the first day has no precipitation value |
| **Overlap used for analysis** | 31,412 days of flow and weather (1940–2025); 30,657 after removing days with no flow value |
| **Live data** | Readings every few minutes are averaged to one row per hour; times are converted to UTC |

**Limitations:** weather is for Calgary only, not the mountain catchment upstream; the Bow River is regulated by reservoirs, which flattens winter flow; real-time values are provisional; the live dataset only starts when the pipeline was switched on, so it is short compared with the historical data.

---

## 3. Process

**`src/collect.py` writes `data/bow_river_weather.csv`:**

* downloads the newest river readings (sorted newest first) and the last 7 days of hourly weather;
* retries each request up to 3 times with a 30-second timeout; if the weather request fails, the river data is still saved;
* rounds river times to the hour and averages them, then joins river and weather on time;
* appends to the existing CSV and keeps one row per hour. When the same hour appears twice, the newest value is kept, but a missing value never replaces an existing one.

**`notebooks/02_historical_analysis.ipynb`:**

* skips the description line, strips spaces from the header, and keeps `PARAM = 1` (flow only);
* converts dates to real dates and renames `Value` to `flow_m3s`;
* joins flow and weather by date (1940–2025) and drops days with no flow value;
* adds rain columns shifted by 0–7 days to test for delayed effects.

### Code used – `src/collect.py`

```python
import requests
import pandas as pd
import os
import time

# --- Settings ---
STATION = "05BH004"  # Bow River at Calgary
LAT = 51.05
LON = -114.05
OUTPUT_FILE = "data/bow_river_weather.csv"


def get_with_retry(url, params, tries=3):
    """Try a web request up to 3 times, waiting 30 seconds each time."""
    for attempt in range(tries):
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            print("Attempt", attempt + 1, "failed:", error)
            time.sleep(5)
    return None


# --- Step 1: Download river data ---
print("Getting river data...")
url = "[https://api.weather.gc.ca/collections/hydrometric-realtime/items](https://api.weather.gc.ca/collections/hydrometric-realtime/items)"
params = {"STATION_NUMBER": STATION, "f": "json", "limit": 2000, "sortby": "-DATETIME"}
response = get_with_retry(url, params)
if response is None:
    raise SystemExit("Could not get river data. Stopping.")

rows = []
for item in response.json()["features"]:
    rows.append(item["properties"])
river = pd.DataFrame(rows)
river["time"] = pd.to_datetime(river["DATETIME"], utc=True).dt.floor("h")
river = river[["time", "DISCHARGE", "LEVEL"]]
river = river.groupby("time").mean().reset_index()

# --- Step 2: Download weather data ---
print("Getting weather data...")
url = "[https://api.open-meteo.com/v1/forecast](https://api.open-meteo.com/v1/forecast)"
params = {
    "latitude": LAT,
    "longitude": LON,
    "hourly": "temperature_2m,precipitation,snowfall,wind_speed_10m",
    "past_days": 7,
    "forecast_days": 1,
    "timezone": "UTC",
}
response = get_with_retry(url, params)
if response is None:
    print("Weather failed. Saving river data only this time.")
    weather = pd.DataFrame({
        "time": pd.to_datetime([], utc=True),
        "temperature_2m": [],
        "precipitation": [],
        "snowfall": [],
        "wind_speed_10m": [],
    })
else:
    weather = pd.DataFrame(response.json()["hourly"])
    weather["time"] = pd.to_datetime(weather["time"], utc=True)

# --- Step 3: Combine river and weather by time ---
combined = river.merge(weather, on="time", how="left")

# --- Step 4: Add to old data if the file already exists ---
if os.path.exists(OUTPUT_FILE):
    old = pd.read_csv(OUTPUT_FILE)
    old["time"] = pd.to_datetime(old["time"], utc=True)
    combined = pd.concat([old, combined])

# One row per hour; keep the newest value, but never replace a value with an empty one
combined = combined.groupby("time").last().reset_index()

# --- Step 5: Save ---
combined.to_csv(OUTPUT_FILE, index=False)
print("Done! Saved", len(combined), "rows to", OUTPUT_FILE)

```

### Code used – `.github/workflows/collect.yml`

```yaml
name: Collect data

on:
  schedule:
    - cron: "0 * * * *"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  collect:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install pandas requests
      - run: python src/collect.py
      - name: Save new data
        run: |
          git config user.name "github-actions"
          git config user.email "actions@github.com"
          git add data/
          git diff --staged --quiet || git commit -m "Update data"
          git push

```

---

## 4. Analyze

Notebook `02_historical_analysis.ipynb` loads the flow and weather history, joins them by date, and produces the charts and tables below.

| Question | Output in the notebook |
| --- | --- |
| **1. Seasonal pattern** | Bar chart of average flow by month |
| **2. The 2013 flood** | Table of the 5 highest-flow days; line chart of the highest daily flow each year |
| **3. Rain and flow** | Correlation of summer (June–August) flow with rain 0 to 7 days earlier |
| **4. Temperature and snow** | Correlation of flow with temperature in the live data; scatter of winter snowfall vs June flow |
| **5. Pipeline reliability** | GitHub Actions run history |

### Code used – flow history

```python
import pandas as pd
import matplotlib.pyplot as plt
import requests

flow = pd.read_csv("../data/bow_river_daily_history.csv", skiprows=1, skipinitialspace=True)
flow.columns = flow.columns.str.strip()
flow = flow[flow["PARAM"] == 1].copy()  # 1 = discharge (flow)
flow["date"] = pd.to_datetime(flow["Date"], format="%Y/%m/%d")
flow = flow.rename(columns={"Value": "flow_m3s"})[["date", "flow_m3s"]]
print(flow.shape, flow["date"].min(), flow["date"].max())
print("Missing flow values:", flow["flow_m3s"].isna().sum())

```

### Code used – weather history (Open-Meteo archive) and the join

```python
params = {
    "latitude": 51.05,
    "longitude": -114.05,
    "start_date": "1940-01-01",
    "end_date": "2025-12-31",
    "daily": "temperature_2m_mean,precipitation_sum,snowfall_sum",
    "timezone": "America/Edmonton",
}
r = requests.get("[https://archive-api.open-meteo.com/v1/archive](https://archive-api.open-meteo.com/v1/archive)", params=params, timeout=120)
r.raise_for_status()
weather_hist = pd.DataFrame(r.json()["daily"]).rename(columns={"time": "date"})
weather_hist["date"] = pd.to_datetime(weather_hist["date"])
weather_hist.to_csv("../data/weather_daily_history.csv", index=False)

hist = flow.merge(weather_hist, on="date", how="inner")

```

### Code used – preparation and analysis

```python
hist = hist.sort_values("date").reset_index(drop=True)
hist["year"] = hist["date"].dt.year
hist["month"] = hist["date"].dt.month
for lag in range(0, 8):
    hist[f"rain_lag{lag}"] = hist["precipitation_sum"].shift(lag)
hist = hist.dropna(subset=["flow_m3s"])

# Q1: average flow by month
hist.groupby("month")["flow_m3s"].mean().plot(kind="bar", figsize=(8, 4), title="Average Bow River flow by month (m³/s)")
plt.show()

# Q2: highest days and highest flow each year
hist.nlargest(5, "flow_m3s")[["date", "flow_m3s", "precipitation_sum"]]
hist.groupby("year")["flow_m3s"].max().plot(figsize=(10, 4), title="Highest daily flow each year (m³/s)")
plt.show()

# Q3: summer flow vs rain 0-7 days earlier
summer = hist[hist["month"].isin([6, 7, 8])]
for lag in range(0, 8):
    r = summer["flow_m3s"].corr(summer[f"rain_lag{lag}"])
    print("Rain", lag, "days earlier -> correlation:", round(r, 2))

# Q4: winter snowfall (Nov-Apr) vs June flow
hist["season_year"] = hist["year"] + (hist["month"] >= 11).astype(int)
snow = hist[hist["month"].isin([11, 12, 1, 2, 3, 4])].groupby("season_year")["snowfall_sum"].sum()
june = hist[hist["month"] == 6].groupby("year")["flow_m3s"].mean()
both = pd.concat([snow, june], axis=1, keys=["winter_snow_cm", "june_flow"]).dropna()
print(both.corr().round(2))
both.plot.scatter(x="winter_snow_cm", y="june_flow", figsize=(6, 4))
plt.show()

```

### Findings

Numbers come from `notebooks/02_historical_analysis.ipynb` (flow 1940–2025 joined with Calgary weather). Monthly averages are rounded.

* **Q1. How does flow change through the year?**
Flow is lowest and steady from November to March, at about 52–54 m³/s, then rises through spring. It peaks in June at about 200 m³/s, roughly four times the winter level, then falls through July (about 165) and August (about 110). The steady winter flow reflects the regulated river, not only natural conditions.
* **Q2. How extreme was the 2013 flood?**
The highest daily flow on record in this data is 1,750 m³/s on 21 June 2013, followed by 1,500 (22 June), 1,010 (23 June), 764 (24 June) and 706 (20 June). All five highest days are in June 2013. In most years the highest daily flow is between about 150 and 600 m³/s. 2013 is about three times the next-highest years (around 600 in 2005 and 560 in 1948), so it is a genuine extreme event and was kept in the data. Calgary recorded 38.2 mm of precipitation on 20 June 2013, the day before the peak. The flood was driven mainly by heavy rain upstream, which this data does not cover.
* **Q3. Does Calgary rainfall explain flow?**
Only weakly. In summer, the correlation between flow and rain is 0.12 on the same day, 0.18 one day earlier, 0.20 two days earlier, then falls to 0.10 by 5–7 days. The strongest link is at about 2 days, which fits the time water takes to travel down from the mountains.
* **Q4. Do temperature and winter snow help?**
In the first live week (about 7 days, no rain or snow), flow had a weak negative link with same-time temperature (-0.23) and a weak positive link with temperature 48 hours earlier (0.21). One week of winter data is too short to conclude anything. Across the years, winter snowfall in Calgary has a weak positive link with June flow, with a lot of scatter. Calgary snowfall is a poor stand-in for the mountain snowpack that feeds the June peak.
* **Q5. Is the live pipeline reliable?**
The workflow ran successfully on manual and scheduled runs. One early run failed after about 16 minutes because the weather API did not answer; adding timeouts, retries and "save the river data anyway" fixed it. GitHub's scheduled runs happen less often than every hour. Because each run re-fetches the last ~7 days and merges them, gaps between runs do not leave holes in the data.

---

## 5. Share

Charts are in `notebooks/02_historical_analysis.ipynb` and display directly on GitHub.

| Chart | Answers |
| --- | --- |
| Average flow by month (bar) | Q1 |
| Five highest-flow days (table) and highest flow each year (line) | Q2 |
| Rain-lag correlations (printed table) | Q3 |
| Winter snowfall vs June flow (scatter) | Q4 |

### Limits to state when presenting

* Weather is for Calgary only, while flow depends on snowmelt and rain in the mountains upstream.
* The Bow River is regulated by upstream reservoirs.
* About 1.8% of historical days have no flow value; they were excluded.
* Real-time values are provisional, and the live dataset is short.
* Correlations are weak and show association, not cause.

---

## 6. Act

Suggestions that follow from the findings above:

1. Add upstream data (for example mountain stations such as Bow River at Banff) to explain flow better than Calgary weather alone (Q3, Q4).
2. Add a multi-day rainfall total (for example 3-day and 7-day sums) instead of single days (Q3).
3. Check years with very low recorded winter snowfall for missing weather data before reading the snowfall chart (Q4).
4. Keep the pipeline running to build a longer live record, and add an alert when a run fails (Q5).
5. Build a dashboard with current flow compared with the historical average for the same date (Q1, Q2).

```

```
