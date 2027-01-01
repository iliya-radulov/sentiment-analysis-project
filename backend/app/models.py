from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class FeedCreate(BaseModel):
    name: str = Field("", max_length=120)
    url: str = Field(..., min_length=4)
    category: str = "general"
    source_tier: Literal["context", "pulse", "anchor"] = "context"
    credibility_score: float = Field(0.65, ge=0.0, le=1.0)


class FeedOut(BaseModel):
    id: int
    name: str
    url: str
    category: str
    source_tier: str
    credibility_score: float
    last_fetched_at: Optional[str] = None
    created_at: str


class IngestUrlRequest(BaseModel):
    url: str = Field(..., min_length=5)
    source_name: Optional[str] = None
    auto_analyze: bool = True


class IngestPasteRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    text: str = Field(..., min_length=20)
    source_name: str = "Pasted Post / LinkedIn"
    url: Optional[str] = None
    auto_analyze: bool = True


class ExtractedActorShift(BaseModel):
    actor: str
    stance_summary: str
    position_delta: float = Field(0.0, ge=-30.0, le=30.0)
    salience_delta: float = Field(0.0, ge=-0.3, le=0.3)
    credibility_delta: float = Field(0.0, ge=-0.3, le=0.3)


class DeSpinAnalysisOut(BaseModel):
    id: int
    article_id: int
    provider_used: str
    rule_based: bool = False
    detected_language: str = "en"
    core_message: str
    headline_divergence_score: int = Field(..., ge=0, le=100)
    spin_explanation: str
    signal_type: Literal["costly_action", "mixed", "cheap_talk"]
    hard_facts: List[str] = Field(default_factory=list)
    cheap_talk: List[str] = Field(default_factory=list)
    primary_evidence: List[str] = Field(default_factory=list)
    extracted_actors: List[ExtractedActorShift] = Field(default_factory=list)
    created_at: str


class ArticleOut(BaseModel):
    id: int
    feed_id: Optional[int] = None
    source_name: str
    url: Optional[str] = None
    original_title: str
    raw_text: str
    published_at: Optional[str] = None
    ingested_at: str
    source_type: str
    analysis: Optional[DeSpinAnalysisOut] = None
    analysis_error: Optional[str] = None


class ActorCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    role: str = ""
    position: float = Field(50.0, ge=0.0, le=100.0)
    leverage: float = Field(0.5, ge=0.05, le=1.0)
    salience: float = Field(0.6, ge=0.05, le=1.0)
    credibility: float = Field(0.7, ge=0.05, le=1.0)
    notes: str = ""


class ActorUpdate(BaseModel):
    position: Optional[float] = Field(None, ge=0.0, le=100.0)
    leverage: Optional[float] = Field(None, ge=0.05, le=1.0)
    salience: Optional[float] = Field(None, ge=0.05, le=1.0)
    credibility: Optional[float] = Field(None, ge=0.05, le=1.0)
    notes: Optional[str] = None


class ActorOut(BaseModel):
    id: int
    scenario_id: int
    name: str
    role: str
    position: float
    leverage: float
    salience: float
    credibility: float
    notes: str


class ScenarioCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=160)
    question: str = Field(..., min_length=5, max_length=300)
    axis_low_label: str = "0 — Full Rollback / Delay"
    axis_high_label: str = "100 — Strict Immediate Action"
    threshold: float = Field(60.0, ge=0.0, le=100.0)
    base_rate: float = Field(0.5, ge=0.01, le=0.99)
    actors: List[ActorCreate] = Field(default_factory=list)


class EvidenceLogOut(BaseModel):
    id: int
    scenario_id: int
    article_id: Optional[int] = None
    actor_name: str
    position_delta: float
    salience_delta: float
    credibility_delta: float
    signal_type: str
    quote_or_reason: str
    applied_at: str


class ForecastOut(BaseModel):
    id: int
    scenario_id: int
    equilibrium_position: float
    probability: float
    model_probability: Optional[float] = None  # None: made before v2 stored it
    llm_adjustment: Optional[float] = None
    strategist_view: str
    skeptic_view: str
    synthesis: str
    invalidation_triggers: List[str] = Field(default_factory=list)
    provider_used: str
    scored: bool = True
    created_at: str


class ScenarioSummaryOut(BaseModel):
    id: int
    title: str
    question: str
    axis_low_label: str
    axis_high_label: str
    threshold: float
    base_rate: float
    status: str
    resolved_outcome: Optional[float] = None
    resolved_at: Optional[str] = None
    actor_count: int
    latest_probability: Optional[float] = None
    latest_equilibrium: Optional[float] = None
    updated_at: str


class BatchCreate(BaseModel):
    article_id: int
    title: str = Field(..., min_length=3, max_length=150)
    question: str = Field(..., min_length=5, max_length=290)
    axis_low_label: str = Field(..., min_length=1, max_length=120)
    axis_high_label: str = Field(..., min_length=1, max_length=120)
    threshold: float = Field(50.0, ge=5.0, le=95.0)
    runs: int = Field(10, ge=1, le=30)


class BaseRateUpdate(BaseModel):
    base_rate: float = Field(..., ge=0.01, le=0.99)
    reason: str = Field("", max_length=500)


class ResolveScenarioRequest(BaseModel):
    outcome: Literal["yes", "no"]
    notes: str = Field("", max_length=500)


class ApplyArticleToScenarioRequest(BaseModel):
    article_id: int
    actor_name: Optional[str] = None
    position_delta: Optional[float] = Field(None, ge=-30.0, le=30.0)
    salience_delta: Optional[float] = Field(None, ge=-0.3, le=0.3)
    credibility_delta: Optional[float] = Field(None, ge=-0.3, le=0.3)
    reason: Optional[str] = None
    auto_add_actors: bool = True


class ClusterMemberOut(BaseModel):
    article_id: int
    source_name: str
    url: Optional[str] = None
    original_title: str
    detected_language: str = "en"
    core_message: str
    headline_divergence_score: int
    signal_type: str
    role: Literal["primary_breaker", "independent_corroboration", "derivative_echo"]
    similarity_score: float
    novelty_score: float


class ClusterOut(BaseModel):
    id: int
    title: str
    consensus_message: str
    framing_comparison: List[str] = Field(default_factory=list)
    article_count: int
    independent_count: int
    echo_count: int
    min_spin: int
    max_spin: int
    dominant_signal_type: str
    effective_weight: float
    languages: List[str] = Field(default_factory=list)
    extracted_actors: List[ExtractedActorShift] = Field(default_factory=list)
    provider_used: str
    updated_at: str
    members: List[ClusterMemberOut] = Field(default_factory=list)


class SourceScorecardOut(BaseModel):
    source_name: str
    feed_id: Optional[int] = None
    source_tier: str
    article_count: int
    analyzed_count: int
    arena_contributions: int
    forecast_hits: int = 0
    forecast_misses: int = 0
    credibility_pct: int
    headline_honesty_pct: int
    evidence_depth_pct: int
    originality_pct: int
    avg_spin: int
    costly_action_count: int
    cheap_talk_count: int
    echo_count: int
    verdict: str


class LLMSettingsUpdate(BaseModel):
    llm_provider: Literal["ollama", "openai_compat"]
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"
    api_base_url: str = "https://api.openai.com/v1"
    api_key: Optional[str] = None
    api_model: str = "gpt-4o-mini"
