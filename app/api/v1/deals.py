"""Deal recording and retrieval endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.deal import Deal
from app.models.match import Match, Negotiation
from app.models.patent import Patent
from app.schemas.deal import DealCreate, DealListResponse, DealResponse

router = APIRouter(tags=["Deals"])


@router.post("/deals", response_model=DealResponse, status_code=status.HTTP_201_CREATED)
async def record_deal(
    payload: DealCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    recorded_by: uuid.UUID | None = None,
) -> DealResponse:
    """
    Record a closed deal.

    Updates the status of all listed patents to 'sold' or 'licensed' based
    on deal_type.  Also marks the parent negotiation as concluded and
    the match as closed.
    """
    # Validate negotiation exists and is active
    neg_stmt = select(Negotiation).where(Negotiation.id == payload.negotiation_id)
    neg_result = await db.execute(neg_stmt)
    negotiation = neg_result.scalar_one_or_none()
    if not negotiation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Negotiation not found.",
        )
    if negotiation.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Negotiation is already '{negotiation.status}'.",
        )

    # Validate patent IDs belong to the negotiation parties
    match_stmt = select(Match).where(Match.id == negotiation.match_id)
    match_result = await db.execute(match_stmt)
    match = match_result.scalar_one()
    party_ids = {match.entity_a, match.entity_b}

    for pat_id in payload.patent_ids:
        pat_stmt = select(Patent).where(Patent.id == pat_id)
        pat_result = await db.execute(pat_stmt)
        patent = pat_result.scalar_one_or_none()
        if not patent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patent {pat_id} not found.",
            )
        if patent.entity_id not in party_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Patent {pat_id} does not belong to a party in this negotiation.",
            )

    # Determine new patent status from deal type
    new_patent_status = "sold" if payload.deal_type == "sale" else "licensed"
    now = datetime.now(timezone.utc)

    # Update patents
    for pat_id in payload.patent_ids:
        pat_stmt = select(Patent).where(Patent.id == pat_id)
        pat_result = await db.execute(pat_stmt)
        patent = pat_result.scalar_one()
        patent.status = new_patent_status
        patent.updated_at = now

    # Create deal record
    deal = Deal(
        negotiation_id=payload.negotiation_id,
        deal_type=payload.deal_type,
        consideration_inr=payload.consideration_inr,
        patent_ids=payload.patent_ids,
        closed_at=now,
        recorded_by=recorded_by,
        notes=payload.notes,
    )
    db.add(deal)

    # Conclude negotiation
    negotiation.status = "concluded"
    negotiation.concluded_at = now

    # Close match
    match.status = "closed"
    match.updated_at = now

    await db.flush()
    await db.refresh(deal)
    return deal


@router.get("/entities/{entity_id}/deals", response_model=DealListResponse)
async def list_entity_deals(
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DealListResponse:
    """List all deals in which the given entity participated."""
    # Find all matches where entity is a party
    match_stmt = select(Match).where(
        (Match.entity_a == entity_id) | (Match.entity_b == entity_id)
    )
    match_result = await db.execute(match_stmt)
    match_ids = [m.id for m in match_result.scalars().all()]

    if not match_ids:
        return DealListResponse(deals=[], total=0)

    # Find negotiations for those matches
    neg_stmt = select(Negotiation).where(Negotiation.match_id.in_(match_ids))
    neg_result = await db.execute(neg_stmt)
    neg_ids = [n.id for n in neg_result.scalars().all()]

    if not neg_ids:
        return DealListResponse(deals=[], total=0)

    # Fetch deals
    deal_stmt = (
        select(Deal)
        .where(Deal.negotiation_id.in_(neg_ids))
        .order_by(Deal.closed_at.desc())
    )
    deal_result = await db.execute(deal_stmt)
    deals: List[Deal] = deal_result.scalars().all()
    return DealListResponse(deals=deals, total=len(deals))
