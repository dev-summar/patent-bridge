"""Matching algorithm using pgvector cosine similarity + domain/intent/TRL scoring.

match_score = (
    0.40 * cosine_similarity(portfolio_embedding_A, portfolio_embedding_B)
    + 0.35 * domain_overlap_jaccard(domain_tags_A, domain_tags_B)
    + 0.15 * intent_alignment_score(A.intent, B.intent)
    + 0.10 * trl_compatibility(A.patents, B.patents)
)
"""

import logging
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entity import Entity
from app.models.match import Match
from app.models.patent import Patent
from app.services.portfolio_domains import (
    fetch_patent_domain_sets,
    patent_domain_overlap_score,
)

logger = logging.getLogger(__name__)

# Intent alignment matrix
INTENT_ALIGNMENT: Dict[Tuple[str, str], float] = {
    ("sell", "buy"): 1.0,
    ("buy", "sell"): 1.0,
    ("sell", "license"): 0.7,
    ("license", "sell"): 0.7,
    ("license", "buy"): 0.5,
    ("buy", "license"): 0.5,
    ("collaborate", "collaborate"): 1.0,
}

COMPLEMENTARY_INTENTS = {
    "sell": {"buy", "license"},
    "buy": {"sell", "license"},
    "license": {"sell", "buy"},
    "collaborate": {"collaborate"},
}


def intent_alignment_score(intent_a: str, intent_b: str) -> float:
    return INTENT_ALIGNMENT.get((intent_a, intent_b), 0.2)


def domain_overlap_jaccard(domains_a: List[str], domains_b: List[str]) -> float:
    if not domains_a or not domains_b:
        return 0.0
    set_a = set(domains_a)
    set_b = set(domains_b)
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def _clean_domains(domains: List[str]) -> set[str]:
    return {str(d).strip() for d in domains or [] if d and str(d).strip()}


def trl_compatibility_score(
    avg_trl_a: Optional[float], avg_trl_b: Optional[float]
) -> float:
    """
    Entities with complementary TRL levels (one high, one lower seeking
    mature tech) score well.  Entities with very similar TRL levels also
    score well (peer collaboration).
    """
    if avg_trl_a is None or avg_trl_b is None:
        return 0.5  # Neutral when TRL data not available
    diff = abs(avg_trl_a - avg_trl_b)
    # 0 diff → peer match (good), large diff → complementary (also acceptable)
    # We score high for both extremes, penalise moderate mismatch
    if diff <= 1:
        return 1.0
    elif diff <= 2:
        return 0.8
    elif diff <= 4:
        return 0.6
    else:
        return 0.4


async def _has_all_patents_locked(
    db: AsyncSession, entity_id: uuid.UUID
) -> bool:
    """Return True if all this entity's patents are in_negotiation or locked."""
    stmt = select(Patent).where(Patent.entity_id == entity_id)
    result = await db.execute(stmt)
    patents = result.scalars().all()
    if not patents:
        return False
    return all(p.status in ("in_negotiation", "locked", "sold", "licensed") for p in patents)


async def _get_avg_trl(
    db: AsyncSession, entity_id: uuid.UUID
) -> Optional[float]:
    stmt = (
        select(func.avg(Patent.trl_score))
        .where(Patent.entity_id == entity_id)
        .where(Patent.status == "active")
        .where(Patent.trl_score.is_not(None))
    )
    result = await db.execute(stmt)
    return result.scalar()


