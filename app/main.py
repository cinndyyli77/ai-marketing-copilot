"""AI Marketing Copilot API (Group 3).

Run locally:  uvicorn app.main:app --reload    then open http://127.0.0.1:8000/docs
Run in Docker: see README.md
"""
import io
import time
from typing import List, Literal, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse

import app.config as config
from app.schemas import (AnalyzeResponse, GenerateRequest, GenerateResponse, HealthResponse,
                         HistoricalInsights, SampleBrief, SummarizeRequest, SummarizeResponse)
from app.services import insights_service, planner_service, summary_service
from app.services.planner_service import PlannerError

DESCRIPTION = """
Turns historical bank-campaign data into a data-grounded marketing campaign plan.

**Workflow:** `/analyze-data` → `/customer-insights` → `/generate-campaign-plan` → `/summarize-campaign`

* Historical evidence: UCI Bank Marketing dataset (Portuguese bank phone campaigns for term deposits).
* Campaign plans: Groq `openai/gpt-oss-20b`, grounded in the insights, checked by schema and business rules.
* Without a `GROQ_API_KEY`, `/generate-campaign-plan` still answers the three sample briefs
  (see `/sample-briefs`) with plans generated and validated earlier.
"""

TAGS = [
    {"name": "System", "description": "Service status."},
    {"name": "1. Historical data", "description": "Member A's cleaning and response-rate analysis."},
    {"name": "2. Campaign planning", "description": "Member B's grounded GenAI planner, served through the API."},
]

app = FastAPI(title="AI Marketing Copilot API", version=config.APP_VERSION,
              description=DESCRIPTION, openapi_tags=TAGS)


@app.middleware("http")
async def add_process_time(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
    return response


@app.exception_handler(PlannerError)
async def planner_error_handler(request: Request, exc: PlannerError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health():
    """Is the service up, and can it call the model?"""
    has_key = config.groq_api_key() is not None
    return {"status": "ok", "version": config.APP_VERSION, "provider": config.PROVIDER,
            "model": config.groq_model(), "groq_api_key_configured": has_key,
            "live_generation_available": has_key,
            "cached_sample_plans": sum(b["has_cached_plan"] for b in planner_service.sample_briefs()),
            "default_insights": len(insights_service.default_insights()["insights"])}


@app.post("/analyze-data", response_model=AnalyzeResponse, tags=["1. Historical data"])
async def analyze_data(
    dataset: str = Form(insights_service.DEFAULT_DATASET,
                        description="Built-in dataset to analyze when no file is uploaded."),
    file: Optional[UploadFile] = File(None,
                                      description="Optional CSV in the UCI bank-additional format (; or , separated)."),
):
    """Clean the data and compute response rates, segment ranking and the
    `historical_insights` used by the planner. The result becomes the server's current insights."""
    if file is not None and file.filename:
        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")
        if len(contents) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="The file is larger than 20 MB.")
        source = io.BytesIO(contents)
    elif dataset in insights_service.DATASETS:
        source = dataset
    else:
        raise HTTPException(status_code=404,
                            detail=f"Unknown dataset. Choose one of {list(insights_service.DATASETS)}.")
    try:
        return await run_in_threadpool(insights_service.run_analysis, source)
    except Exception as err:  # bad columns, bad values, unreadable file
        raise HTTPException(status_code=400, detail=f"Could not analyze this file: {err}")


@app.get("/customer-insights", response_model=HistoricalInsights, tags=["1. Historical data"])
def customer_insights():
    """The `historical_insights` JSON the planner uses: from the latest `/analyze-data`
    run, or the built-in UCI analysis if nothing was uploaded."""
    return insights_service.current_insights()


@app.get("/sample-briefs", response_model=List[SampleBrief], tags=["2. Campaign planning"])
def sample_briefs():
    """The three group-created sample briefs (simulated inputs, not part of the UCI data).
    Copy one into `/generate-campaign-plan`."""
    return planner_service.sample_briefs()


@app.post("/generate-campaign-plan", response_model=GenerateResponse, tags=["2. Campaign planning"])
def generate_campaign_plan(
    request: GenerateRequest,
    mode: Literal["auto", "live", "cached"] = Query(
        "auto", description="auto: call Groq if a key is set, otherwise use a cached sample plan. "
                            "live: always call Groq. cached: only return a stored sample plan."),
):
    """Generate a campaign plan grounded in the historical insights, then check it
    (schema, budget total, duration, allowed channels, valid insight IDs, calendar weeks).
    If a check fails, the model gets one repair attempt; if it still fails, the API returns 422."""
    if request.historical_insights is not None:
        insights, source = request.historical_insights.model_dump(), "request"
    else:
        insights, source = insights_service.current_insights(), "server"
    return planner_service.generate(
        brief=request.campaign_brief.model_dump(), insights=insights, insights_source=source,
        mode=mode, default_insights=insights_service.default_insights())


@app.post("/summarize-campaign", response_model=SummarizeResponse, tags=["2. Campaign planning"])
def summarize_campaign(request: SummarizeRequest):
    """Short summary of a plan (channels, budget split, cited evidence) and follow-up
    recommendations. Rule-based: no model call, so the numbers come only from the plan and insights."""
    insights = (request.historical_insights.model_dump() if request.historical_insights
                else insights_service.current_insights())
    brief = request.campaign_brief.model_dump() if request.campaign_brief else None
    return summary_service.summarize(request.campaign_plan.model_dump(), insights, brief)
