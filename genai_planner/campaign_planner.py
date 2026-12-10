import argparse
import json
import os

from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parent
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

def load_json(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_text(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        return file.read()


def build_prompt(historical_insights, campaign_brief):
    template_path = (
        BASE_DIR / "prompts" / "campaign_planner_prompt.txt"
    )
    prompt_template = load_text(template_path)

    historical_insights_text = json.dumps(
        historical_insights,
        indent=2,
        ensure_ascii=False
    )

    campaign_brief_text = json.dumps(
        campaign_brief,
        indent=2,
        ensure_ascii=False
    )

    completed_prompt = prompt_template.replace(
        "{historical_insights}",
        historical_insights_text
    )

    completed_prompt = completed_prompt.replace(
        "{campaign_brief}",
        campaign_brief_text
    )

    return completed_prompt


def generate_campaign_plan(completed_prompt):
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY was not found. Please check the local .env file."
        )

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1"
    )

    response = client.responses.create(
        model=model_name,
        input=completed_prompt,
        temperature=0.1,
        max_output_tokens=6000
    )

    return response.output_text


def parse_campaign_plan(response_text):
    cleaned_text = response_text.strip()

    if cleaned_text.startswith("```json"):
        cleaned_text = cleaned_text[7:]

    if cleaned_text.startswith("```"):
        cleaned_text = cleaned_text[3:]

    if cleaned_text.endswith("```"):
        cleaned_text = cleaned_text[:-3]

    return json.loads(cleaned_text.strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate a data-driven campaign plan."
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
        "--prompt-only",
        action="store_true",
        help="Build and save the prompt without calling the API."
    )

    args = parser.parse_args()

    historical_insights_path = (
        BASE_DIR / "data" / args.insights
    )

    campaign_brief_path = (
        BASE_DIR / "campaign_briefs" / args.brief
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

    historical_insights = load_json(
        historical_insights_path
    )

    campaign_brief = load_json(
        campaign_brief_path
    )

    completed_prompt = build_prompt(
        historical_insights,
        campaign_brief
    )

    brief_name = Path(args.brief).stem

    assembled_prompt_path = (
        BASE_DIR
        / "outputs"
        / f"{brief_name}_assembled_prompt.txt"
    )

    assembled_prompt_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        assembled_prompt_path,
        "w",
        encoding="utf-8"
    ) as file:
        file.write(completed_prompt)

    print("Prompt created successfully.")
    print(f"Campaign brief: {args.brief}")
    print(f"Historical insights: {args.insights}")

    if args.prompt_only:
        print(f"Prompt saved to: {assembled_prompt_path}")
        raise SystemExit(0)

    print("Sending prompt to Groq API...")

    response_text = generate_campaign_plan(
        completed_prompt
    )

    raw_output_path = (
        BASE_DIR
        / "outputs"
        / f"{brief_name}_plan_raw.txt"
    )

    with open(
        raw_output_path,
        "w",
        encoding="utf-8"
    ) as file:
        file.write(response_text)

    try:
        campaign_plan = parse_campaign_plan(
            response_text
        )

        final_output_path = (
            BASE_DIR
            / "outputs"
            / f"{brief_name}_plan.json"
        )

        with open(
            final_output_path,
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                campaign_plan,
                file,
                indent=2,
                ensure_ascii=False
            )

        print("Campaign plan generated successfully.")
        print(
            f"Campaign plan saved to: "
            f"{final_output_path}"
        )

    except json.JSONDecodeError:
        print("The model response was not valid JSON.")
        print(
            f"Raw response saved to: "
            f"{raw_output_path}"
        )
