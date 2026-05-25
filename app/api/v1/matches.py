"""Match discovery, action, and detail endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entity import Entity
from app.models.match import Match, Negotiation
from app.models.patent import Patent
from app.schemas.match import (
    AnonymizedEntityProfile,
    MatchActionRequest,
    MatchDetailResponse,
    MatchDiagnostics,
    MatchListResponse,
    MatchResponse,
    MatchScoreBreakdown,
    RevealedEntityProfile,
)
from app.services import matching as matching_svc
from app.services.discover_deck import build_discover_deck, expand_buyer_interest_domains
from app.services.matching import COMPLEMENTARY_INTENTS
from app.services.portfolio_domains import primary_domains_for_profile

router = APIRouter(tags=["Matches"])


def _build_anon_profile(entity: Entity, portfolio_size: int) -> AnonymizedEntityProfile:
    primary, extra = primary_domains_for_profile(entity.domains or [])
    return AnonymizedEntityProfile(
        profile_code=entity.profile_code,
        org_type=entity.org_type,
        entity_type=entity.entity_type,
        domains=entity.domains,
        primary_domains=primary,
        extra_domain_count=extra,
        intent=entity.intent,
        verified=entity.verified,
        portfolio_size=portfolio_size,
    )


def _build_revealed_profile(entity: Entity, portfolio_size: int) -> RevealedEntityProfile:
    primary, extra = primary_domains_for_profile(entity.domains or [])
    return RevealedEntityProfile(
        id=entity.id,
        profile_code=entity.profile_code,
        org_type=entity.org_type,
        entity_type=entity.entity_type,
        domains=entity.domains,
        primary_domains=primary,
        extra_domain_count=extra,
        intent=entity.intent,
        verified=entity.verified,
        portfolio_size=portfolio_size,
        name=entity.name,
        contact_email=entity.contact_email,
    )


async def _build_match_diagnostics(
    db: AsyncSession, entity: Entity
) -> MatchDiagnostics:
    """Explain why matching may return zero results."""
    p_stmt = select(Patent).where(Patent.entity_id == entity.id)
    p_result = await db.execute(p_stmt)
    patents = list(p_result.scalars().all())

    completed = [p for p in patents if p.processing_status == "completed"]
    failed = [p for p in patents if p.processing_status == "failed"]
    pending = [
        p
        for p in patents
        if p.processing_status not in ("completed", "failed")
    ]

    complementary = COMPLEMENTARY_INTENTS.get(entity.intent, set())
    eligible = 0
    if complementary:
        all_entities = await db.execute(select(Entity).where(Entity.id != entity.id))
        for other in all_entities.scalars().all():
            if other.intent in complementary:
                eligible += 1

    hints: List[str] = []
    if not patents:
        if entity.intent in ("buy", "license") and entity.domains:
            hints.append(
                "This buyer has no patents, so matching is using profile focus domains."
            )
        else:
            hints.append(
                "This entity has no patents. Add focus domains on the account, or ingest patents for portfolio matching."
            )
    elif not completed:
        hints.append(
            f"Wait for AI processing ({len(pending)} pending, {len(failed)} failed). "
            "Processing now runs inside the API process; check API logs if this stays pending."
        )
    elif entity.portfolio_embedding is None:
        hints.append(
            "Portfolio vector is missing. Discover can still use domain/profile matching, but AI vector matching will improve results."
        )
    elif eligible == 0:
        hints.append(
            f"No other entities with intent in {sorted(complementary)} and a ready portfolio. "
            "Register a seller (sell) + buyer (buy) pair and complete AI on both."
        )
    else:
        hints.append(
            f"{eligible} eligible counterpart(s) exist — matching uses patent-level domains "
            "(large university portfolios are OK). Refresh Discover."
        )

    if entity.intent == "license":
        hints.append(
            "Tip: for clearest demos, use a university with intent sell vs pharma with intent buy."
        )

    return MatchDiagnostics(
        profile_code=entity.profile_code,
        intent=entity.intent,
        patent_total=len(patents),
        patents_completed=len(completed),
        patents_failed=len(failed),
        patents_pending=len(pending),
        has_portfolio_embedding=entity.portfolio_embedding is not None,
        eligible_counterparts=eligible,
        hints=hints,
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
    await db.refresh(match)
    await db.refresh(counterpart_entity)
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
    deck_limit: Annotated[int, Query(ge=1, le=24)] = 12,
    deck_offset: Annotated[int, Query(ge=0)] = 0,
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
    pairs: List[tuple] = []
    seen_match_ids: set[uuid.UUID] = set()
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
        pairs.append((resp, counterpart, match))
        seen_match_ids.add(match.id)

    # Include existing inbound/outbound interest even when the counterpart has no
    # portfolio embedding (for example, a startup buyer with no patents).
    existing_stmt = (
        select(Match)
        .where(or_(Match.entity_a == entity_id, Match.entity_b == entity_id))
        .where(Match.status.in_(["exploring", "mutual", "negotiating"]))
        .order_by(Match.updated_at.desc())
    )
    existing_result = await db.execute(existing_stmt)
    for match in existing_result.scalars().all():
        if match.id in seen_match_ids:
            continue
        counterpart_id = match.entity_b if match.entity_a == entity_id else match.entity_a
        cp_stmt = select(Entity).where(Entity.id == counterpart_id)
        cp_result = await db.execute(cp_stmt)
        counterpart = cp_result.scalar_one_or_none()
        if counterpart is None:
            continue
        resp = await _match_to_response(db, match, entity_id, counterpart)
        responses.append(resp)
        pairs.append((resp, counterpart, match))
        seen_match_ids.add(match.id)

    diagnostics = None
    if not responses:
        diagnostics = await _build_match_diagnostics(db, entity)

    # Build deck before commit — expired ORM rows trigger MissingGreenlet on lazy loads.
    deck, deck_total = (
        await build_discover_deck(
            db,
            entity,
            pairs,
            limit=deck_limit,
            offset=deck_offset,
        )
        if pairs
        else ([], 0)
    )

    await db.commit()

    return MatchListResponse(
        matches=responses,
        total=len(responses),
        deck=deck,
        deck_total=deck_total,
        deck_limit=deck_limit,
        deck_offset=deck_offset,
        deck_has_more=deck_offset + len(deck) < deck_total,
        diagnostics=diagnostics,
    )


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
    # Fetch only ids/domains. Loading whole patent rows made mutual-like slow for
    # large university portfolios.
    stmt_a = (
        select(Patent.id, Patent.domain_l1)
        .where(Patent.entity_id == entity_a_id)
        .where(Patent.status == "active")
    )
    stmt_b = (
        select(Patent.id, Patent.domain_l1)
        .where(Patent.entity_id == entity_b_id)
        .where(Patent.status == "active")
    )
    res_a = await db.execute(stmt_a)
    res_b = await db.execute(stmt_b)
    patents_a = res_a.all()
    patents_b = res_b.all()

    # Find domain overlap
    domains_a = {domain for _, domain in patents_a if domain}
    domains_b = {domain for _, domain in patents_b if domain}
    shared_domains = domains_a & domains_b

    if not shared_domains:
        ent_stmt = select(Entity).where(Entity.id.in_([entity_a_id, entity_b_id]))
        ent_result = await db.execute(ent_stmt)
        entities = {e.id: e for e in ent_result.scalars().all()}
        interest_a = expand_buyer_interest_domains(entities.get(entity_a_id).domains or [])
        interest_b = expand_buyer_interest_domains(entities.get(entity_b_id).domains or [])
        shared_domains = (domains_a & interest_b) | (domains_b & interest_a)

    locked_ids = [
        patent_id
        for patent_id, domain in [*patents_a, *patents_b]
        if domain in shared_domains
    ]
    now = datetime.now(timezone.utc)

    if locked_ids:
        await db.execute(
            update(Patent)
            .where(Patent.id.in_(locked_ids))
            .values(status="in_negotiation", updated_at=now)
        )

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
