"""Connects the API to Member A's analysis code (data_analysis/)."""
import json
import math
import threading

import app.config as config  # noqa: F401  (adds data_analysis/ to the import path)
from campaign_analysis import analyze
from data_processing import DATASETS, DEFAULT_DATASET, load_clean

_lock = threading.Lock()
_state = {"latest": None, "default_insights": None}


def _plain(value):
    """Turn numpy/pandas values into plain JSON values (NaN and NA become null)."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            value = value.item()
        except (ValueError, TypeError):
            pass
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    try:
        import pandas as pd
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def run_analysis(source=DEFAULT_DATASET):
    """Clean the data and run the full analysis. Raises ValueError on a bad file."""
    df, quality = load_clean(source)
    result = _plain(analyze(df, quality))
    with _lock:
        _state["latest"] = result
    return result


def default_insights():
    """historical_insights for the built-in UCI file, precomputed by Member A.
    tests/test_api.py checks that re-running the analysis gives the same values."""
    if _state["default_insights"] is None:
        _state["default_insights"] = json.loads(
            config.DEFAULT_INSIGHTS_FILE.read_text(encoding="utf-8"))
    return _state["default_insights"]


def current_insights():
    """Insights from the latest /analyze-data run, or the built-in analysis."""
    latest = _state["latest"]
    return latest["historical_insights"] if latest else default_insights()


def reset():
    """Forget the latest uploaded analysis (used by tests)."""
    with _lock:
        _state["latest"] = None


__all__ = ["DATASETS", "DEFAULT_DATASET", "run_analysis", "default_insights",
           "current_insights", "reset"]
