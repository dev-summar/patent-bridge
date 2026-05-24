"""Re-classify domains for patents imported without IPC codes."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patent import Patent
from app.services.classifier import classify_patent_content


async def reclassify_entity_domains(
    db: AsyncSession,
    entity_id: uuid.UUID,
    *,
    only_missing: bool = True,
) -> dict:
    stmt = select(Patent).where(Patent.entity_id == entity_id)
    if only_missing:
        stmt = stmt.where(
            (Patent.domain_l1.is_(None)) | (Patent.domain_l1 == "")
        )
    result = await db.execute(stmt)
    patents = list(result.scalars().all())

    updated = 0
    for patent in patents:
        l1, l2, tags = classify_patent_content(
            title=patent.title,
            abstract=patent.abstract,
            summary_short=patent.summary_short,
            ipc_codes=patent.ipc_codes or [],
            allow_llm=False,
        )
        if not l1:
            continue
        patent.domain_l1 = l1
        patent.domain_l2 = l2 or patent.domain_l2
        patent.industry_tags = tags or patent.industry_tags or []
        updated += 1

    await db.flush()

    return {"patents_checked": len(patents), "domains_updated": updated}
