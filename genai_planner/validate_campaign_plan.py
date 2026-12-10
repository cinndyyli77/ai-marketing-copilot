import argparse
import json
import math

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def load_json(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def validate_campaign_plan(
    historical_insights,
    campaign_brief,
    campaign_plan
):
    errors = []

    required_fields = {
        "campaign_name",
        "recommended_target_audience",
        "campaign_strategy",
        "key_messages",
        "channel_plan",
        "content_calendar",
        "budget_allocation",
        "evidence_used",
        "assumptions_and_limitations"
    }

    missing_fields = required_fields - campaign_plan.keys()

    if missing_fields:
        errors.append(
            f"Missing required fields: {sorted(missing_fields)}"
        )

    expected_budget = campaign_brief["estimated_budget"]

    actual_budget = sum(
        item.get("amount", 0)
        for item in campaign_plan.get("budget_allocation", [])
    )

    if actual_budget != expected_budget:
        errors.append(
            f"Budget mismatch: expected {expected_budget}, "
            f"but received {actual_budget}."
        )

    expected_duration = campaign_brief["campaign_duration_days"]

    actual_duration = campaign_plan.get(
        "campaign_strategy",
        {}
    ).get("duration_days")

    if actual_duration != expected_duration:
        errors.append(
            f"Duration mismatch: expected {expected_duration} days, "
            f"but received {actual_duration}."
        )

    allowed_channels = {
        channel.lower()
        for channel in campaign_brief["target_platforms"]
    }

    used_channels = set()

    for item in campaign_plan.get("channel_plan", []):
        channel = item.get("channel")

        if channel:
            used_channels.add(channel.lower())

    for item in campaign_plan.get("content_calendar", []):
        channel = item.get("channel")

        if channel:
            used_channels.add(channel.lower())

    unsupported_channels = used_channels - allowed_channels

    if unsupported_channels:
        errors.append(
            "Unsupported channels were used: "
            f"{sorted(unsupported_channels)}"
        )

    valid_insight_ids = {
        insight["insight_id"]
        for insight in historical_insights["insights"]
    }

    contact_method_insight_ids = {
        insight["insight_id"]
        for insight in historical_insights["insights"]
        if insight.get("dimension") == "contact_method"
    }

    referenced_insight_ids = set()

    target_audience = campaign_plan.get(
        "recommended_target_audience",
        {}
    )

    referenced_insight_ids.update(
        target_audience.get("supporting_insight_ids", [])
    )

    for item in campaign_plan.get("channel_plan", []):
        referenced_insight_ids.update(
            item.get("supporting_insight_ids", [])
        )

        channel = str(item.get("channel", "")).lower()
        channel_ids = set(
            item.get("supporting_insight_ids", [])
        )

        if channel in {"email", "sms", "social media"}:
            invalid_channel_evidence = (
                channel_ids & contact_method_insight_ids
            )

            if invalid_channel_evidence:
                errors.append(
                    f"{channel} cannot use phone contact-method "
                    "insights as channel-effectiveness evidence: "
                    f"{sorted(invalid_channel_evidence)}"
                )

    for item in campaign_plan.get("evidence_used", []):
        insight_id = item.get("insight_id")

        if insight_id:
            referenced_insight_ids.add(insight_id)

    invalid_insight_ids = (
        referenced_insight_ids - valid_insight_ids
    )

    if invalid_insight_ids:
        errors.append(
            "Invalid insight IDs were referenced: "
            f"{sorted(invalid_insight_ids)}"
        )

    maximum_week = math.ceil(expected_duration / 7)

    for item in campaign_plan.get("content_calendar", []):
        week = item.get("week")

        if not isinstance(week, int):
            errors.append(
                "Every content calendar week must be an integer."
            )
        elif week < 1 or week > maximum_week:
            errors.append(
                f"Content calendar week {week} is outside "
                f"the 1-{maximum_week} week campaign period."
            )

    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Validate a generated campaign plan."
    )

    parser.add_argument(
        "--brief",
        default="savings_account.json",
        help="Campaign brief filename inside campaign_briefs."
    )

    parser.add_argument(
        "--insights",
        default="historical_insights.json",
        help="Historical insights filename inside data."
    )

    parser.add_argument(
        "--plan",
        default=None,
        help="Campaign plan filename inside outputs."
    )

    args = parser.parse_args()

    brief_name = Path(args.brief).stem

    if args.plan is None:
        plan_filename = f"{brief_name}_plan.json"
    else:
        plan_filename = args.plan

    historical_insights_path = (
        BASE_DIR / "data" / args.insights
    )

    campaign_brief_path = (
        BASE_DIR / "campaign_briefs" / args.brief
    )

    campaign_plan_path = (
        BASE_DIR / "outputs" / plan_filename
    )

    if not historical_insights_path.exists():
        raise FileNotFoundError(
            f"Historical insights file not found: "
            f"{historical_insights_path}"
        )

    if not campaign_brief_path.exists():
        raise FileNotFoundError(
            f"Campaign brief file not found: "
            f"{campaign_brief_path}"
        )

    if not campaign_plan_path.exists():
        raise FileNotFoundError(
            f"Campaign plan file not found: "
            f"{campaign_plan_path}"
        )

    historical_insights = load_json(
        historical_insights_path
    )

    campaign_brief = load_json(
        campaign_brief_path
    )

    campaign_plan = load_json(
        campaign_plan_path
    )

    validation_errors = validate_campaign_plan(
        historical_insights,
        campaign_brief,
        campaign_plan
    )

    print(f"Campaign brief: {args.brief}")
    print(f"Campaign plan: {plan_filename}")

    if validation_errors:
        print("Validation failed:")

        for error in validation_errors:
            print(f"- {error}")

    else:
        print("Validation passed.")
        print("Budget total is correct.")
        print("Campaign duration is correct.")
        print("All channels are allowed.")
        print("All referenced insight IDs are valid.")
        print("Content calendar weeks are valid.")
