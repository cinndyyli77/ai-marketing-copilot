# AI Marketing Copilot

**Group 3 · Applied Generative AI (APAN 5560), Columbia University, Fall 2026**
Data-driven campaign analysis and planning.

The API turns historical bank-campaign data into a structured, data-grounded marketing campaign plan:

```
UCI campaign data → cleaning + response-rate analysis → historical_insights (JSON)
   → user's campaign brief → GenAI campaign plan (Groq, openai/gpt-oss-20b)
   → schema + business-rule validation (one automatic repair round) → summary and next steps
```

Plain prompting would give generic marketing text. This project adds value on top of the model by (1) feeding it
only statistics computed from real campaign data, (2) forcing a fixed JSON structure that cites insight IDs, and
(3) checking every answer in code: budget total, duration, allowed channels, real insight IDs, and calendar weeks.

![Architecture](docs/architecture.png)

---

## Quick start with Docker (recommended)

Requirements: Docker Desktop. A Groq API key is optional (see below).

```bash
git clone https://github.com/cinndyyli77/ai-marketing-copilot.git
cd ai-marketing-copilot

# Optional: add a Groq key for live generation
cp .env.example .env          # then edit .env and set GROQ_API_KEY

docker build -t ai-marketing-copilot .
docker run --rm -p 8000:8000 --env-file .env ai-marketing-copilot
```

Open **http://localhost:8000/docs** to use the API in the browser.

**No Groq key?** Start the container without `--env-file .env`:

```bash
docker run --rm -p 8000:8000 ai-marketing-copilot
```

Every endpoint still works. `/generate-campaign-plan` answers the three sample briefs with plans that were generated
by the model earlier and passed validation (`metadata.mode = "cached_sample"`). New briefs need a key.

### One-command test (build, run, test, save evidence)

```bash
bash scripts/run_docker_tests.sh          # mode=auto: live if .env has a key, cached otherwise
```

This builds the image, starts the container, runs 13 end-to-end requests, and writes
`test_results/api_test_results.md` (pass/fail and latency per request), `test_results/docker_run.txt`
(build time, image size, container status) and the generated plans in `test_results/responses/`.
The container keeps running afterwards for screenshots; stop it with `docker stop marketing-copilot`.

If Groq returns `llm_rate_limited`, wait a minute or rerun with `--pause 60`.

---

## API endpoints

| Method | Endpoint | What it does |
|---|---|---|
| GET | `/health` | Service status, model name, whether a Groq key is configured |
| POST | `/analyze-data` | Cleans the built-in UCI file (or an uploaded CSV) and returns response rates, segment ranking and `historical_insights` |
| GET | `/customer-insights` | The `historical_insights` JSON the planner uses (latest analysis, or the built-in one) |
| GET | `/sample-briefs` | The three group-created sample campaign briefs |
| POST | `/generate-campaign-plan` | Generates and validates a campaign plan from a brief (+ optional insights) |
| POST | `/summarize-campaign` | Rule-based summary of a plan and follow-up recommendations |

`/generate-campaign-plan` accepts `?mode=auto|live|cached` (default `auto`: live when a key is set, cached sample plan otherwise).

### Example: generate a plan

```bash
curl -X POST http://localhost:8000/generate-campaign-plan \
  -H "Content-Type: application/json" \
  -d @demo/requests/generate_savings_account.json
```

Request body (insights can be left out; the server then uses its current analysis):

```json
{
  "campaign_brief": {
    "product_name": "High-Yield Savings Account",
    "product_description": "A savings account offering a competitive interest rate with no monthly maintenance fee.",
    "campaign_objective": "Encourage existing bank customers to open a high-yield savings account.",
    "estimated_budget": 20000,
    "target_platforms": ["email", "SMS"],
    "brand_style": "professional, trustworthy, and clear",
    "campaign_duration_days": 28,
    "constraints": ["Avoid guaranteed-return claims.", "Do not contact customers more than twice per channel."]
  }
}
```

Response (shortened; this one came from a container without a key, so `mode` is `cached_sample`.
With a key, `mode` is `live`, `attempts` is 1 or 2, and `latency_seconds` is the real model time):

