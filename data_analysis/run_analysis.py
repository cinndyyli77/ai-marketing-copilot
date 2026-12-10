"""Rebuild every output: python run_analysis.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import pandas as pd

import charts
from campaign_analysis import VARIABLES, build_insights, response_by
from data_processing import load_clean

OUT = Path(__file__).parent / "outputs"
(OUT / "charts").mkdir(parents=True, exist_ok=True)

df, _ = load_clean()
(OUT / "historical_insights.json").write_text(
    json.dumps(build_insights(df), indent=2, allow_nan=False), encoding="utf-8")
pd.concat([response_by(df, v).assign(variable=v) for v in VARIABLES]).set_index(
    ["variable", "value"]).to_csv(OUT / "response_by_variable.csv")
for name, draw in charts.ALL.items():
    draw(df, OUT / "charts" / f"{name}.png")
print(f"Done: {len(df):,} customers, {df.subscribed.mean():.2%} subscribed. See outputs/.")
