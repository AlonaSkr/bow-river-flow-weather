import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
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

# Fewer, shorter date labels so they do not overlap
bottom.xaxis.set_major_locator(mdates.DayLocator(interval=4, tz=df["time_local"].dt.tz))
bottom.xaxis.set_major_formatter(mdates.DateFormatter("%b %d", tz=df["time_local"].dt.tz))

# The station sometimes stops reporting flow while level and weather keep arriving.
# Say so on the chart instead of leaving the flow line to end without explanation.
flow = df.dropna(subset=["DISCHARGE"])
if flow["time_local"].max() < df["time_local"].max() - pd.Timedelta(hours=6):
    last_flow = flow["time_local"].max()
    top.axvspan(last_flow, df["time_local"].max(), color="lightgrey", alpha=0.4)
    middle = last_flow + (df["time_local"].max() - last_flow) / 2
    top.text(middle, 0.5, "No flow reading from\nthe station since\n" + last_flow.strftime("%b %d, %H:%M"),
             transform=top.get_xaxis_transform(), ha="center", va="center", fontsize=9, color="dimgrey")

fig.tight_layout()
fig.savefig(OUTPUT_FILE, dpi=100)
print("Saved", OUTPUT_FILE)
