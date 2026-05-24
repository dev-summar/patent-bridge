"""Deal recording and retrieval endpoints."""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_entity, get_db
from app.models.deal import Deal
from app.models.entity import Entity
from app.models.match import Match, Message, Negotiation
from app.models.patent import Patent
from app.schemas.deal import (
    DealCreate,
    DealListResponse,
    DealResponse,
    LockDealCreate,
    QuoteCreate,
    QuoteResponse,
)
from app.utils.encryption import encrypt_message

router = APIRouter(tags=["Deals"])


async def _get_active_negotiation_for_match(
    db: AsyncSession, match_id: uuid.UUID, current: Entity
) -> tuple[Match, Negotiation]:
    match_stmt = select(Match).where(Match.id == match_id)
    match_result = await db.execute(match_stmt)
    match = match_result.scalar_one_or_none()
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Match not found.",
        )
    if current.id not in (match.entity_a, match.entity_b):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a party to this match.",
        )
    if match.status not in ("mutual", "negotiating"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deal actions are available only after mutual Explore.",
        )

    neg_stmt = (
        select(Negotiation)
        .where(Negotiation.match_id == match_id)
        .where(Negotiation.status == "active")
        .order_by(Negotiation.started_at.desc())
    )
    neg_result = await db.execute(neg_stmt)
    negotiation = neg_result.scalars().first()
    if not negotiation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active negotiation not found for this match.",
        )
    return match, negotiation


def _decimal_to_text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


@router.post("/matches/{match_id}/quote", response_model=QuoteResponse)
async def send_quote(
    match_id: uuid.UUID,
    payload: QuoteCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current: Annotated[Entity, Depends(get_current_entity)],
) -> QuoteResponse:
    """Send an encrypted quote/message inside an active negotiation."""
    match, negotiation = await _get_active_negotiation_for_match(db, match_id, current)
    body = {
        "type": "quote",
        "amount_inr": _decimal_to_text(payload.amount_inr),
        "message": payload.message,
    }
    msg = Message(
        negotiation_id=negotiation.id,
        sender_entity_id=current.id,
        content_encrypted=encrypt_message(json.dumps(body)),
    )
    db.add(msg)
    match.status = "negotiating"
    match.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(msg)
    return QuoteResponse(
        id=msg.id,
        negotiation_id=negotiation.id,
        sender_entity_id=current.id,
        amount_inr=payload.amount_inr,
        message=payload.message,
        created_at=msg.created_at,
    )


@router.post("/matches/{match_id}/lock-deal", response_model=DealResponse)
async def lock_deal(
    match_id: uuid.UUID,
    payload: LockDealCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current: Annotated[Entity, Depends(get_current_entity)],
) -> DealResponse:
    """Close the active negotiation using its locked patent IDs."""
    _, negotiation = await _get_active_negotiation_for_match(db, match_id, current)
    if not negotiation.patent_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No patents are locked in this negotiation.",
        )
    deal_payload = DealCreate(
        negotiation_id=negotiation.id,
        deal_type=payload.deal_type,
        consideration_inr=payload.consideration_inr,
        patent_ids=negotiation.patent_ids,
        notes=payload.notes,
    )
    return await record_deal(deal_payload, db, current)


@router.post("/deals", response_model=DealResponse, status_code=status.HTTP_201_CREATED)
async def record_deal(
    payload: DealCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current: Annotated[Entity, Depends(get_current_entity)],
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
        recorded_by=current.id,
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
