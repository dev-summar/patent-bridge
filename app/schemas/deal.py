import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class DealCreate(BaseModel):
    negotiation_id: uuid.UUID
    deal_type: str = Field(..., description="sale|license|joint_venture|collaboration")
    consideration_inr: Optional[Decimal] = Field(
        None, description="Deal value in Indian Rupees"
    )
    patent_ids: List[uuid.UUID] = Field(..., min_length=1)
    notes: Optional[str] = None

    @field_validator("deal_type")
    @classmethod
    def validate_deal_type(cls, v: str) -> str:
        allowed = {"sale", "license", "joint_venture", "collaboration"}
        if v not in allowed:
            raise ValueError(f"deal_type must be one of {allowed}")
        return v


class DealResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    negotiation_id: uuid.UUID
    deal_type: str
    consideration_inr: Optional[Decimal] = None
    patent_ids: List[uuid.UUID]
    closed_at: datetime
    recorded_by: Optional[uuid.UUID] = None
    notes: Optional[str] = None


class DealListResponse(BaseModel):
    deals: List[DealResponse]
    total: int


class QuoteCreate(BaseModel):
    amount_inr: Optional[Decimal] = Field(None, description="Quoted amount in Indian Rupees")
    message: str = Field(..., min_length=1, max_length=2000)


class QuoteResponse(BaseModel):
    id: uuid.UUID
    negotiation_id: uuid.UUID
    sender_entity_id: uuid.UUID
    amount_inr: Optional[Decimal] = None
    message: str
    created_at: datetime


class LockDealCreate(BaseModel):
    deal_type: str = Field("license", description="sale|license|joint_venture|collaboration")
    consideration_inr: Optional[Decimal] = Field(
        None, description="Final deal value in Indian Rupees"
    )
    notes: Optional[str] = None

    @field_validator("deal_type")
    @classmethod
    def validate_lock_deal_type(cls, v: str) -> str:
        allowed = {"sale", "license", "joint_venture", "collaboration"}
        if v not in allowed:
            raise ValueError(f"deal_type must be one of {allowed}")
        return v
