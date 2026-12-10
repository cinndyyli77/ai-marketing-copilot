"""Connects the API to Member B's GenAI planner (genai_planner/).

Flow for one request:
  build prompt (B) -> Groq call -> parse JSON (B) -> Pydantic schema check
  -> business-rule validation (B) -> if anything failed, one repair call -> re-check.
"""
import json
import time
from datetime import datetime, timezone

from pydantic import ValidationError

import app.config as config
from app.schemas import CampaignPlan
from campaign_planner import build_prompt, parse_campaign_plan
from validate_campaign_plan import validate_campaign_plan

REPAIR_TEMPLATE = """{original_prompt}

YOUR PREVIOUS RESPONSE:
{previous_response}

The previous response failed these automatic checks:
{errors}

Return the corrected campaign plan. Fix every listed problem, keep following all of the
instructions above, and return only valid JSON in the exact campaign_plan structure.
Do not include Markdown, code fences, comments, or additional explanation."""


class PlannerError(Exception):
    """Raised with an HTTP status code and a JSON-ready detail."""

    def __init__(self, status_code, detail):
        super().__init__(detail.get("message", "Planner error"))
        self.status_code = status_code
        self.detail = detail


def load_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def sample_briefs():
    out = []
    for name in config.SAMPLE_NAMES:
        brief_path = config.SAMPLE_BRIEFS_DIR / f"{name}.json"
        if brief_path.exists():
            out.append({"name": name, "campaign_brief": load_json(brief_path),
                        "has_cached_plan": (config.SAMPLE_PLANS_DIR / f"{name}_plan.json").exists()})
    return out


def find_cached_plan(brief, insights, default_insights):
    """A plan Member B generated and validated earlier, for one of the three sample
    briefs with the built-in insights. Used for demos and machines without a key."""
    if insights != default_insights:
        return None
    for item in sample_briefs():
        if item["has_cached_plan"] and item["campaign_brief"] == brief:
            return item["name"], load_json(config.SAMPLE_PLANS_DIR / f"{item['name']}_plan.json")
    return None


def call_llm(prompt):
    """Same model call as genai_planner/campaign_planner.py, with a timeout."""
    from openai import OpenAI

    client = OpenAI(api_key=config.groq_api_key(), base_url=config.GROQ_BASE_URL,
                    timeout=config.LLM_TIMEOUT_SECONDS, max_retries=1)
    response = client.responses.create(model=config.groq_model(), input=prompt,
                                       temperature=0.1, max_output_tokens=6000)
    return response.output_text


def _parse(text):
    """Member B's parser first; if the model wrapped the JSON in extra text, keep
    only the outer {...} and try once more."""
    try:
        return parse_campaign_plan(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start:end + 1])


def check_plan(text, insights, brief):
    """Return (plan_dict or None, list of problems)."""
    try:
        plan = _parse(text or "")
    except json.JSONDecodeError as err:
        return None, [f"The response is not valid JSON ({err.msg} at position {err.pos})."]
    if not isinstance(plan, dict):
        return None, ["The response must be one JSON object."]
    try:
        CampaignPlan.model_validate(plan)
    except ValidationError as err:
        return plan, [f"Schema: {'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in err.errors()]
    return plan, validate_campaign_plan(insights, brief, plan)


def _llm_or_error(prompt):
    import openai

    try:
        return call_llm(prompt)
    except openai.AuthenticationError:
        raise PlannerError(502, {"error": "llm_auth_failed",
                                 "message": "Groq rejected the API key. Check GROQ_API_KEY."})
    except openai.RateLimitError:
        raise PlannerError(503, {"error": "llm_rate_limited",
                                 "message": "Groq rate limit reached. Wait a minute and try again."})
    except openai.APITimeoutError:
        raise PlannerError(504, {"error": "llm_timeout",
                                 "message": f"Groq did not answer within {config.LLM_TIMEOUT_SECONDS:.0f} seconds."})
    except openai.APIError as err:
        raise PlannerError(502, {"error": "llm_error", "message": f"Groq request failed: {err}"})


def _metadata(mode, attempts, started, insights_source, errors):
    return {"provider": config.PROVIDER, "model": config.groq_model(),
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": mode, "attempts": attempts,
            "latency_seconds": round(time.perf_counter() - started, 3),
            "insights_source": insights_source,
            "validation": {"passed": not errors, "errors": errors}}


def generate(brief, insights, insights_source, mode, default_insights):
    """mode: 'live' calls Groq, 'cached' returns a stored sample plan,
    'auto' calls Groq when a key is set and otherwise falls back to a stored plan."""
    started = time.perf_counter()
    has_key = config.groq_api_key() is not None

    if mode == "cached" or (mode == "auto" and not has_key):
        found = find_cached_plan(brief, insights, default_insights)
        if found:
            _, plan = found
            errors = validate_campaign_plan(insights, brief, plan)
            return {"campaign_plan": plan,
                    "metadata": _metadata("cached_sample", 0, started, insights_source, errors)}
        if mode == "cached":
            raise PlannerError(404, {
                "error": "no_cached_plan",
                "message": "Cached plans exist only for the three sample briefs with the built-in "
                           "insights. See GET /sample-briefs, or use mode=live."})
        raise PlannerError(503, {
            "error": "live_generation_unavailable",
            "message": "GROQ_API_KEY is not set, so only the three sample briefs can be answered "
                       "(from cached plans). Start the container with --env-file .env to "
                       "generate plans for new briefs."})

    if not has_key:
        raise PlannerError(503, {"error": "missing_api_key",
                                 "message": "GROQ_API_KEY is not set. Start the container with --env-file .env."})

    prompt = build_prompt(insights, brief)
    text = _llm_or_error(prompt)
    plan, errors = check_plan(text, insights, brief)
    attempts = 1

    if errors:
        repair_prompt = REPAIR_TEMPLATE.format(
            original_prompt=prompt, previous_response=text,
            errors="\n".join(f"- {e}" for e in errors))
        text = _llm_or_error(repair_prompt)
        plan, errors = check_plan(text, insights, brief)
        attempts = 2

    if errors:
        raise PlannerError(422, {
            "error": "plan_failed_validation",
            "message": "The model's plan still failed validation after one repair attempt.",
            "attempts": attempts, "errors": errors,
            "response_excerpt": (text or "")[:1500]})

    return {"campaign_plan": plan,
            "metadata": _metadata("live", attempts, started, insights_source, [])}
