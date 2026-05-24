"""AI pipeline: patent summarisation, TRL inference, embeddings."""

import logging
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import anthropic
import numpy as np
from openai import OpenAI

from app.config import get_settings
from app.services import llm_gateway

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a patent analyst specialising in translating complex IP documents into clear "
    "business language for startup founders, corporate R&D heads, and institutional technology "
    "transfer offices. You never use legal jargon without explaining it. You focus on the "
    "commercial potential and problem-solving angle of technology."
)

SUMMARISE_TOOL = {
    "name": "generate_patent_summaries",
    "description": (
        "Generate two summaries for a patent: a short one for quick scanning and a "
        "detailed one for business development."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "summary_short": {
                "type": "string",
                "description": (
                    "35 words or fewer. What this patent does in plain English. "
                    "Start with the invention category, not 'This patent'. "
                    "Written for a non-expert business audience."
                ),
            },
            "summary_long": {
                "type": "string",
                "description": (
                    "120 words or fewer. Cover: what problem it solves, the technical approach, "
                    "key differentiators vs existing solutions, and which industries could use it. "
                    "Business-development tone — no unexplained legal jargon."
                ),
            },
        },
        "required": ["summary_short", "summary_long"],
    },
}


def _build_summary_prompt(
    title: str,
    abstract: Optional[str],
    first_claim: Optional[str],
    ipc_codes: List[str],
) -> str:
    parts = [f"Title: {title}"]
    if abstract:
        parts.append(f"Abstract: {abstract}")
    if first_claim:
        parts.append(f"First Claim: {first_claim}")
    if ipc_codes:
        parts.append(f"IPC Codes: {', '.join(ipc_codes)}")
    return "\n\n".join(parts)


def _first_claim_text(claims: List[Any]) -> Optional[str]:
    if not claims:
        return None
    raw = claims[0]
    if isinstance(raw, dict):
        return raw.get("text") or raw.get("claim") or str(raw)
    return str(raw)


def _summarise_with_miet(
    title: str,
    abstract: Optional[str],
    claims: List[Any],
    ipc_codes: List[str],
) -> Tuple[str, str]:
    user_content = _build_summary_prompt(
        title, abstract, _first_claim_text(claims), ipc_codes
    )
    result = llm_gateway.chat_json(
        SYSTEM_PROMPT,
        (
            f"{user_content}\n\n"
            'Return JSON: {"summary_short": "...", "summary_long": "..."}'
        ),
        max_tokens=512,
    )
    return result.get("summary_short", ""), result.get("summary_long", "")


def _summarise_with_anthropic(
    title: str,
    abstract: Optional[str],
    claims: List[Any],
    ipc_codes: List[str],
) -> Tuple[str, str]:
    settings = get_settings()
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    user_content = _build_summary_prompt(
        title, abstract, _first_claim_text(claims), ipc_codes
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        tools=[SUMMARISE_TOOL],
        tool_choice={"type": "any"},
        messages=[{"role": "user", "content": user_content}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "generate_patent_summaries":
            inp = block.input
            return inp.get("summary_short", ""), inp.get("summary_long", "")

    logger.warning("Claude did not return structured summaries for patent '%s'", title)
    return "", ""


def summarise_patent(
    title: str,
    abstract: Optional[str],
    claims: List[Any],
    ipc_codes: List[str],
) -> Tuple[str, str]:
    """Generate short and long patent summaries via MIET gateway or Anthropic."""
    settings = get_settings()
    if settings.use_miet_gateway:
        return _summarise_with_miet(title, abstract, claims, ipc_codes)
    if settings.ANTHROPIC_API_KEY:
        return _summarise_with_anthropic(title, abstract, claims, ipc_codes)
    raise RuntimeError("Set MIET_GATEWAY_TOKEN or ANTHROPIC_API_KEY in .env")


def infer_trl_score(
    grant_date: Optional[date],
    claims: List[Any],
    ipc_codes: List[str],
    domain_l1: Optional[str] = None,
) -> int:
    """
    Heuristic TRL (Technology Readiness Level) inference.

    Scoring factors:
    - Patent recency (newer = higher TRL baseline)
    - Claim language indicators (method of manufacturing, clinical trial, prototype, etc.)
    - IPC domain (some domains skew toward higher TRL at grant)

    Returns an integer in range [1, 9].
    """
    score = 3  # Default starting TRL for a granted patent concept

    # Recency factor
    if grant_date:
        years_old = (date.today() - grant_date).days / 365
        if years_old <= 1:
            score += 2
        elif years_old <= 3:
            score += 1

    # Claim language analysis
    claim_text = " ".join(
        (c.get("text") or c.get("claim") or str(c)) if isinstance(c, dict) else str(c)
        for c in claims
    ).lower()

    high_trl_phrases = [
        "method of manufacturing",
        "clinical trial",
        "field trial",
        "commercial production",
        "mass production",
        "certified",
        "deployed",
        "validated in",
        "demonstrated in production",
    ]
    mid_trl_phrases = [
        "prototype",
        "pilot scale",
        "demonstrated",
        "experimental validation",
        "bench-scale",
        "proof of concept",
    ]
    low_trl_phrases = [
        "theoretical",
        "computational model",
        "in silico",
        "proposed",
    ]

    for phrase in high_trl_phrases:
        if phrase in claim_text:
            score += 2
            break

    for phrase in mid_trl_phrases:
        if phrase in claim_text:
            score += 1
            break

    for phrase in low_trl_phrases:
        if phrase in claim_text:
            score = max(score - 1, 1)
            break

    # Domain-based adjustment
    domain_trl_bias: Dict[str, int] = {
        "Software/IT": 1,  # Software patents often close to deployment
        "Manufacturing": 1,
        "Clean Energy": 0,
        "Pharma": -1,  # Long regulatory pathway — lower effective TRL
        "Biotech": -1,
        "Materials": 0,
        "Electronics": 0,
        "Agritech": 0,
    }
    if domain_l1 and domain_l1 in domain_trl_bias:
        score += domain_trl_bias[domain_l1]

    return max(1, min(9, score))


def embed_patent(title: str, abstract: Optional[str], claims: List[Any]) -> List[float]:
    """
    Generate a 1536-dimension embedding for a patent.

    Uses OpenAI when OPENAI_API_KEY is set; otherwise MIET/local feature hashing.
    """
    settings = get_settings()
    first_claim = _first_claim_text(claims)

    text = title
    if abstract:
        text += " " + abstract
    if first_claim:
        text += " " + first_claim
    text = text[:2000]

    if settings.OPENAI_API_KEY and not settings.use_miet_gateway:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        response = client.embeddings.create(
            model="text-embedding-3-large",
            input=text,
            dimensions=1536,
        )
        return response.data[0].embedding

    return llm_gateway.embed_text(text)


def compute_portfolio_embedding(embeddings: List[List[float]]) -> List[float]:
    """Compute mean vector across all patent embeddings."""
    if not embeddings:
        return [0.0] * 1536
    arr = np.array(embeddings, dtype=np.float32)
    mean_vec = arr.mean(axis=0)
    return mean_vec.tolist()
