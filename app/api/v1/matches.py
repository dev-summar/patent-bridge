"""Match discovery, action, and detail endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entity import Entity
from app.models.match import Match, Negotiation
from app.models.patent import Patent
from app.schemas.match import (
    AnonymizedEntityProfile,
    MatchActionRequest,
    MatchDetailResponse,
    MatchListResponse,
    MatchResponse,
    MatchScoreBreakdown,
    RevealedEntityProfile,
)
from app.services import matching as matching_svc

router = APIRouter(tags=["Matches"])


def _build_anon_profile(entity: Entity, portfolio_size: int) -> AnonymizedEntityProfile:
    return AnonymizedEntityProfile(
        profile_code=entity.profile_code,
        org_type=entity.org_type,
        entity_type=entity.entity_type,
        domains=entity.domains,
        intent=entity.intent,
        verified=entity.verified,
        portfolio_size=portfolio_size,
    )


def _build_revealed_profile(entity: Entity, portfolio_size: int) -> RevealedEntityProfile:
    return RevealedEntityProfile(
        id=entity.id,
        profile_code=entity.profile_code,
        org_type=entity.org_type,
        entity_type=entity.entity_type,
        domains=entity.domains,
        intent=entity.intent,
        verified=entity.verified,
        portfolio_size=portfolio_size,
        name=entity.name,
        contact_email=entity.contact_email,
    )


async def _portfolio_size(db: AsyncSession, entity_id: uuid.UUID) -> int:
    stmt = (
        select(Patent)
        .where(Patent.entity_id == entity_id)
        .where(Patent.status.in_(["active", "in_negotiation"]))
    )
    result = await db.execute(stmt)
    return len(result.scalars().all())


async def _match_to_response(
    db: AsyncSession,
    match: Match,
    requesting_entity_id: uuid.UUID,
    counterpart_entity: Entity,
) -> MatchResponse:
    cp_size = await _portfolio_size(db, counterpart_entity.id)
    is_revealed = (
        match.status in ("mutual", "negotiating", "closed")
        and match.identity_revealed_at is not None
        and (match.entity_a == requesting_entity_id or match.entity_b == requesting_entity_id)
    )

    return MatchResponse(
        id=match.id,
        score=match.score,
        score_breakdown=MatchScoreBreakdown(
            total=match.score,
            semantic=match.semantic_score,
            domain_overlap=match.domain_overlap_score,
            intent=match.intent_score,
            trl=match.trl_score,
        ),
        status=match.status,
        entity_a_action=match.entity_a_action,
        entity_b_action=match.entity_b_action,
        identity_revealed_at=match.identity_revealed_at,
        cooling_until=match.cooling_until,
        created_at=match.created_at,
        updated_at=match.updated_at,
        counterpart_profile=_build_anon_profile(counterpart_entity, cp_size) if not is_revealed else None,
        counterpart_revealed=_build_revealed_profile(counterpart_entity, cp_size) if is_revealed else None,
    )


@router.get("/entities/{entity_id}/matches", response_model=MatchListResponse)
async def get_entity_matches(
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MatchListResponse:
    """
    Return top-10 matches for the given entity.

    Runs the full matching algorithm (pgvector ANN + weighted scoring)
    and persists/updates match records.  Returns anonymised counterpart
    profiles with score breakdowns.
    """
    entity_stmt = select(Entity).where(Entity.id == entity_id)
    entity_result = await db.execute(entity_stmt)
    entity = entity_result.scalar_one_or_none()
    if not entity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

    scored = await matching_svc.find_matches(db, entity, top_k=10)

    responses: List[MatchResponse] = []
    for item in scored:
        counterpart: Entity = item["entity"]
        score_data = {
            "score": item["score"],
            "semantic_score": item["semantic_score"],
            "domain_overlap_score": item["domain_overlap_score"],
            "intent_score": item["intent_score"],
            "trl_score": item["trl_score"],
        }
        match = await matching_svc.upsert_match(db, entity_id, counterpart.id, score_data)
        resp = await _match_to_response(db, match, entity_id, counterpart)
        responses.append(resp)

    await db.commit()
    return MatchListResponse(matches=responses, total=len(responses))


@router.post("/matches/{match_id}/action", response_model=MatchResponse)
async def perform_match_action(
    match_id: uuid.UUID,
    payload: MatchActionRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MatchResponse:
    """
    Record an entity's action on a match (explore | pass).

    When both parties have actioned "explore", the match becomes "mutual",
    identity is revealed, and overlapping patents are locked into negotiation.
    A Negotiation record is created automatically.
    """
    stmt = select(Match).where(Match.id == match_id)
    result = await db.execute(stmt)
    match = result.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    entity_id = payload.entity_id
    if entity_id not in (match.entity_a, match.entity_b):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Entity is not a party to this match.",
        )

    if match.status in ("passed", "closed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot perform action on a match with status '{match.status}'.",
        )

    now = datetime.now(timezone.utc)
    is_a = entity_id == match.entity_a

    if payload.action == "pass":
        if is_a:
            match.entity_a_action = "pass"
        else:
            match.entity_b_action = "pass"
        match.status = "passed"
        match.updated_at = now

    elif payload.action == "explore":
        if is_a:
            match.entity_a_action = "explore"
        else:
            match.entity_b_action = "explore"
        match.updated_at = now

        # Check if both have now said explore
        if match.entity_a_action == "explore" and match.entity_b_action == "explore":
            match.status = "mutual"
            match.identity_revealed_at = now

            # Lock overlapping patents into negotiation
            overlapping_ids = await _lock_patents_for_negotiation(
                db, match.entity_a, match.entity_b
            )

            # Create negotiation record
            negotiation = Negotiation(
                match_id=match.id,
                status="active",
                patent_ids=overlapping_ids,
            )
            db.add(negotiation)
        else:
            if match.status == "pending":
                match.status = "exploring"

    await db.flush()

    # Determine counterpart
    counterpart_id = match.entity_b if is_a else match.entity_a
    cp_stmt = select(Entity).where(Entity.id == counterpart_id)
    cp_result = await db.execute(cp_stmt)
    counterpart = cp_result.scalar_one()

    return await _match_to_response(db, match, entity_id, counterpart)


async def _lock_patents_for_negotiation(
    db: AsyncSession,
    entity_a_id: uuid.UUID,
    entity_b_id: uuid.UUID,
) -> List[uuid.UUID]:
    """
    Find overlapping domain patents for both entities and set them to
    in_negotiation status.  Returns list of affected patent IDs.
    """
    # Fetch active patents from both entities
    stmt_a = (
        select(Patent)
        .where(Patent.entity_id == entity_a_id)
        .where(Patent.status == "active")
    )
    stmt_b = (
        select(Patent)
        .where(Patent.entity_id == entity_b_id)
        .where(Patent.status == "active")
    )
    res_a = await db.execute(stmt_a)
    res_b = await db.execute(stmt_b)
    patents_a = res_a.scalars().all()
    patents_b = res_b.scalars().all()

    # Find domain overlap
    domains_a = {p.domain_l1 for p in patents_a if p.domain_l1}
    domains_b = {p.domain_l1 for p in patents_b if p.domain_l1}
    shared_domains = domains_a & domains_b

    locked_ids: List[uuid.UUID] = []
    now = datetime.now(timezone.utc)

    for patent in patents_a + patents_b:
        if patent.domain_l1 in shared_domains:
            patent.status = "in_negotiation"
            patent.updated_at = now
            locked_ids.append(patent.id)

    await db.flush()
    return locked_ids


@router.get("/matches/{match_id}", response_model=MatchDetailResponse)
async def get_match_detail(
    match_id: uuid.UUID,
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MatchDetailResponse:
    """
    Get match details.

    If status is 'mutual' or 'negotiating' and requesting entity is a party,
    real identity details are returned along with negotiation IDs.
    """
    stmt = select(Match).where(Match.id == match_id)
    result = await db.execute(stmt)
    match = result.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    if entity_id not in (match.entity_a, match.entity_b):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Entity is not a party to this match.",
        )

    counterpart_id = match.entity_b if entity_id == match.entity_a else match.entity_a
    cp_stmt = select(Entity).where(Entity.id == counterpart_id)
    cp_result = await db.execute(cp_stmt)
    counterpart = cp_result.scalar_one()

    base = await _match_to_response(db, match, entity_id, counterpart)

    # Fetch negotiation IDs
    neg_stmt = select(Negotiation).where(Negotiation.match_id == match_id)
    neg_result = await db.execute(neg_stmt)
    neg_ids = [n.id for n in neg_result.scalars().all()]

    return MatchDetailResponse(
        **base.model_dump(),
        negotiation_ids=neg_ids,
    )
