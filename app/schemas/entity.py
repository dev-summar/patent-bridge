import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_config


class EntityCreate(BaseModel):
    model_config = model_config = {"str_strip_whitespace": True}

    name: str = Field(..., min_length=2, max_length=255)
    contact_email: str = Field(..., description="Contact email address")
    org_type: str = Field(..., description="Corporate|University|Startup|ResearchLab|NGO")
    entity_type: str = Field(..., description="Public|GovtFunded|Private")
    domains: List[str] = Field(default_factory=list, description="Technology domains")
    intent: str = Field(..., description="sell|buy|license|collaborate")

    @field_validator("org_type")
    @classmethod
    def validate_org_type(cls, v: str) -> str:
        allowed = {"Corporate", "University", "Startup", "ResearchLab", "NGO"}
        if v not in allowed:
            raise ValueError(f"org_type must be one of {allowed}")
        return v

    @field_validator("entity_type")
    @classmethod
    def validate_entity_type(cls, v: str) -> str:
        allowed = {"Public", "GovtFunded", "Private"}
        if v not in allowed:
            raise ValueError(f"entity_type must be one of {allowed}")
        return v

    @field_validator("intent")
    @classmethod
    def validate_intent(cls, v: str) -> str:
        allowed = {"sell", "buy", "license", "collaborate"}
        if v not in allowed:
            raise ValueError(f"intent must be one of {allowed}")
        return v

    @field_validator("contact_email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address")
        return v.lower()


class EntityResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    profile_code: str
    name: str
    name_masked: str
    contact_email: str
    org_type: str
    entity_type: str
    domains: List[str]
    intent: str
    verified: bool
    portfolio_updated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class EntityPublicProfile(BaseModel):
    """Public profile — never exposes name or email."""

    model_config = {"from_attributes": True}

    profile_code: str
    org_type: str
    entity_type: str
    domains: List[str]
    intent: str
    verified: bool
    portfolio_size: int = 0


class EntityVerifyResponse(BaseModel):
    id: uuid.UUID
    profile_code: str
    verified: bool
    message: str
