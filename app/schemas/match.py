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


class MatchListResponse(BaseModel):
    matches: List[MatchResponse]
    total: int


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
