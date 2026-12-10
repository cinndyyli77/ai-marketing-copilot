"""Rule-based campaign summary and follow-up recommendations.

No model call: the summary is built only from the plan's own fields and the
historical insights, so it is instant, repeatable, and cannot invent numbers.
"""
import app.config as config  # noqa: F401  (adds genai_planner/ to the import path)
from validate_campaign_plan import validate_campaign_plan

# Insight dimensions that describe customer groups (not call counts or years).
SEGMENT_DIMENSIONS = {"previous_outcome", "age", "job", "education"}


def _money(value):
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def _join(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def summarize(plan, insights, brief=None):
    by_id = {i["insight_id"]: i for i in insights["insights"]}

    channels = []
    for item in plan["channel_plan"]:
        if item["channel"] not in channels:
            channels.append(item["channel"])
    backed = [c["channel"] for c in plan["channel_plan"] if c.get("supporting_insight_ids")]
    assumed = [c for c in channels if c not in backed]

    budget = plan["budget_allocation"]
    total = sum(b["amount"] for b in budget)
    breakdown = [{"category": b["category"], "amount": b["amount"],
                  "share": round(b["amount"] / total, 4) if total else 0.0} for b in budget]
    largest = max(breakdown, key=lambda b: b["amount"])

    cited_ids = []
    for insight_id in (plan["recommended_target_audience"].get("supporting_insight_ids", [])
                       + [e["insight_id"] for e in plan.get("evidence_used", [])]):
        if insight_id not in cited_ids:
            cited_ids.append(insight_id)
    cited = [{"insight_id": i, "segment": by_id.get(i, {}).get("segment"),
              "response_rate": by_id.get(i, {}).get("response_rate")} for i in cited_ids]

    weeks = sorted({c["week"] for c in plan["content_calendar"]})
    strategy = plan["campaign_strategy"]

    summary = {
        "campaign_name": plan["campaign_name"],
        "objective": strategy["objective"],
        "duration_days": strategy["duration_days"],
        "target_audience": plan["recommended_target_audience"]["description"],
        "channels": channels,
        "evidence_backed_channels": backed,
        "assumption_based_channels": assumed,
        "total_budget": total,
        "budget_breakdown": breakdown,
        "content_calendar_items": len(plan["content_calendar"]),
        "weeks_covered": weeks,
        "key_message_count": len(plan["key_messages"]),
        "cited_insights": cited,
        "limitations_count": len(plan["assumptions_and_limitations"]),
    }

    text = (
        f"{plan['campaign_name']} is a {strategy['duration_days']}-day campaign on "
        f"{_join(channels)} with a total budget of {_money(total)}. "
        f"It cites {len(cited_ids)} historical insight(s)"
        + (f" ({', '.join(cited_ids)})" if cited_ids else "") + ". "
        f"{len(backed)} of {len(channels)} channel(s) are backed by historical evidence; "
        f"{len(assumed)} rely on planning assumptions. "
        f"The largest budget line is {largest['category']} ({largest['share']:.0%}). "
        f"The calendar has {len(plan['content_calendar'])} item(s) across week(s) "
        f"{', '.join(str(w) for w in weeks)}."
    )

    recs = []
    if assumed:
        recs.append(f"Pilot {_join(assumed)} with a small test group and track response before "
                    f"scaling, because the historical data covers phone campaigns only and does not "
                    f"measure {_join(assumed)} performance.")
    segments = [c for c in cited if c["insight_id"] in by_id
                and by_id[c["insight_id"]]["dimension"] in SEGMENT_DIMENSIONS]
    if segments:
        detail = "; ".join(f"{s['segment']} {s['response_rate']:.1%}" for s in segments)
        recs.append(f"Report results separately for the cited segments and compare them with their "
                    f"historical phone response rates ({detail}) as a reference, not a target.")
    overall = insights["dataset_summary"]["overall_response_rate"]
    recs.append(f"Treat the historical overall response rate ({overall:.2%}) only as a reference "
                f"point: it comes from phone campaigns for term deposits, so set real targets after "
                f"the first weeks of results.")
    recs.append(f"Re-allocate the budget after the pilot. The dataset has no cost data, so the "
                f"current split (largest line: {largest['category']}, {largest['share']:.0%}) is a "
                f"planning assumption.")

    validation = None
    if brief is not None:
        errors = validate_campaign_plan(insights, brief, plan)
        validation = {"passed": not errors, "errors": errors}
        if brief.get("constraints"):
            recs.append(f"Have compliance review the key messages and calendar against the "
                        f"{len(brief['constraints'])} constraint(s) in the brief before launch.")
        if errors:
            recs.insert(0, "Fix the validation problems listed under 'validation' before using this plan.")

    return {"summary": summary, "summary_text": text,
            "future_recommendations": recs, "validation": validation}