```json
{
  "campaign_plan": {
    "campaign_name": "High-Yield Savings Account Launch",
    "recommended_target_audience": {"description": "...", "supporting_insight_ids": ["SEG_001", "SEG_004", "SEG_006"]},
    "campaign_strategy": {"objective": "...", "positioning": "...", "duration_days": 28},
    "key_messages": [...], "channel_plan": [...], "content_calendar": [...],
    "budget_allocation": [{"category": "Email production", "amount": 5000}, ...],
    "evidence_used": [...], "assumptions_and_limitations": [...]
  },
  "metadata": {
    "provider": "Groq", "model": "openai/gpt-oss-20b", "generated_at": "2026-12-10T04:14:27+00:00",
    "mode": "cached_sample", "attempts": 0, "latency_seconds": 0.0, "insights_source": "server",
    "validation": {"passed": true, "errors": []}
  }
}
```

### Error handling

| Situation | Status | `detail.error` |
|---|---|---|
| Brief fails Pydantic checks (e.g. negative budget, no platforms) | 422 | standard FastAPI validation list |
| Model answer still invalid after one repair round | 422 | `plan_failed_validation` (lists every failed check) |
| No key and the brief has no cached plan | 503 | `live_generation_unavailable` |
| Groq rejects the key / rate limit / timeout | 502 / 503 / 504 | `llm_auth_failed` / `llm_rate_limited` / `llm_timeout` |
| Uploaded CSV missing required columns | 400 | message names the missing columns |

Ready-to-paste request bodies are in `demo/requests/`; matching responses are in `demo/responses/`.

---

## Run without Docker

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # optional: add GROQ_API_KEY
uvicorn app.main:app --reload
```

Tests (no API key or network needed; the model call is replaced with fixed answers):

```bash
pip install -r requirements-dev.txt
pytest                      # 22 tests
```

---

## Repository structure

```
ai-marketing-copilot/
├── app/                        # Member C: FastAPI application
│   ├── main.py                 #   endpoints, error handling, timing header
│   ├── schemas.py              #   Pydantic request/response models (shared interface)
│   ├── config.py               #   paths and environment variables
│   └── services/
│       ├── insights_service.py #   calls Member A's analysis
│       ├── planner_service.py  #   calls Member B's prompt/parser/validator, Groq call, repair round
│       └── summary_service.py  #   rule-based summary and recommendations
├── data_analysis/              # Member A: cleaning, response-rate analysis, baseline model
│   ├── data_processing.py, campaign_analysis.py, charts.py, run_analysis.py, EDA.ipynb
│   ├── data/bank-additional-full.csv
│   └── outputs/historical_insights.json, charts/
├── genai_planner/              # Member B: prompt, planner, validation, evaluation
│   ├── campaign_planner.py, validate_campaign_plan.py, evaluate_campaign_plans.py
│   ├── prompts/campaign_planner_prompt.txt
│   ├── campaign_briefs/        #   3 group-created sample briefs (simulated, not UCI data)
│   └── outputs/                #   3 generated plans + evaluation_summary.json
├── tests/                      # pytest suite + mock LLM server for offline HTTP tests
├── scripts/                    # api_smoke_test.py, run_docker_tests.sh
├── demo/                       # request bodies and responses for the class demo
├── docs/architecture.png
├── test_results/               # output of the end-to-end test
├── Dockerfile, .dockerignore, requirements.txt, requirements-dev.txt, .env.example
```

Member A's and Member B's folders keep their own README and can still be run on their own.

## Data

UCI Bank Marketing dataset, `bank-additional-full.csv` (41,188 calls, May 2008 – Nov 2010; 41,176 after removing
12 exact duplicates). Moro, S., Rita, P., & Cortez, P. (2014). https://doi.org/10.24432/C5K306 (CC BY 4.0).

The data describes Portuguese bank **phone** campaigns for **term deposits**. It does not measure email, SMS,
social media, budgets, or other products; plans label those parts as planning assumptions. Historical response
rates are associations, not causal effects. The three campaign briefs are group-created simulated inputs.

## Security

The Groq key is read from the environment at run time. `.env` is excluded by `.gitignore` and `.dockerignore`,
so it never enters the repository or the image; only `.env.example` is committed.

## Team contributions

| Member | Contribution |
|---|---|
| Ruoxi (Member A) | Data cleaning and quality checks, response-rate and segment analysis, baseline response-ranking model, charts, `historical_insights.json`, analysis endpoints |
| Sisi Miao (Member B) | Campaign brief schema and sample briefs, grounded prompt design, planner, plan validation and evaluation, final report integration |
| Xinying (Cindy) Li (Member C) | FastAPI application and Pydantic schemas, integration of A and B modules, repair round and error handling, summary endpoint, Docker, tests, README, GitHub repository |
