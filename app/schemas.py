"""Pydantic request and response models.

Field names follow the group's shared interface document:
historical_insights (Member A) -> campaign_brief (Member B) -> campaign_plan (Member B).
"""
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

Number = Union[int, float]


# ---------- historical_insights (Member A -> Member B) ----------

class DatasetSummary(BaseModel):
    sample_size: int = Field(gt=0)
    positive_responses: int = Field(ge=0)
    overall_response_rate: float = Field(ge=0, le=1)


class Insight(BaseModel):
    insight_id: str
    dimension: str
    segment: str
    sample_size: int = Field(gt=0)
    response_rate: float = Field(ge=0, le=1)
    comparison: str


class HistoricalInsights(BaseModel):
    dataset_summary: DatasetSummary
    insights: List[Insight] = Field(min_length=1)


# ---------- campaign_brief (user -> Member B) ----------

class CampaignBrief(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {
        "product_name": "High-Yield Savings Account",
        "product_description": "A savings account offering a competitive interest rate with no monthly maintenance fee.",
        "campaign_objective": "Encourage existing bank customers to open a high-yield savings account.",
        "estimated_budget": 20000,
        "target_platforms": ["email", "SMS"],
        "brand_style": "professional, trustworthy, and clear",
        "campaign_duration_days": 28,
        "constraints": [
            "Use only the supplied historical insights for data-based targeting.",
            "Do not invent response rates, sample sizes, or customer statistics.",
            "Avoid guaranteed-return claims.",
            "Do not contact customers more than twice per channel.",
        ],
    }})

    product_name: str = Field(min_length=1)
    product_description: str = Field(min_length=1)
    campaign_objective: str = Field(min_length=1)
    estimated_budget: Number = Field(gt=0, description="One currency unit; the plan's budget lines must add up to this.")
    target_platforms: List[str] = Field(min_length=1)
    brand_style: str = Field(min_length=1)
    campaign_duration_days: int = Field(gt=0, le=365)
    constraints: List[str] = Field(default_factory=list)


# ---------- campaign_plan (Member B -> Member C) ----------

class TargetAudience(BaseModel):
    description: str
    supporting_insight_ids: List[str] = Field(default_factory=list)


class CampaignStrategy(BaseModel):
    objective: str
    positioning: str
    duration_days: int


class KeyMessage(BaseModel):
    message: str
    brand_alignment: str


class ChannelPlanItem(BaseModel):
    channel: str
    reason: str
    supporting_insight_ids: List[str] = Field(default_factory=list)


class CalendarItem(BaseModel):
    week: int
    channel: str
    content: str


class BudgetItem(BaseModel):
    category: str
    amount: Number


class EvidenceItem(BaseModel):
    insight_id: str
    explanation: str


class CampaignPlan(BaseModel):
    campaign_name: str
    recommended_target_audience: TargetAudience
    campaign_strategy: CampaignStrategy
    key_messages: List[KeyMessage] = Field(min_length=1)
    channel_plan: List[ChannelPlanItem] = Field(min_length=1)
    content_calendar: List[CalendarItem] = Field(min_length=1)
    budget_allocation: List[BudgetItem] = Field(min_length=1)
    evidence_used: List[EvidenceItem]
    assumptions_and_limitations: List[str] = Field(min_length=1)


# ---------- endpoint bodies ----------

class GenerateRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {
        "campaign_brief": CampaignBrief.model_config["json_schema_extra"]["example"],
    }})

    historical_insights: Optional[HistoricalInsights] = Field(
        default=None,
        description="Leave out to use the insights from the latest /analyze-data run "
                    "(the built-in UCI analysis by default).")
    campaign_brief: CampaignBrief


class ValidationResult(BaseModel):
    passed: bool
    errors: List[str] = Field(default_factory=list)


class GenerationMetadata(BaseModel):
    provider: str
    model: str
    generated_at: str
    mode: Literal["live", "cached_sample"]
    attempts: int = Field(description="1 = first answer accepted; 2 = one repair round was needed.")
    latency_seconds: float
    insights_source: Literal["request", "server"]
    validation: ValidationResult


class GenerateResponse(BaseModel):
    campaign_plan: CampaignPlan
    metadata: GenerationMetadata


class SummarizeRequest(BaseModel):
    campaign_plan: CampaignPlan
    campaign_brief: Optional[CampaignBrief] = Field(
        default=None, description="Optional. When given, the plan is re-checked against the brief.")
    historical_insights: Optional[HistoricalInsights] = Field(
        default=None, description="Optional. Leave out to use the server's current insights.")


class BudgetLine(BaseModel):
    category: str
    amount: Number
    share: float


class CitedInsight(BaseModel):
    insight_id: str
    segment: Optional[str] = None
    response_rate: Optional[float] = None


class CampaignSummary(BaseModel):
    campaign_name: str
    objective: str
    duration_days: int
    target_audience: str
    channels: List[str]
    evidence_backed_channels: List[str]
    assumption_based_channels: List[str]
    total_budget: Number
    budget_breakdown: List[BudgetLine]
    content_calendar_items: int
    weeks_covered: List[int]
    key_message_count: int
    cited_insights: List[CitedInsight]
    limitations_count: int


class SummarizeResponse(BaseModel):
    summary: CampaignSummary
    summary_text: str
    future_recommendations: List[str]
    validation: Optional[ValidationResult] = None


class AnalyzeResponse(BaseModel):
    historical_insights: HistoricalInsights
    data_quality: Dict[str, Any]
    segment_ranking: List[Dict[str, Any]]
    call_yield: List[Dict[str, Any]]
    response_by_year: List[Dict[str, Any]]
    response_by_variable: Dict[str, List[Dict[str, Any]]]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    provider: str
    model: str
    groq_api_key_configured: bool
    live_generation_available: bool
    cached_sample_plans: int
    default_insights: int


class SampleBrief(BaseModel):
    name: str
    campaign_brief: CampaignBrief
    has_cached_plan: bool
