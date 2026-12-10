"""API tests. The Groq call is replaced with fixed answers, so these run offline
and without an API key:  pytest"""
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import insights_service, planner_service

ROOT = Path(__file__).resolve().parent.parent
BRIEFS = ROOT / "genai_planner" / "campaign_briefs"
PLANS = ROOT / "genai_planner" / "outputs"
SAMPLES = ["savings_account", "credit_card", "retirement_product"]

client = TestClient(app)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    insights_service.reset()
    yield
    insights_service.reset()


@pytest.fixture
def fake_llm(monkeypatch):
    """Queue of model answers; also records the prompts the API sent."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    answers, prompts = [], []

    def _call(prompt):
        prompts.append(prompt)
        return answers.pop(0)

    monkeypatch.setattr(planner_service, "call_llm", _call)
    return answers, prompts


def custom_brief():
    brief = load(BRIEFS / "savings_account.json")
    brief["product_name"] = "Test Savings Plus"   # not a sample brief, so no cached plan
    return brief


# ---------- system and data ----------

def test_root_redirects_to_docs():
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"


def test_health_without_key():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["model"] == "openai/gpt-oss-20b"
    assert body["groq_api_key_configured"] is False and body["cached_sample_plans"] == 3
    assert "X-Process-Time-Ms" in r.headers


def test_customer_insights_match_member_a_file():
    r = client.get("/customer-insights")
    assert r.status_code == 200
    assert r.json() == load(ROOT / "data_analysis" / "outputs" / "historical_insights.json")
    assert r.json()["dataset_summary"] == {
        "sample_size": 41176, "positive_responses": 4639, "overall_response_rate": 0.1127}


def test_analyze_data_recomputes_the_same_insights():
    r = client.post("/analyze-data", data={"dataset": "bank-additional-full"})
    assert r.status_code == 200
    body = r.json()
    assert body["historical_insights"] == load(ROOT / "data_analysis" / "outputs" / "historical_insights.json")
    assert body["data_quality"]["rows"] == 41188 and body["data_quality"]["exact_duplicate_rows"] == 12


def test_analyze_data_upload_replaces_current_insights():
    raw = (ROOT / "data_analysis" / "data" / "bank-additional-full.csv").read_text(encoding="utf-8")
    small = "\n".join(raw.splitlines()[:3001])   # header + first 3,000 rows
    r = client.post("/analyze-data", files={"file": ("sample.csv", small, "text/csv")})
    assert r.status_code == 200
    uploaded = r.json()["historical_insights"]
    assert uploaded["dataset_summary"]["sample_size"] < 3001
    assert client.get("/customer-insights").json() == uploaded


def test_analyze_data_rejects_bad_file():
    r = client.post("/analyze-data", files={"file": ("bad.csv", "a,b\n1,2\n", "text/csv")})
    assert r.status_code == 400 and "Missing required columns" in r.json()["detail"]


def test_analyze_data_unknown_dataset():
    r = client.post("/analyze-data", data={"dataset": "does-not-exist"})
    assert r.status_code == 404


# ---------- generation ----------

@pytest.mark.parametrize("name", SAMPLES)
def test_cached_sample_plans_pass_validation(name):
    r = client.post("/generate-campaign-plan", json={"campaign_brief": load(BRIEFS / f"{name}.json")})
    assert r.status_code == 200
    meta = r.json()["metadata"]
    assert meta["mode"] == "cached_sample" and meta["validation"] == {"passed": True, "errors": []}
    assert r.json()["campaign_plan"] == load(PLANS / f"{name}_plan.json")


def test_new_brief_without_key_returns_503():
    r = client.post("/generate-campaign-plan", json={"campaign_brief": custom_brief()})
    assert r.status_code == 503 and r.json()["detail"]["error"] == "live_generation_unavailable"


def test_cached_mode_for_new_brief_returns_404():
    r = client.post("/generate-campaign-plan?mode=cached", json={"campaign_brief": custom_brief()})
    assert r.status_code == 404


def test_invalid_brief_returns_422():
    brief = custom_brief()
    brief["estimated_budget"] = -5
    r = client.post("/generate-campaign-plan", json={"campaign_brief": brief})
    assert r.status_code == 422


def test_live_generation_valid_on_first_try(fake_llm):
    answers, prompts = fake_llm
    plan = load(PLANS / "savings_account_plan.json")
    answers.append(json.dumps(plan))
    brief = custom_brief()
    brief["product_name"] = "High-Yield Savings Account"
    r = client.post("/generate-campaign-plan?mode=live", json={"campaign_brief": brief})
    assert r.status_code == 200
    meta = r.json()["metadata"]
    assert meta["mode"] == "live" and meta["attempts"] == 1 and meta["validation"]["passed"]
    assert len(prompts) == 1 and '"overall_response_rate": 0.1127' in prompts[0]


def test_code_fenced_json_is_accepted(fake_llm):
    answers, _ = fake_llm
    answers.append("```json\n" + json.dumps(load(PLANS / "savings_account_plan.json")) + "\n```")
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 200 and r.json()["metadata"]["attempts"] == 1


def test_invalid_json_triggers_one_repair(fake_llm):
    answers, prompts = fake_llm
    answers += ["Sorry, here is the plan: {not json", json.dumps(load(PLANS / "savings_account_plan.json"))]
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 200 and r.json()["metadata"]["attempts"] == 2
    assert "not valid JSON" in prompts[1]


def test_budget_error_repaired(fake_llm):
    answers, prompts = fake_llm
    good = load(PLANS / "savings_account_plan.json")
    bad = copy.deepcopy(good)
    bad["budget_allocation"][0]["amount"] += 1000
    answers += [json.dumps(bad), json.dumps(good)]
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 200 and r.json()["metadata"]["attempts"] == 2
    assert "Budget mismatch" in prompts[1]


def test_unknown_insight_id_fails_after_repair(fake_llm):
    answers, _ = fake_llm
    bad = load(PLANS / "savings_account_plan.json")
    bad["evidence_used"].append({"insight_id": "SEG_999", "explanation": "made up"})
    answers += [json.dumps(bad), json.dumps(bad)]
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["attempts"] == 2 and any("SEG_999" in e for e in detail["errors"])


def test_disallowed_channel_and_missing_field_are_caught(fake_llm):
    answers, _ = fake_llm
    bad = load(PLANS / "savings_account_plan.json")
    bad["channel_plan"].append({"channel": "TV", "reason": "x", "supporting_insight_ids": []})
    del bad["assumptions_and_limitations"]
    answers += [json.dumps(bad), json.dumps(bad)]
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 422
    assert any("assumptions_and_limitations" in e for e in r.json()["detail"]["errors"])


def test_insights_in_request_are_used(fake_llm):
    answers, prompts = fake_llm
    insights = load(ROOT / "data_analysis" / "outputs" / "historical_insights.json")
    answers.append(json.dumps(load(PLANS / "savings_account_plan.json")))
    r = client.post("/generate-campaign-plan?mode=live",
                    json={"historical_insights": insights,
                          "campaign_brief": load(BRIEFS / "savings_account.json")})
    assert r.status_code == 200 and r.json()["metadata"]["insights_source"] == "request"


# ---------- summary ----------

def test_summarize_campaign():
    plan = load(PLANS / "savings_account_plan.json")
    brief = load(BRIEFS / "savings_account.json")
    r = client.post("/summarize-campaign", json={"campaign_plan": plan, "campaign_brief": brief})
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["total_budget"] == brief["estimated_budget"]
    assert abs(sum(b["share"] for b in body["summary"]["budget_breakdown"]) - 1) < 1e-6
    assert body["validation"]["passed"] is True
    assert len(body["future_recommendations"]) >= 3
    assert "11.27%" in " ".join(body["future_recommendations"])


def test_summarize_flags_invalid_plan():
    plan = load(PLANS / "savings_account_plan.json")
    plan["budget_allocation"][0]["amount"] = 1
    brief = load(BRIEFS / "savings_account.json")
    r = client.post("/summarize-campaign", json={"campaign_plan": plan, "campaign_brief": brief})
    assert r.status_code == 200 and r.json()["validation"]["passed"] is False
