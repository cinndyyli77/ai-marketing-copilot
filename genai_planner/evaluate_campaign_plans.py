import json
from pathlib import Path

from validate_campaign_plan import (
    load_json,
    validate_campaign_plan
)


BASE_DIR = Path(__file__).resolve().parent

CAMPAIGNS = [
    "savings_account",
    "credit_card",
    "retirement_product"
]


def evaluate_all_campaigns():
    historical_insights = load_json(
        BASE_DIR / "data" / "historical_insights.json"
    )

    results = []
    plans_passed = 0

    for campaign_name in CAMPAIGNS:
        brief_path = (
            BASE_DIR
            / "campaign_briefs"
            / f"{campaign_name}.json"
        )

        plan_path = (
            BASE_DIR
            / "outputs"
            / f"{campaign_name}_plan.json"
        )

        campaign_brief = load_json(brief_path)
        campaign_plan = load_json(plan_path)

        validation_errors = validate_campaign_plan(
            historical_insights,
            campaign_brief,
            campaign_plan
        )

        passed = len(validation_errors) == 0

        if passed:
            plans_passed += 1

        results.append(
            {
                "campaign": campaign_name,
                "passed": passed,
                "number_of_errors": len(validation_errors),
                "errors": validation_errors
            }
        )

    plans_tested = len(CAMPAIGNS)
    plans_failed = plans_tested - plans_passed
    validation_pass_rate = plans_passed / plans_tested

    evaluation_summary = {
        "evaluation_status": "integrated_historical_data_test",
        "plans_tested": plans_tested,
        "plans_passed": plans_passed,
        "plans_failed": plans_failed,
        "validation_pass_rate": validation_pass_rate,
        "results": results
    }

    return evaluation_summary


if __name__ == "__main__":
    evaluation_summary = evaluate_all_campaigns()

    output_path = (
        BASE_DIR
        / "outputs"
        / "evaluation_summary.json"
    )

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            evaluation_summary,
            file,
            indent=2,
            ensure_ascii=False
        )

    print("Evaluation completed.")
    print(
        f"Plans tested: "
        f"{evaluation_summary['plans_tested']}"
    )
    print(
        f"Plans passed: "
        f"{evaluation_summary['plans_passed']}"
    )
    print(
        f"Plans failed: "
        f"{evaluation_summary['plans_failed']}"
    )
    print(
        "Validation pass rate: "
        f"{evaluation_summary['validation_pass_rate']:.2%}"
    )
    print(f"Evaluation saved to: {output_path}")
