import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class MatchScoreBreakdown(BaseModel):
    total: float
    semantic: float
    domain_overlap: float
    intent: float
    trl: float


class AnonymizedEntityProfile(BaseModel):
    profile_code: str
    org_type: str
    entity_type: str
    domains: List[str]
    primary_domains: List[str] = Field(default_factory=list)
    extra_domain_count: int = 0
    intent: str
    verified: bool
    portfolio_size: int


class RevealedEntityProfile(AnonymizedEntityProfile):
    """Extended profile shown after mutual explore — reveals identity."""

    id: uuid.UUID
    name: str
    contact_email: str


class MatchResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    score: float
    score_breakdown: MatchScoreBreakdown
    status: str
    entity_a_action: Optional[str] = None
    entity_b_action: Optional[str] = None
    identity_revealed_at: Optional[datetime] = None
    cooling_until: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    # Profiles are populated depending on reveal status
    counterpart_profile: Optional[AnonymizedEntityProfile] = None
    counterpart_revealed: Optional[RevealedEntityProfile] = None


class DiscoverDeckItem(BaseModel):
    """One discover/swipe card = one patent opportunity within a counterpart portfolio."""

    deck_key: str
    match_id: uuid.UUID
    patent_id: Optional[uuid.UUID] = None
    patent_no: Optional[str] = None
    focus_title: Optional[str] = None
    focus_summary: Optional[str] = None
    focus_domain: str
    focus_patent_count: int = 0
    score: float
    score_breakdown: MatchScoreBreakdown
    status: str
    entity_a_action: Optional[str] = None
    entity_b_action: Optional[str] = None
    identity_revealed_at: Optional[datetime] = None
    counterpart_profile: Optional[AnonymizedEntityProfile] = None
    counterpart_revealed: Optional[RevealedEntityProfile] = None


class MatchDiagnostics(BaseModel):
    """Why no matches were returned — helps demo and debugging."""

    profile_code: str
    intent: str
    patent_total: int = 0
    patents_completed: int = 0
    patents_failed: int = 0
    patents_pending: int = 0
    has_portfolio_embedding: bool = False
    eligible_counterparts: int = 0
    hints: List[str] = Field(default_factory=list)


class MatchListResponse(BaseModel):
    matches: List[MatchResponse]
    total: int
    deck: List[DiscoverDeckItem] = Field(default_factory=list)
    deck_total: int = 0
    deck_limit: int = 12
    deck_offset: int = 0
    deck_has_more: bool = False
    diagnostics: Optional[MatchDiagnostics] = None


class MatchActionRequest(BaseModel):
    entity_id: uuid.UUID
    action: str = Field(..., description="explore | pass")

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in {"explore", "pass"}:
            raise ValueError("action must be 'explore' or 'pass'")
        return v


class MatchDetailResponse(MatchResponse):
    """Detailed match view. Includes negotiation IDs when mutual."""

    negotiation_ids: List[uuid.UUID] = Field(default_factory=list)
