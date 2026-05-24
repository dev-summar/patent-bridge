"""Sync PI-360 patent catalogue into PatentBridge for an entity."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import patent_ingest as ingest_svc
from app.services.pi360_client import fetch_pi360_patents, normalize_pi360_row


async def sync_pi360_patents(
    db: AsyncSession,
    entity_id: uuid.UUID,
    *,
    api_url: Optional[str] = None,
    preloaded_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Fetch (or use preloaded) PI-360 rows and ingest via direct title/abstract path.
    Returns counts compatible with bulk-ingest UI.
    """
    rows = preloaded_rows if preloaded_rows is not None else await fetch_pi360_patents(api_url)

    created = skipped = failed = 0
    results: List[Dict[str, Any]] = []
    created_patent_ids: List[str] = []

    for row in rows:
        item = normalize_pi360_row(row) if not row.get("patent_no") else row
        patent_no = item.get("patent_no", "")
        try:
            patent, was_created = await ingest_svc.ingest_from_direct(
                db,
                entity_id,
                patent_no,
                item["title"],
                item.get("abstract"),
                inventors=item.get("inventors") or [],
                applicant_name=item.get("applicant_name"),
                date_of_filing=item.get("date_of_filing"),
                date_of_grant=item.get("date_of_grant"),
                pi360_s_no=item.get("pi360_s_no"),
            )
            if was_created:
                created += 1
                created_patent_ids.append(str(patent.id))
                status = "created"
            else:
                skipped += 1
                status = "skipped_duplicate"
            results.append(
                {
                    "patent_no": patent_no,
                    "patent_id": str(patent.id),
                    "status": status,
                }
            )
        except Exception as exc:
            failed += 1
            results.append(
                {
                    "patent_no": patent_no,
                    "status": "error",
                    "message": str(exc)[:500],
                }
            )

    await db.commit()
    return {
        "source": "pi360",
        "total_fetched": len(rows),
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "created_patent_ids": created_patent_ids,
        "results": results,
    }
