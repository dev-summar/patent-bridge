"""Fetch patent catalogue from MIET PI-360 (pi360.net) for bulk ingest."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings

_INVENTOR_SPLIT = re.compile(r"\s*,\s*")


def normalize_patent_no(value: str) -> str:
    """Collapse whitespace in patent numbers (e.g. TEMP/E-1/5161/2022- DEL)."""
    return re.sub(r"\s+", " ", (value or "").strip())


def normalize_pi360_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Map PI-360 API row → PatentBridge bulk-ingest fields.

    API fields: title_of_patent, abstract, inventors, Patent_Number,
    date_of_filing, date_of_grant, s_no
    """
    patent_no = normalize_patent_no(
        row.get("Patent_Number") or row.get("patent_number") or ""
    )
    title = (row.get("title_of_patent") or row.get("title") or "").strip()
    abstract = (row.get("abstract") or "").strip() or None
    inventors_raw = (row.get("inventors") or "").replace("*", "")
    inventors = [
        p.strip()
        for p in _INVENTOR_SPLIT.split(inventors_raw)
        if p and p.strip()
    ]
    return {
        "patent_no": patent_no,
        "title": title or patent_no or "Untitled patent",
        "abstract": abstract,
        "inventors": inventors,
        "applicant_name": "Model Institute of Engineering and Technology Jammu",
        "date_of_filing": (row.get("date_of_filing") or "").strip() or None,
        "date_of_grant": (row.get("date_of_grant") or "").strip() or None,
        "pi360_s_no": row.get("s_no"),
    }


async def fetch_pi360_patents(
    api_url: Optional[str] = None,
    *,
    timeout: float = 120.0,
) -> List[Dict[str, Any]]:
    """GET patent list from PI-360; returns normalized ingest dicts."""
    settings = get_settings()
    url = (api_url or settings.PI360_PATENT_API_URL or "").strip()
    if not url:
        raise ValueError("PI360_PATENT_API_URL is not configured.")

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        body = response.json()

    if not body.get("status"):
        raise ValueError(body.get("message") or "PI-360 API returned status=false")

    rows = body.get("data") or []
    if not isinstance(rows, list):
        raise ValueError("PI-360 API data is not a list")

    normalized: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        item = normalize_pi360_row(row)
        if item["patent_no"]:
            normalized.append(item)
    return normalized
