"""Patent ingestion, retrieval, and reprocessing endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entity import Entity
from app.models.patent import Patent
from app.schemas.patent import (
    PatentIngestRequest,
    PatentIngestResponse,
    PatentListResponse,
    PatentReprocessResponse,
    PatentResponse,
)
from app.services import ipo_client

router = APIRouter(tags=["Patents"])


def _raw_to_patent_kwargs(entity_id: uuid.UUID, raw: Dict[str, Any]) -> Dict[str, Any]:
    """Convert raw IPO data dict to Patent model keyword arguments."""
    claims_raw = raw.get("claims", [])
    # Normalise claims to list of strings
    claims = [str(c) for c in claims_raw] if isinstance(claims_raw, list) else []

    return {
        "patent_no": raw["patent_no"],
        "entity_id": entity_id,
        "title": raw.get("title", ""),
        "abstract": raw.get("abstract"),
        "claims": claims,
        "description": raw.get("description"),
        "inventors": raw.get("inventors", []),
        "ipc_codes": raw.get("ipc_codes", []),
        "applicant_name": raw.get("applicant_name"),
        "filing_date": raw.get("filing_date"),
        "grant_date": raw.get("grant_date"),
        "raw_data": {k: str(v) for k, v in raw.items() if k not in ("filing_date", "grant_date")}
        | {
            "filing_date": str(raw.get("filing_date")),
            "grant_date": str(raw.get("grant_date")),
        },
        "processing_status": "queued",
        "status": "active",
    }


@router.post("/patents/ingest", response_model=PatentIngestResponse, status_code=status.HTTP_201_CREATED)
async def ingest_patent(
    payload: PatentIngestRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentIngestResponse:
    """
    Ingest a patent by patent number.

    Fetches data from the mock IPO client, persists the raw record,
    and queues the AI processing Celery task.
    """
    # Validate entity exists
    entity_stmt = select(Entity).where(Entity.id == payload.entity_id)
    entity_result = await db.execute(entity_stmt)
    entity = entity_result.scalar_one_or_none()
    if not entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {payload.entity_id} not found.",
        )

    # Check for duplicate
    dup_stmt = select(Patent).where(Patent.patent_no == payload.patent_no)
    dup_result = await db.execute(dup_stmt)
    existing = dup_result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Patent {payload.patent_no} is already registered (id={existing.id}).",
        )

    # Fetch from IPO
    raw = ipo_client.get_patent(payload.patent_no)

    kwargs = _raw_to_patent_kwargs(payload.entity_id, raw)
    patent = Patent(**kwargs)
    db.add(patent)
    await db.flush()
    await db.refresh(patent)

    # Queue Celery task (import here to avoid circular at module level)
    try:
        from app.workers.tasks import process_patent_ai
        process_patent_ai.delay(str(patent.id))
    except Exception:
        # Non-fatal: the patent is stored, processing can be re-queued
        pass

    return PatentIngestResponse(
        patent_id=patent.id,
        patent_no=patent.patent_no,
        processing_status=patent.processing_status,
    )


@router.get("/patents/{patent_id}", response_model=PatentResponse)
async def get_patent(
    patent_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentResponse:
    """Retrieve patent details by ID."""
    stmt = select(Patent).where(Patent.id == patent_id)
    result = await db.execute(stmt)
    patent = result.scalar_one_or_none()
    if not patent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patent not found.")
    return patent


@router.get("/entities/{entity_id}/patents", response_model=PatentListResponse)
async def list_entity_patents(
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentListResponse:
    """List all patents belonging to an entity."""
    entity_stmt = select(Entity).where(Entity.id == entity_id)
    entity_result = await db.execute(entity_stmt)
    if not entity_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

    stmt = select(Patent).where(Patent.entity_id == entity_id).order_by(Patent.created_at.desc())
    result = await db.execute(stmt)
    patents = result.scalars().all()
    return PatentListResponse(patents=list(patents), total=len(patents))


@router.post("/patents/{patent_id}/reprocess", response_model=PatentReprocessResponse)
async def reprocess_patent(
    patent_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentReprocessResponse:
    """Re-queue the AI pipeline for a patent (e.g. after a previous failure)."""
    stmt = select(Patent).where(Patent.id == patent_id)
    result = await db.execute(stmt)
    patent = result.scalar_one_or_none()
    if not patent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patent not found.")

    if patent.processing_status == "processing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Patent is already being processed.",
        )

    patent.processing_status = "queued"
    patent.processing_error = None
    patent.updated_at = datetime.now(timezone.utc)
    await db.flush()

    try:
        from app.workers.tasks import process_patent_ai
        process_patent_ai.delay(str(patent.id))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue reprocessing task: {exc}",
        )

    return PatentReprocessResponse(
        patent_id=patent.id,
        processing_status="queued",
        message="Patent successfully re-queued for AI processing.",
    )
