from typing import List

from pydantic import BaseModel, Field, field_validator

from app.schemas.entity import EntityResponse


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    contact_email: str
    password: str = Field(..., min_length=8, max_length=72)
    org_type: str
    entity_type: str
    domains: List[str] = Field(default_factory=list)
    intent: str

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
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address")
        return v


class LoginRequest(BaseModel):
    contact_email: str
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("contact_email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    entity: EntityResponse
