"""Patent ingestion, retrieval, and reprocessing endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Dict, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entity import Entity
from app.models.patent import Patent
from app.schemas.patent import (
    DomainCountItem,
    PatentBulkIngestRequest,
    PatentBulkIngestResponse,
    PatentBulkIngestResultItem,
    PatentIngestRequest,
    PatentIngestResponse,
    PatentListResponse,
    PatentReprocessResponse,
    PatentResponse,
    PortfolioDomainSummary,
)
from app.services.portfolio_domains import build_domain_summary
from app.services import patent_ingest as ingest_svc

router = APIRouter(tags=["Patents"])


@router.post("/patents/ingest", response_model=PatentIngestResponse, status_code=status.HTTP_201_CREATED)
async def ingest_patent(
    payload: PatentIngestRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentIngestResponse:
    """
    Ingest a patent by patent number (mock IPTO fetch), then process AI in-process.
    """
    entity_stmt = select(Entity).where(Entity.id == payload.entity_id)
    entity_result = await db.execute(entity_stmt)
    if not entity_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {payload.entity_id} not found.",
        )

    patent, created = await ingest_svc.ingest_from_ipo(db, payload.entity_id, payload.patent_no)
    if not created:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Patent {payload.patent_no} is already registered (id={patent.id}).",
        )

    await db.commit()
    from app.workers.tasks import process_patent_ai

    background_tasks.add_task(process_patent_ai, str(patent.id))
    return PatentIngestResponse(
        patent_id=patent.id,
        patent_no=patent.patent_no,
        processing_status=patent.processing_status,
    )


@router.post(
    "/entities/{entity_id}/patents/bulk-ingest",
    response_model=PatentBulkIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def bulk_ingest_patents(
    entity_id: uuid.UUID,
    payload: PatentBulkIngestRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentBulkIngestResponse:
    """
    Load many patents from your university API export (patent_no, title, abstract).

    Each new patent is scheduled for in-process AI summarise / classify / embed;
    portfolio vector updates when processing completes.
    """
    entity_stmt = select(Entity).where(Entity.id == entity_id)
    entity_result = await db.execute(entity_stmt)
    if not entity_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

    return await _bulk_ingest(entity_id, payload, background_tasks, db)


async def _bulk_ingest(
    entity_id: uuid.UUID,
    payload: PatentBulkIngestRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession,
) -> PatentBulkIngestResponse:
    results: List[PatentBulkIngestResultItem] = []
    process_ids: List[uuid.UUID] = []
    created = skipped = failed = 0

    for item in payload.patents:
        try:
            patent, was_created = await ingest_svc.ingest_from_direct(
                db,
                entity_id,
                item.patent_no,
                item.title,
                item.abstract,
                domain_l1=item.domain_l1,
                domain_l2=item.domain_l2,
                ipc_codes=item.ipc_codes,
                inventors=item.inventors,
                applicant_name=item.applicant_name,
            )
            if was_created:
                created += 1
                process_ids.append(patent.id)
                results.append(
                    PatentBulkIngestResultItem(
                        patent_no=item.patent_no,
                        patent_id=patent.id,
                        status="created",
                    )
                )
            else:
                skipped += 1
                results.append(
                    PatentBulkIngestResultItem(
                        patent_no=item.patent_no,
                        patent_id=patent.id,
                        status="skipped_duplicate",
                        message="Patent number already exists in PatentBridge.",
                    )
                )
        except Exception as exc:
            failed += 1
            results.append(
                PatentBulkIngestResultItem(
                    patent_no=item.patent_no,
                    status="error",
                    message=str(exc),
                )
            )

    await db.commit()
    if process_ids:
        from app.workers.tasks import process_patent_ai

        for patent_id in process_ids:
            background_tasks.add_task(process_patent_ai, str(patent_id))
    return PatentBulkIngestResponse(
        created=created,
        skipped=skipped,
        failed=failed,
        results=results,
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
    patents = list(result.scalars().all())
    summary_raw = await build_domain_summary(db, entity_id)
    domain_summary = PortfolioDomainSummary(
        total_patents=summary_raw["total_patents"],
        classified_patents=summary_raw["classified_patents"],
        pending_classification=summary_raw["pending_classification"],
        distinct_domains=summary_raw["distinct_domains"],
        breakdown=[
            DomainCountItem(domain=r["domain"], patent_count=r["patent_count"])
            for r in summary_raw["breakdown"]
        ],
        summary_domains=summary_raw["summary_domains"],
    )
    return PatentListResponse(
        patents=patents, total=len(patents), domain_summary=domain_summary
    )


@router.post("/patents/{patent_id}/reprocess", response_model=PatentReprocessResponse)
async def reprocess_patent(
    patent_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentReprocessResponse:
    """Re-run the AI pipeline for a patent (e.g. after a previous failure)."""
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
    await db.commit()

    from app.workers.tasks import process_patent_ai

    background_tasks.add_task(process_patent_ai, str(patent.id))

    return PatentReprocessResponse(
        patent_id=patent.id,
        processing_status="queued",
        message="Patent successfully scheduled for AI processing.",
    )
