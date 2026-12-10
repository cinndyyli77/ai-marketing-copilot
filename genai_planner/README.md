# AI Marketing Copilot — Campaign Planner

This folder contains the generative planning component of the group project. It combines Member A's historical bank-campaign insights with a structured campaign brief and uses the Groq API to create a JSON campaign plan.

## Data scope

The historical evidence comes from the UCI Bank Marketing dataset. It describes Portuguese bank phone campaigns for term deposits. It does not directly measure email, SMS, other banking products, campaign budgets, or content performance. Recommendations outside that scope are explicitly treated as planning assumptions.

## Setup

1. Install dependencies:

   `uv sync`

2. Copy `.env.example` to `.env` and replace the placeholder with a Groq API key. Never upload `.env`.

3. Confirm that Member A's file is stored at `data/historical_insights.json`.

## Build a prompt without using the API

`uv run python campaign_planner.py --brief savings_account.json --prompt-only`

## Generate and validate one plan

`uv run python campaign_planner.py --brief savings_account.json`

`uv run python validate_campaign_plan.py --brief savings_account.json`

The final plan is saved as `outputs/savings_account_plan.json`.

## Generate all three examples

Run the planner once for each brief:

- `savings_account.json`
- `credit_card.json`
- `retirement_product.json`

Then run:

`uv run python evaluate_campaign_plans.py`

The evaluation summary is saved as `outputs/evaluation_summary.json`.

## Main output fields

Each generated plan contains the target audience, campaign strategy, key messages, channel plan, content calendar, budget allocation, supporting evidence, and assumptions and limitations.
