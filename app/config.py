"""Paths and settings shared by the API.

The data-analysis module (Member A) and the GenAI planner (Member B) keep their
original flat imports so their own scripts still run on their own. The API adds
both folders to the import path once, here, so it can reuse their functions
without copying code.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_ANALYSIS_DIR = REPO_ROOT / "data_analysis"
GENAI_DIR = REPO_ROOT / "genai_planner"

for folder in (DATA_ANALYSIS_DIR, GENAI_DIR):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

# A local .env is optional. In Docker the key is passed with --env-file or -e.
load_dotenv(REPO_ROOT / ".env")

DEFAULT_INSIGHTS_FILE = DATA_ANALYSIS_DIR / "outputs" / "historical_insights.json"
SAMPLE_BRIEFS_DIR = GENAI_DIR / "campaign_briefs"
SAMPLE_PLANS_DIR = GENAI_DIR / "outputs"
SAMPLE_NAMES = ["savings_account", "credit_card", "retirement_product"]

APP_VERSION = "1.0.0"
PROVIDER = "Groq"
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def groq_api_key():
    """Read at call time so a key passed to the container is always picked up."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    return key if key and key != "your_groq_api_key_here" else None


def groq_model():
    return os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