async def find_matches(
    db: AsyncSession,
    entity: Entity,
    top_k: int = 10,
) -> List[Dict[str, Any]]:
    """
    Compute top-k matches for *entity* using the weighted scoring formula.

    Steps:
    1. ANN search via pgvector <=> operator to find semantically close entities.
    2. For each candidate, compute the weighted composite score.
    3. Filter by intent complementarity and patent availability.
    4. Return top_k results with score breakdown.
    """
    complementary = COMPLEMENTARY_INTENTS.get(entity.intent, set())
    if not complementary:
        return []

    # Step 1: prefer ANN search when the requester has an embedding. Buyers with
    # no patents can still match from PostgreSQL domains/profile below.
    if entity.portfolio_embedding is not None:
        embedding_str = "[" + ",".join(str(x) for x in entity.portfolio_embedding) + "]"
        ann_stmt = text(
            """
            SELECT
                e.id,
                e.intent,
                e.domains,
                1 - (e.portfolio_embedding <=> CAST(:embedding AS vector)) AS cosine_sim
            FROM entities e
            WHERE e.id != :entity_id
              AND e.intent::text = ANY(CAST(:intents AS text[]))
              AND e.portfolio_embedding IS NOT NULL
            ORDER BY e.portfolio_embedding <=> CAST(:embedding AS vector)
            LIMIT 50
            """
        )
        result = await db.execute(
            ann_stmt,
            {
                "embedding": embedding_str,
                "entity_id": str(entity.id),
                "intents": list(complementary),
            },
        )
        candidates_raw = result.fetchall()
    else:
        candidates_stmt = (
            select(Entity.id, Entity.intent, Entity.domains)
            .where(Entity.id != entity.id)
            .where(Entity.intent.in_(complementary))
            .limit(50)
        )
        result = await db.execute(candidates_stmt)
        candidates_raw = [(row[0], row[1], row[2], 0.5) for row in result.fetchall()]

    if not candidates_raw:
        return []

    # Collect candidate entity IDs for batch loading
    candidate_ids = [row[0] for row in candidates_raw]
    cosine_sim_map = {row[0]: float(row[3]) for row in candidates_raw}

    # Batch-load full entity records
    entities_stmt = select(Entity).where(Entity.id.in_(candidate_ids))
    entities_result = await db.execute(entities_stmt)
    candidate_entities = {e.id: e for e in entities_result.scalars().all()}

    # Patent-level domain sets (handles large multi-domain university portfolios)
    all_ids = [entity.id, *candidate_ids]
    patent_domain_sets = await fetch_patent_domain_sets(db, all_ids)
    source_patent_domains = patent_domain_sets.get(entity.id, set())
    source_domains = source_patent_domains or _clean_domains(entity.domains)

    # Source entity TRL
    entity_avg_trl = await _get_avg_trl(db, entity.id)

    scored: List[Dict[str, Any]] = []

    for cand_id, candidate in candidate_entities.items():
        # Skip if all patents locked
        if await _has_all_patents_locked(db, cand_id):
            continue

        # Neutral semantic score when no embedding search was possible.
        semantic_sim = cosine_sim_map.get(cand_id, 0.5)
        cand_patent_domains = patent_domain_sets.get(cand_id, set())
        cand_domains = cand_patent_domains or _clean_domains(candidate.domains)
        if source_domains and cand_domains:
            domain_sim = patent_domain_overlap_score(
                source_domains, cand_domains
            )
        else:
            domain_sim = domain_overlap_jaccard(entity.domains, candidate.domains)
        intent_sim = intent_alignment_score(entity.intent, candidate.intent)
        cand_avg_trl = await _get_avg_trl(db, cand_id)
        trl_sim = trl_compatibility_score(entity_avg_trl, cand_avg_trl)

        total = (
            0.40 * semantic_sim
            + 0.35 * domain_sim
            + 0.15 * intent_sim
            + 0.10 * trl_sim
        )

        scored.append(
            {
                "entity": candidate,
                "score": total,
                "semantic_score": semantic_sim,
                "domain_overlap_score": domain_sim,
                "intent_score": intent_sim,
                "trl_score": trl_sim,
            }
        )

    # Sort descending and take top_k
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


async def upsert_match(
    db: AsyncSession,
    entity_a_id: uuid.UUID,
    entity_b_id: uuid.UUID,
    score_data: Dict[str, float],
) -> Match:
    """
    Create or update a match record.  Ensures consistent ordering of
    entity_a / entity_b to avoid duplicates.
    """
    # Canonical ordering: smaller UUID first
    a, b = sorted([str(entity_a_id), str(entity_b_id)])
    a_id = uuid.UUID(a)
    b_id = uuid.UUID(b)

    stmt = select(Match).where(Match.entity_a == a_id, Match.entity_b == b_id)
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        existing.score = score_data["score"]
        existing.semantic_score = score_data["semantic_score"]
        existing.domain_overlap_score = score_data["domain_overlap_score"]
        existing.intent_score = score_data["intent_score"]
        existing.trl_score = score_data["trl_score"]
        await db.flush()
        return existing

    match = Match(
        entity_a=a_id,
        entity_b=b_id,
        score=score_data["score"],
        semantic_score=score_data["semantic_score"],
        domain_overlap_score=score_data["domain_overlap_score"],
        intent_score=score_data["intent_score"],
        trl_score=score_data["trl_score"],
        status="pending",
    )
    db.add(match)
    await db.flush()
    return match
