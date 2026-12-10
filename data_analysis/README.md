# Member A: data analysis

    pip install -r requirements.txt
    python run_analysis.py          # rebuilds everything in outputs/
    uvicorn api:app --reload        # then open http://127.0.0.1:8000/docs

| File | What it does |
|---|---|
| `data_processing.py` | Loads, checks and cleans the UCI files |
| `campaign_analysis.py` | Response rates, segment ranking, call yield, baseline model, insights |
| `charts.py` | The four charts |
| `api.py` | `POST /analyze-data`, `GET /customer-insights` |
| `EDA.ipynb` | The analysis step by step |
| `outputs/historical_insights.json` | Structured insights for the GenAI step and the API |

## For Members B and C

`outputs/historical_insights.json` follows the team format: `dataset_summary` plus `insights`, each with
`insight_id`, `dimension`, `segment`, `sample_size`, `response_rate` and `comparison`. Rates are decimals (0.6511 = 65.1%).

- Member B: copy the file into the planner's `data/` folder and run
  `python campaign_planner.py --insights historical_insights.json`.
- Member C: `GET /customer-insights` returns the same format. `POST /analyze-data` returns it under
  `historical_insights`, with the detailed tables. To add both to the group app: `app.include_router(router)`.
- The data covers phone calls for term deposits only. Budget, other channels and other products are assumptions.

## Data

UCI Bank Marketing (Moro, Rita & Cortez, 2014), https://doi.org/10.24432/C5K306.
File used: `data/bank-additional-full.csv`.
