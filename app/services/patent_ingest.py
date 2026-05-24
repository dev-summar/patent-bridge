"""Create patents from IPO stub or direct title/abstract payloads."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patent import Patent
from app.services import ipo_client


def raw_from_direct(
    patent_no: str,
    title: str,
    abstract: Optional[str] = None,
    *,
    domain_l1: Optional[str] = None,
    domain_l2: Optional[str] = None,
    ipc_codes: Optional[List[str]] = None,
    inventors: Optional[List[str]] = None,
    applicant_name: Optional[str] = None,
    date_of_filing: Optional[str] = None,
    date_of_grant: Optional[str] = None,
    pi360_s_no: Optional[int] = None,
) -> Dict[str, Any]:
    """Build patent dict from your university API fields (no IPTO fetch)."""
    abstract_text = (abstract or "").strip()
    claims = [abstract_text[:1200]] if abstract_text else ["See patent abstract on file."]
    return {
        "patent_no": patent_no.strip(),
        "title": title.strip(),
        "abstract": abstract_text or None,
        "claims": claims,
        "description": abstract_text or None,
        "inventors": inventors or [],
        "ipc_codes": ipc_codes or [],
        "applicant_name": applicant_name,
        "domain_l1": domain_l1,
        "domain_l2": domain_l2,
        "date_of_filing": date_of_filing,
        "date_of_grant": date_of_grant,
        "pi360_s_no": pi360_s_no,
        "filing_date": None,
        "grant_date": None,
    }


def patent_kwargs(entity_id: uuid.UUID, raw: Dict[str, Any]) -> Dict[str, Any]:
    claims_raw = raw.get("claims", [])
    claims = [str(c) for c in claims_raw] if isinstance(claims_raw, list) else []

    kwargs: Dict[str, Any] = {
        "patent_no": raw["patent_no"],
        "entity_id": entity_id,
        "title": raw.get("title", ""),
        "abstract": raw.get("abstract"),
        "claims": claims,
        "description": raw.get("description"),
        "inventors": raw.get("inventors", []),
        "ipc_codes": raw.get("ipc_codes", []),
        "applicant_name": raw.get("applicant_name"),
        "filing_date": raw.get("filing_date"),
        "grant_date": raw.get("grant_date"),
        "raw_data": {
            k: str(v)
            for k, v in raw.items()
            if k not in ("filing_date", "grant_date") and v is not None
        },
        "processing_status": "queued",
        "status": "active",
    }
    if raw.get("domain_l1"):
        kwargs["domain_l1"] = str(raw["domain_l1"]).strip()
    if raw.get("domain_l2"):
        kwargs["domain_l2"] = str(raw["domain_l2"]).strip()
    return kwargs


async def create_patent_record(
    db: AsyncSession,
    entity_id: uuid.UUID,
    raw: Dict[str, Any],
) -> Tuple[Patent, bool]:
    """
    Insert patent if patent_no is new for this deployment.
    Returns (patent, created). If duplicate, returns existing patent with created=False.
    """
    patent_no = raw["patent_no"]
    dup_stmt = select(Patent).where(Patent.patent_no == patent_no)
    dup_result = await db.execute(dup_stmt)
    existing = dup_result.scalar_one_or_none()
    if existing:
        return existing, False

    patent = Patent(**patent_kwargs(entity_id, raw))
    db.add(patent)
    await db.flush()
    await db.refresh(patent)
    return patent, True


async def ingest_from_ipo(
    db: AsyncSession,
    entity_id: uuid.UUID,
    patent_no: str,
) -> Tuple[Patent, bool]:
    raw = ipo_client.get_patent(patent_no)
    return await create_patent_record(db, entity_id, raw)


async def ingest_from_direct(
    db: AsyncSession,
    entity_id: uuid.UUID,
    patent_no: str,
    title: str,
    abstract: Optional[str] = None,
    **kwargs: Any,
) -> Tuple[Patent, bool]:
    raw = raw_from_direct(patent_no, title, abstract, **kwargs)
    return await create_patent_record(db, entity_id, raw)
