"""Expand entity-level matches into domain-focused discover cards for swipe UI."""

from __future__ import annotations

import uuid
from collections import Counter
from typing import List, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entity import Entity
from app.models.match import Match
from app.models.patent import Patent
from app.schemas.match import (
    AnonymizedEntityProfile,
    DiscoverDeckItem,
    MatchResponse,
    RevealedEntityProfile,
)
from app.services.portfolio_domains import (
    fetch_patent_domain_sets,
    patent_domain_overlap_score,
)

BUYER_DOMAIN_ALIASES: dict[str, set[str]] = {
    "ai": {"Software/IT", "Electronics", "Biotech"},
    "artificial intelligence": {"Software/IT"},
    "machine learning": {"Software/IT"},
    "ml": {"Software/IT"},
    "software": {"Software/IT"},
    "it": {"Software/IT"},
    "tech": {"Software/IT", "Electronics"},
    "pharma": {"Pharma", "Biotech"},
    "biotech": {"Biotech", "Pharma"},
    "healthcare": {"Pharma", "Biotech", "Electronics"},
    "energy": {"Clean Energy", "Electronics"},
    "iot": {"Electronics", "Software/IT"},
    "robotics": {"Electronics", "Software/IT", "Manufacturing"},
}

MAX_DOMAIN_CARDS_PER_MATCH = 8
L2_SPLIT_THRESHOLD = 8


def expand_buyer_interest_domains(tags: List[str]) -> Set[str]:
    out: Set[str] = set()
    for raw in tags or []:
        key = (raw or "").strip()
        if not key:
            continue
        out.add(key)
        alias = BUYER_DOMAIN_ALIASES.get(key.lower())
        if alias:
            out.update(alias)
    return out


def domain_matches_buyer_interest(patent_domain: str, buyer_interest: Set[str]) -> bool:
    if not buyer_interest:
        return True
    if patent_domain in buyer_interest:
        return True
    pd = patent_domain.lower()
    for tag in buyer_interest:
        tl = tag.lower()
        if tl in pd or pd in tl:
            return True
        if tl in BUYER_DOMAIN_ALIASES and patent_domain in BUYER_DOMAIN_ALIASES[tl]:
            return True
    return False


def entity_passed_match(match: Match, requester_id: uuid.UUID) -> bool:
    if match.status in ("passed", "closed"):
        return True
    if requester_id == match.entity_a:
        return match.entity_a_action == "pass"
    if requester_id == match.entity_b:
        return match.entity_b_action == "pass"
    return False


async def fetch_l1_counts(db: AsyncSession, entity_id: uuid.UUID) -> Counter[str]:
    stmt = (
        select(Patent.domain_l1, func.count())
        .where(Patent.entity_id == entity_id)
        .where(Patent.domain_l1.isnot(None))
        .where(Patent.status == "active")
        .group_by(Patent.domain_l1)
    )
    rows = (await db.execute(stmt)).all()
    return Counter({str(d).strip(): int(c) for d, c in rows if d and str(d).strip()})


async def fetch_l2_counts(
    db: AsyncSession, entity_id: uuid.UUID, domain_l1: str
) -> Counter[str]:
    stmt = (
        select(Patent.domain_l2, func.count())
        .where(Patent.entity_id == entity_id)
        .where(Patent.domain_l1 == domain_l1)
        .where(Patent.domain_l2.isnot(None))
        .where(Patent.status == "active")
        .group_by(Patent.domain_l2)
    )
    rows = (await db.execute(stmt)).all()
    return Counter({str(d).strip(): int(c) for d, c in rows if d and str(d).strip()})


