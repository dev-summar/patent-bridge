"""Portfolio domain aggregation for large university catalogues.

Universities with 50–200 patents span many domain_l1 tags. Pure Jaccard on the
full entity.domains list punishes large portfolios (one shared domain / union of 20).

We:
- Rebuild entity.domains as top-K summary tags for UI and quick filters.
- Score matches using patent-level domain sets with buyer-centric overlap.
"""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.models.entity import Entity
from app.models.patent import Patent

# Max tags stored on entity.domains (summary for cards / registration display)
ENTITY_DOMAIN_SUMMARY_LIMIT = 12

# How many domain chips to show on anonymized profiles before "+N more"
PROFILE_PRIMARY_DOMAIN_LIMIT = 6


def domain_overlap_score(domains_a: List[str], domains_b: List[str]) -> float:
    """
    Legacy list-based overlap (registration tags only).
    Prefer patent_domain_overlap_score when patent sets are available.
    """
    if not domains_a or not domains_b:
        return 0.0
    set_a = {d.strip() for d in domains_a if d and str(d).strip()}
    set_b = {d.strip() for d in domains_b if d and str(d).strip()}
    return patent_domain_overlap_score(set_a, set_b)


def patent_domain_overlap_score(
    domains_a: Set[str], domains_b: Set[str]
) -> float:
    """
    Buyer-centric overlap: |A ∩ B| / min(|A|, |B|).

    A startup with domains {Pharma} matching a university that has Pharma among
    18 patent domains scores 1.0, not 1/19 Jaccard.
    """
    if not domains_a or not domains_b:
        return 0.0
    intersection = len(domains_a & domains_b)
    if intersection == 0:
        return 0.0
    smaller = min(len(domains_a), len(domains_b))
    coverage = intersection / smaller if smaller else 0.0
    # Slight boost when many domains align (peer / broad portfolio fit)
    union = len(domains_a | domains_b)
    jaccard = intersection / union if union else 0.0
    return max(coverage, jaccard)


def count_patent_domains(patents: List[Patent]) -> Counter[str]:
    """Count domain_l1 occurrences from patent rows."""
    counts: Counter[str] = Counter()
    for p in patents:
        if p.domain_l1 and str(p.domain_l1).strip():
            counts[str(p.domain_l1).strip()] += 1
    return counts


def top_domains_from_counts(
    counts: Counter[str],
    *,
    limit: int = ENTITY_DOMAIN_SUMMARY_LIMIT,
    manual: Optional[List[str]] = None,
) -> List[str]:
    """Top patent domains by frequency, with manual registration tags prepended."""
    ordered = [d for d, _ in counts.most_common(limit)]
    seen: Set[str] = set()
    result: List[str] = []
    for d in (manual or []) + ordered:
        key = (d or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(key)
        if len(result) >= limit:
            break
    return result


def primary_domains_for_profile(
    domains: List[str], total_patent_domain_count: Optional[int] = None
) -> Tuple[List[str], int]:
    """
    Tags for Discover cards: first N summary domains + total distinct count.
    """
    clean = [d for d in domains if d and str(d).strip()]
    primary = clean[:PROFILE_PRIMARY_DOMAIN_LIMIT]
    extra = (total_patent_domain_count or len(clean)) - len(primary)
    total = total_patent_domain_count if total_patent_domain_count is not None else len(clean)
    return primary, max(0, total - len(primary))


async def fetch_patent_domain_sets(
    db: AsyncSession, entity_ids: List[uuid.UUID]
) -> Dict[uuid.UUID, Set[str]]:
    """Distinct domain_l1 per entity from completed patents."""
    if not entity_ids:
        return {}
    stmt = (
        select(Patent.entity_id, Patent.domain_l1)
        .where(Patent.entity_id.in_(entity_ids))
        .where(Patent.domain_l1.isnot(None))
        .where(Patent.processing_status == "completed")
    )
    result = await db.execute(stmt)
    out: Dict[uuid.UUID, Set[str]] = {eid: set() for eid in entity_ids}
    for entity_id, domain_l1 in result.all():
        if domain_l1 and str(domain_l1).strip():
            out[entity_id].add(str(domain_l1).strip())
    return out


async def rebuild_entity_domains_async(
    db: AsyncSession,
    entity_id: uuid.UUID,
    *,
    preserve_manual: bool = True,
) -> List[str]:
    """Recompute entity.domains from patent classifications (async)."""
    entity_stmt = select(Entity).where(Entity.id == entity_id)
    entity = (await db.execute(entity_stmt)).scalar_one_or_none()
    if entity is None:
        return []

    patent_stmt = select(Patent).where(Patent.entity_id == entity_id)
    patents = list((await db.execute(patent_stmt)).scalars().all())
    counts = count_patent_domains(patents)
    manual = list(entity.domains or []) if preserve_manual else []
    summary = top_domains_from_counts(counts, manual=manual)
    entity.domains = summary
    await db.flush()
    return summary


def rebuild_entity_domains_sync(db: Session, entity_id: uuid.UUID) -> List[str]:
    """Recompute entity.domains after a portfolio AI batch."""
    entity = db.execute(select(Entity).where(Entity.id == entity_id)).scalar_one_or_none()
    if entity is None:
        return []

    patents = list(
        db.execute(select(Patent).where(Patent.entity_id == entity_id)).scalars().all()
    )
    counts = count_patent_domains(patents)
    manual = list(entity.domains or [])
    summary = top_domains_from_counts(counts, manual=manual)
    db.execute(
        text("UPDATE entities SET domains = :domains, updated_at = NOW() WHERE id = :eid"),
        {"domains": summary, "eid": str(entity_id)},
    )
    return summary


async def build_domain_summary(
    db: AsyncSession, entity_id: uuid.UUID
) -> Dict[str, object]:
    """Portfolio domain breakdown for Patents tab UI."""
    patent_stmt = select(Patent).where(Patent.entity_id == entity_id)
    patents = list((await db.execute(patent_stmt)).scalars().all())
    counts = count_patent_domains(patents)
    total_patents = len(patents)
    classified = sum(counts.values())
    pending = total_patents - classified

    breakdown = [
        {"domain": domain, "patent_count": count}
        for domain, count in counts.most_common(30)
    ]
    distinct = len(counts)

    return {
        "total_patents": total_patents,
        "classified_patents": classified,
        "pending_classification": pending,
        "distinct_domains": distinct,
        "breakdown": breakdown,
        "summary_domains": top_domains_from_counts(counts),
    }
