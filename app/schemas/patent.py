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


class PatentDirectItem(BaseModel):
    """One patent from your university catalogue API (title + abstract)."""

    patent_no: str = Field(..., min_length=1, max_length=50)
    title: str = Field(..., min_length=2, max_length=2000)
    abstract: Optional[str] = Field(None, max_length=20000)
    domain_l1: Optional[str] = Field(
        None,
        max_length=100,
        description="Optional technology domain from your catalogue (AI refines after ingest)",
    )
    domain_l2: Optional[str] = Field(None, max_length=100)
    ipc_codes: List[str] = Field(default_factory=list)
    inventors: List[str] = Field(default_factory=list)
    applicant_name: Optional[str] = None


class PatentBulkIngestRequest(BaseModel):
    patents: List[PatentDirectItem] = Field(..., min_length=1, max_length=200)


class PatentBulkIngestResultItem(BaseModel):
    patent_no: str
    patent_id: Optional[uuid.UUID] = None
    status: str  # created | skipped_duplicate | error
    message: Optional[str] = None


class PatentBulkIngestResponse(BaseModel):
    created: int
    skipped: int
    failed: int
    results: List[PatentBulkIngestResultItem]


class Pi360SyncResponse(BaseModel):
    source: str = "pi360"
    total_fetched: int = 0
    created: int
    skipped: int
    failed: int
    results: List[PatentBulkIngestResultItem] = Field(default_factory=list)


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


class DomainCountItem(BaseModel):
    domain: str
    patent_count: int


class PortfolioDomainSummary(BaseModel):
    total_patents: int = 0
    classified_patents: int = 0
    pending_classification: int = 0
    distinct_domains: int = 0
    breakdown: List[DomainCountItem] = Field(default_factory=list)
    summary_domains: List[str] = Field(default_factory=list)


class PatentListResponse(BaseModel):
    patents: List[PatentResponse]
    total: int
    domain_summary: Optional[PortfolioDomainSummary] = None


class PatentReprocessResponse(BaseModel):
    patent_id: uuid.UUID
    processing_status: str
    message: str
