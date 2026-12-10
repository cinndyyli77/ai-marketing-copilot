"""Load, check and clean the UCI Bank Marketing data.

Uses bank-additional-full.csv (41,188 rows). Source: Moro, Rita & Cortez (2014),
https://doi.org/10.24432/C5K306
"""
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
DATASETS = {
    "bank-additional-full": DATA_DIR / "bank-additional-full.csv",
}
DEFAULT_DATASET = "bank-additional-full"
REQUIRED = ["age", "job", "marital", "education", "default", "housing", "loan",
            "contact", "month", "campaign", "pdays", "previous", "poutcome", "y"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun",
          "jul", "aug", "sep", "oct", "nov", "dec"]
AGE_BINS = [0, 24, 29, 39, 49, 59, 200]
AGE_LABELS = ["Under 25", "25-29", "30-39", "40-49", "50-59", "60+"]


def load_raw(source=DEFAULT_DATASET):
    """Read a dataset name, a path, or an uploaded file object (; or , separated)."""
    if isinstance(source, str) and source in DATASETS:
        source = DATASETS[source]
    df = pd.read_csv(source, sep=None, engine="python")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if df.empty or not set(df["y"].unique()) <= {"yes", "no"}:
        raise ValueError("Column y must contain only 'yes' and 'no', and the file needs rows.")
    if not set(df["month"].unique()) <= set(MONTHS):
        raise ValueError("Column month must use jan, feb, ... dec.")
    for col in ("age", "campaign", "pdays", "previous"):
        if not pd.api.types.is_numeric_dtype(df[col]) or df[col].isna().any():
            raise ValueError(f"Column {col} must be numeric with no blanks.")
    return df


def add_year(df):
    """The UCI full files are in date order (May 2008 - Nov 2010) but have no year.
    A month that is earlier than the one before it marks a new year. If the file
    does not show exactly two such breaks (e.g. a random sample), year stays empty."""
    idx = df["month"].map({m: i for i, m in enumerate(MONTHS)})
    breaks = (idx < idx.shift()).cumsum()
    df["year"] = 2008 + breaks if breaks.iloc[-1] == 2 else pd.NA
    return df


def quality_report(raw):
    """Missing values, 'unknown' categories, duplicates and special codes."""
    n = len(raw)
    text = [c for c in raw.columns if not pd.api.types.is_numeric_dtype(raw[c])]
    unknown = {c: int((raw[c] == "unknown").sum()) for c in text}
    never = raw["pdays"].isin([999, -1])
    return {
        "rows": n,
        "columns": raw.shape[1],
        "blank_cells": int(raw.isna().sum().sum()),
        "exact_duplicate_rows": int(raw.duplicated().sum()),
        "unknown_values": {c: {"count": k, "share": round(k / n, 4)}
                           for c, k in unknown.items() if k},
        "pdays_no_previous_contact_code": int(never.sum()),
        "pdays_code_but_has_previous_outcome": int((never & (raw["previous"] > 0)).sum()),
        "zero_duration_calls": int((raw["duration"] == 0).sum()) if "duration" in raw else None,
    }


def clean(raw):
    """Analysis table. 'unknown' is kept as its own category, never imputed."""
    df = add_year(raw.copy())              # needs original row order, so before dedupe
    df = df[~raw.duplicated()].reset_index(drop=True)
    df["subscribed"] = (df["y"] == "yes").astype(int)
    df["age_group"] = pd.cut(df["age"], AGE_BINS, labels=AGE_LABELS).astype(str)
    df["previous_outcome"] = df["poutcome"].where(df["previous"] > 0, "not contacted before")
    df["previous_outcome"] = df["previous_outcome"].replace("nonexistent", "not contacted before")
    df["contacts"] = df["campaign"].clip(upper=8).astype(int).astype(str).replace("8", "8+")
    return df


def load_clean(source=DEFAULT_DATASET):
    raw = load_raw(source)
    return clean(raw), quality_report(raw)
