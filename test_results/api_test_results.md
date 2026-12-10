# API test results (2026-12-10T04:30:42+00:00)

- Base URL: http://localhost:8000; mode requested: auto; Groq key configured: True
- **Tests passed: 13/13 (100%)**
- Campaign plans returned and valid: 3/3
- Generation latency: mean 5733 ms (min 2809 ms, max 11501 ms)

| Test | Endpoint | Expected | Status | Result | Latency (ms) | Note |
|---|---|---|---|---|---|---|
| Health check | `GET /health` | 200 | 200 | PASS | 18 | key configured: True |
| Customer insights | `GET /customer-insights` | 200 | 200 | PASS | 3 | 41,176 records |
| Analyze built-in UCI data | `POST /analyze-data` | 200 | 200 | PASS | 666 |  |
| List sample briefs | `GET /sample-briefs` | 200 | 200 | PASS | 3 |  |
| Generate plan: savings_account | `POST /generate-campaign-plan` | 200 | 200 | PASS | 2809 | mode=live, attempts=1, valid=True |
| Summarize plan: savings_account | `POST /summarize-campaign` | 200 | 200 | PASS | 2 |  |
| Generate plan: credit_card | `POST /generate-campaign-plan` | 200 | 200 | PASS | 2889 | mode=live, attempts=1, valid=True |
| Summarize plan: credit_card | `POST /summarize-campaign` | 200 | 200 | PASS | 6 |  |
| Generate plan: retirement_product | `POST /generate-campaign-plan` | 200 | 200 | PASS | 11501 | mode=live, attempts=1, valid=True |
| Summarize plan: retirement_product | `POST /summarize-campaign` | 200 | 200 | PASS | 6 |  |
| Reject invalid brief (negative budget) | `POST /generate-campaign-plan` | 422 | 422 | PASS | 5 |  |
| Cached mode, unknown brief | `POST /generate-campaign-plan` | 404 | 404 | PASS | 4 |  |
| Unknown dataset name | `POST /analyze-data` | 404 | 404 | PASS | 3 |  |
