"""Authenticated routes for the logged-in organisation (steps 2–7)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_entity, get_db
from app.models.entity import Entity
from app.models.patent import Patent
from app.schemas.deal import DealListResponse
from app.schemas.entity import EntityPublicProfile, EntityResponse
from app.schemas.match import MatchListResponse
from app.schemas.patent import (
    PatentBulkIngestRequest,
    PatentBulkIngestResponse,
    PatentIngestRequest,
    PatentIngestResponse,
    PatentListResponse,
    PatentResponse,
    PatentReprocessResponse,
    Pi360SyncResponse,
    PatentBulkIngestResultItem,
)
from app.schemas.deal import DealCreate, DealResponse, LockDealCreate, QuoteCreate, QuoteResponse
from app.schemas.match import MatchActionRequest, MatchDetailResponse, MatchResponse

router = APIRouter(prefix="/me", tags=["My organisation"])


class MyPatentIngest(BaseModel):
    patent_no: str = Field(..., min_length=1, max_length=50)


@router.get("", response_model=EntityResponse)
async def my_profile(current: Annotated[Entity, Depends(get_current_entity)]) -> EntityResponse:
    return EntityResponse.model_validate(current)


@router.get("/profile", response_model=EntityPublicProfile)
async def my_public_profile(
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EntityPublicProfile:
    from app.api.v1.entities import get_entity_profile

    return await get_entity_profile(current.id, db)


@router.post("/patents/ingest", response_model=PatentIngestResponse, status_code=status.HTTP_201_CREATED)
async def my_ingest_patent(
    payload: MyPatentIngest,
    background_tasks: BackgroundTasks,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentIngestResponse:
    """Step 2–3: Add patent number -> fetch IPTO (stub) -> schedule AI (step 4)."""
    from app.api.v1.patents import ingest_patent

    return await ingest_patent(
        PatentIngestRequest(entity_id=current.id, patent_no=payload.patent_no),
        background_tasks,
        db,
    )


@router.post(
    "/patents/bulk-ingest",
    response_model=PatentBulkIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def my_bulk_ingest_patents(
    payload: PatentBulkIngestRequest,
    background_tasks: BackgroundTasks,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentBulkIngestResponse:
    """
    Load patents from your university catalogue (patent_no, title, abstract).

    Use when you already have title/abstract from your university API (no IPTO fetch).
    Max 200 per request; call again for larger catalogues (~80 patents).
    """
    from app.api.v1.patents import _bulk_ingest

    return await _bulk_ingest(current.id, payload, background_tasks, db)


@router.post(
    "/patents/sync-pi360",
    response_model=Pi360SyncResponse,
    status_code=status.HTTP_201_CREATED,
)
async def my_sync_pi360_patents(
    background_tasks: BackgroundTasks,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Pi360SyncResponse:
    """
    Pull all patents from MIET PI-360 (pi360.net) into this organisation.

    Maps title, abstract, inventors, and patent number; queues AI processing per patent.
    """
    from app.services.pi360_sync import sync_pi360_patents

    if current.org_type != "University":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PI-360 sync is intended for university (seller) accounts.",
        )

    try:
        summary = await sync_pi360_patents(db, current.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"PI-360 fetch failed: {exc}",
        ) from exc

    created_patent_ids = summary.get("created_patent_ids", [])
    if created_patent_ids:
        from app.workers.tasks import process_patent_ai

        for patent_id in created_patent_ids:
            background_tasks.add_task(process_patent_ai, str(patent_id))

    return Pi360SyncResponse(
        total_fetched=summary["total_fetched"],
        created=summary["created"],
        skipped=summary["skipped"],
        failed=summary["failed"],
        results=[
            PatentBulkIngestResultItem(
                patent_no=r["patent_no"],
                patent_id=(
                    uuid.UUID(r["patent_id"])
                    if r.get("patent_id")
                    else None
                ),
                status=r["status"],
                message=r.get("message"),
            )
            for r in summary["results"]
        ],
    )


@router.get("/patents", response_model=PatentListResponse)
async def my_list_patents(
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentListResponse:
    from app.api.v1.patents import list_entity_patents

    return await list_entity_patents(current.id, db)


@router.get("/patents/{patent_id}", response_model=PatentResponse)
async def my_get_patent(
    patent_id: uuid.UUID,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentResponse:
    stmt = select(Patent).where(Patent.id == patent_id, Patent.entity_id == current.id)
    result = await db.execute(stmt)
    patent = result.scalar_one_or_none()
    if not patent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patent not found.")
    return patent


@router.post("/patents/{patent_id}/reprocess", response_model=PatentReprocessResponse)
async def my_reprocess_patent(
    patent_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatentReprocessResponse:
    stmt = select(Patent).where(Patent.id == patent_id, Patent.entity_id == current.id)
    result = await db.execute(stmt)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patent not found.")
    from app.api.v1.patents import reprocess_patent

    return await reprocess_patent(patent_id, background_tasks, db)


@router.post("/patents/reclassify-domains", status_code=status.HTTP_200_OK)
async def reclassify_my_patent_domains(
    background_tasks: BackgroundTasks,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Classify technology domains from title, abstract, and AI summary.

    Required for PI-360 imports (no IPC codes). Run once after bulk sync, then refresh Discover.
    """
    from app.services.patent_reclassify import reclassify_entity_domains

    summary = await reclassify_entity_domains(db, current.id, only_missing=True)
    await db.commit()
    if summary.get("domains_updated"):
        from app.workers.tasks import update_portfolio_embedding

        background_tasks.add_task(update_portfolio_embedding, str(current.id))
    return {
        **summary,
        "message": (
            f"Updated domains on {summary['domains_updated']} of "
            f"{summary['patents_checked']} patents. Refresh Discover deck."
        ),
    }