async def build_domain_slices(
    db: AsyncSession,
    entity_id: uuid.UUID,
    buyer_interest: Set[str],
) -> List[Tuple[str, str, int]]:
    """
    Return (display_title, focus_domain_key, patent_count).
    Splits large single-domain portfolios by domain_l2.
    """
    l1_counts = await fetch_l1_counts(db, entity_id)
    if not l1_counts:
        return []

    slices: List[Tuple[str, str, int]] = []

    for l1, l1_count in l1_counts.most_common():
        if not domain_matches_buyer_interest(l1, buyer_interest):
            continue

        if l1_count >= L2_SPLIT_THRESHOLD:
            l2_counts = await fetch_l2_counts(db, entity_id, l1)
            if len(l2_counts) > 1:
                for l2, l2_count in l2_counts.most_common(MAX_DOMAIN_CARDS_PER_MATCH):
                    title = f"{l1} · {l2}"
                    key = f"{l1}|{l2}"
                    slices.append((title, key, l2_count))
                continue

        slices.append((l1, l1, l1_count))

    if not slices and l1_counts:
        for l1, count in l1_counts.most_common(MAX_DOMAIN_CARDS_PER_MATCH):
            slices.append((l1, l1, count))

    return slices[:MAX_DOMAIN_CARDS_PER_MATCH]


def _profile_for_slice(
    base_profile: AnonymizedEntityProfile | RevealedEntityProfile | None,
    *,
    display_title: str,
    patent_count: int,
    is_revealed: bool,
) -> AnonymizedEntityProfile | RevealedEntityProfile | None:
    if base_profile is None:
        return None
    data = base_profile.model_dump()
    data["primary_domains"] = [display_title]
    data["extra_domain_count"] = 0
    data["domains"] = [display_title]
    data["portfolio_size"] = patent_count
    if is_revealed:
        return RevealedEntityProfile(**data)
    return AnonymizedEntityProfile(**data)


async def build_discover_deck(
    db: AsyncSession,
    requesting_entity: Entity,
    pairs: List[Tuple[MatchResponse, Entity, Match]],
) -> List[DiscoverDeckItem]:
    buyer_patent_domains = await fetch_patent_domain_sets(db, [requesting_entity.id])
    buyer_tags = [d for d in (requesting_entity.domains or []) if d]
    buyer_tags.extend(buyer_patent_domains.get(requesting_entity.id, set()))
    buyer_interest = expand_buyer_interest_domains(buyer_tags)

    deck: List[DiscoverDeckItem] = []

    for match_resp, cp_entity, match_orm in pairs:
        if entity_passed_match(match_orm, requesting_entity.id):
            continue

        slices = await build_domain_slices(db, cp_entity.id, buyer_interest)
        if not slices:
            continue

        is_revealed = match_resp.counterpart_revealed is not None
        domain_counts = await fetch_l1_counts(db, cp_entity.id)

        for display_title, domain_key, count in slices:
            slice_score = _slice_score(
                match_resp.score, display_title, buyer_interest, domain_counts
            )
            deck.append(
                DiscoverDeckItem(
                    deck_key=f"{match_resp.id}:{domain_key}",
                    match_id=match_resp.id,
                    focus_domain=display_title,
                    focus_patent_count=count,
                    score=slice_score,
                    score_breakdown=match_resp.score_breakdown,
                    status=match_resp.status,
                    entity_a_action=match_resp.entity_a_action,
                    entity_b_action=match_resp.entity_b_action,
                    identity_revealed_at=match_resp.identity_revealed_at,
                    counterpart_profile=_profile_for_slice(
                        match_resp.counterpart_profile,
                        display_title=display_title,
                        patent_count=count,
                        is_revealed=False,
                    ),
                    counterpart_revealed=_profile_for_slice(
                        match_resp.counterpart_revealed,
                        display_title=display_title,
                        patent_count=count,
                        is_revealed=True,
                    )
                    if is_revealed
                    else None,
                )
            )

    deck.sort(key=lambda d: d.score, reverse=True)
    return deck


def _slice_score(
    base_score: float,
    domain_label: str,
    buyer_interest: Set[str],
    counterpart_counts: Counter[str],
) -> float:
    label_root = domain_label.split("·")[0].strip()
    if label_root in buyer_interest or domain_label in buyer_interest:
        return min(1.0, base_score + 0.04)
    overlap = patent_domain_overlap_score(buyer_interest, set(counterpart_counts.keys()))
    return min(1.0, base_score * 0.92 + overlap * 0.08)
