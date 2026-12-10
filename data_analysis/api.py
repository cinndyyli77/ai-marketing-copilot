"""Member A endpoints. Run alone:  uvicorn api:app --reload   then open /docs
Or add to the group app:           app.include_router(router)"""
from typing import Optional

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile

from campaign_analysis import analyze
from data_processing import DATASETS, DEFAULT_DATASET, load_clean

router = APIRouter()
_latest = {}   # last result, kept in memory: enough for a one-user class demo


def _run(source):
    try:
        df, quality = load_clean(source)
        _latest["result"] = analyze(df, quality)
    except Exception as err:
        raise HTTPException(status_code=400, detail=f"Could not analyze this file: {err}")
    return _latest["result"]


@router.post("/analyze-data")
def analyze_data(dataset: str = Form(DEFAULT_DATASET), file: Optional[UploadFile] = File(None)):
    """Analyze an uploaded CSV, or a built-in dataset when no file is sent."""
    if file is not None:
        return _run(file.file)
    if dataset not in DATASETS:
        raise HTTPException(status_code=404, detail=f"Choose one of {list(DATASETS)}")
    return _run(dataset)


@router.get("/customer-insights")
def customer_insights():
    """historical_insights for the GenAI prompt, from the latest analysis (default data if none yet)."""
    result = _latest.get("result") or _run(DEFAULT_DATASET)
    return result["historical_insights"]


app = FastAPI(title="AI Marketing Copilot - data analysis")
app.include_router(router)
