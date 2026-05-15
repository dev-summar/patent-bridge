import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PatentIngestRequest(BaseModel):
    entity_id: uuid.UUID
    patent_no: str = Field(..., min_length=1, max_length=50)


class PatentIngestResponse(BaseModel):
    patent_id: uuid.UUID
    patent_no: str
    processing_status: str


class PatentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    patent_no: str
    entity_id: uuid.UUID
    title: str
    abstract: Optional[str] = None
    claims: List[Any] = Field(default_factory=list)
    description: Optional[str] = None
    inventors: List[str] = Field(default_factory=list)
    ipc_codes: List[str] = Field(default_factory=list)
    applicant_name: Optional[str] = None
    filing_date: Optional[date] = None
    grant_date: Optional[date] = None
    summary_short: Optional[str] = None
    summary_long: Optional[str] = None
    domain_l1: Optional[str] = None
    domain_l2: Optional[str] = None
    industry_tags: List[str] = Field(default_factory=list)
    trl_score: Optional[int] = None
    status: str
    processing_status: str
    processing_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PatentListResponse(BaseModel):
    patents: List[PatentResponse]
    total: int


class PatentReprocessResponse(BaseModel):
    patent_id: uuid.UUID
    processing_status: str
    message: str
