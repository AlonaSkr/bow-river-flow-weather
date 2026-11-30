import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DATA_FILE = "data/bow_river_weather.csv"
OUTPUT_FILE = "docs/live_flow.png"

df = pd.read_csv(DATA_FILE, parse_dates=["time"])
df["time_local"] = df["time"].dt.tz_convert("America/Edmonton")

fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)

top.plot(df["time_local"], df["DISCHARGE"])
top.set_ylabel("Flow (m³/s)")
top.set_title("Bow River at Calgary: live data")

bottom.plot(df["time_local"], df["temperature_2m"], color="tab:orange")
bottom.set_ylabel("Temperature (°C)")
bottom.set_xlabel("Date (Calgary time), updated " + df["time_local"].max().strftime("%Y-%m-%d %H:%M"))

fig.tight_layout()
fig.savefig(OUTPUT_FILE, dpi=100)
print("Saved", OUTPUT_FILE)