@router.post("/matches/reset-actions", status_code=status.HTTP_200_OK)
async def reset_my_match_actions(
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Clear your Pass actions so Discover can show domain cards again.

    Use after an accidental pass locked the whole organisation match.
    """
    from app.models.match import Match

    stmt = select(Match).where(
        (Match.entity_a == current.id) | (Match.entity_b == current.id)
    )
    result = await db.execute(stmt)
    reset = 0
    for match in result.scalars().all():
        if current.id == match.entity_a and match.entity_a_action == "pass":
            match.entity_a_action = None
            match.status = "pending"
            reset += 1
        elif current.id == match.entity_b and match.entity_b_action == "pass":
            match.entity_b_action = None
            match.status = "pending"
            reset += 1
    await db.commit()
    return {"reset": reset, "message": f"Cleared pass on {reset} match(es). Refresh Discover."}


@router.get("/matches", response_model=MatchListResponse)
async def my_matches(
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
    deck_limit: Annotated[int, Query(ge=1, le=24)] = 12,
    deck_offset: Annotated[int, Query(ge=0)] = 0,
) -> MatchListResponse:
    """Step 5: Auto-match ranked list for your portfolio."""
    from app.api.v1.matches import get_entity_matches

    return await get_entity_matches(
        current.id,
        db,
        deck_limit=deck_limit,
        deck_offset=deck_offset,
    )


@router.post("/matches/{match_id}/action", response_model=MatchResponse)
async def my_match_action(
    match_id: uuid.UUID,
    payload: MatchActionRequest,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MatchResponse:
    """Step 5–6: Explore or Pass; mutual Explore starts negotiation."""
    if payload.entity_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Action must be for your own organisation.",
        )
    from app.api.v1.matches import perform_match_action

    return await perform_match_action(match_id, payload, db)


@router.get("/matches/{match_id}", response_model=MatchDetailResponse)
async def my_match_detail(
    match_id: uuid.UUID,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MatchDetailResponse:
    from app.api.v1.matches import get_match_detail

    return await get_match_detail(match_id, current.id, db)


@router.post("/matches/{match_id}/quote", response_model=QuoteResponse)
async def my_send_quote(
    match_id: uuid.UUID,
    payload: QuoteCreate,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QuoteResponse:
    from app.api.v1.deals import send_quote

    return await send_quote(match_id, payload, db, current)


@router.post("/matches/{match_id}/lock-deal", response_model=DealResponse)
async def my_lock_deal(
    match_id: uuid.UUID,
    payload: LockDealCreate,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DealResponse:
    from app.api.v1.deals import lock_deal

    return await lock_deal(match_id, payload, db, current)


@router.get("/deals", response_model=DealListResponse)
async def my_deals(
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DealListResponse:
    """Step 7: Deals your organisation participated in."""
    from app.api.v1.deals import list_entity_deals

    return await list_entity_deals(current.id, db)


@router.post("/deals", response_model=DealResponse, status_code=status.HTTP_201_CREATED)
async def my_record_deal(
    payload: DealCreate,
    current: Annotated[Entity, Depends(get_current_entity)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DealResponse:
    """Step 7: Record concluded deal."""
    from app.api.v1.deals import record_deal

    return await record_deal(payload, db, current)
