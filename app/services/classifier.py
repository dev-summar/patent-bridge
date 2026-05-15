"""IPC code → domain taxonomy mapper.

Provides fast lookups for known IPC prefixes and falls back to Claude
structured output for unrecognised codes.
"""

import json
import logging
from typing import Dict, Optional, Tuple

import anthropic

from app.config import get_settings

logger = logging.getLogger(__name__)

# Hardcoded IPC taxonomy.  Keys are IPC section+class prefixes (longest first
# so that a specific match beats a broad one).
IPC_TAXONOMY: Dict[str, Tuple[str, str]] = {
    # Pharma
    "A61K": ("Pharma", "Formulations"),
    "A61B": ("Pharma", "Diagnostics"),
    "A61": ("Pharma", "Drug Delivery"),
    # Agritech
    "A01N": ("Agritech", "Biopesticides"),
    "A01": ("Agritech", "Crop Science"),
    # Electronics
    "H01": ("Electronics", "Semiconductors"),
    "H04": ("Electronics", "Communications"),
    "H02": ("Clean Energy", "Power Systems"),
    "G01": ("Electronics", "Sensors/Instrumentation"),
    # Software / IT
    "G06F": ("Software/IT", "Computing"),
    "G06N": ("Software/IT", "AI/ML"),
    "G06": ("Software/IT", "Software"),
    # Materials / Chemistry
    "C07": ("Materials", "Chemistry"),
    # Biotech
    "C12N": ("Biotech", "Genetic Engineering"),
    "C12": ("Biotech", "Biotechnology"),
    # Clean Energy
    "F03": ("Clean Energy", "Renewable Energy"),
    # Manufacturing
    "B60": ("Manufacturing", "Automotive"),
    # Nanotechnology
    "B82": ("Materials", "Nanotechnology"),
}

# Industry tag suggestions by L1 domain
DOMAIN_INDUSTRY_TAGS: Dict[str, list] = {
    "Pharma": ["Healthcare", "Life Sciences", "Drug Discovery"],
    "Agritech": ["Agriculture", "Food Science", "Rural Tech"],
    "Electronics": ["Electronics", "Hardware", "Consumer Tech"],
    "Software/IT": ["Software", "SaaS", "Digital Transformation"],
    "Materials": ["Advanced Materials", "Chemical Industry"],
    "Biotech": ["Biotechnology", "Life Sciences", "Research"],
    "Clean Energy": ["Energy", "Sustainability", "Green Tech"],
    "Manufacturing": ["Manufacturing", "Automotive", "Industrial"],
}


def _lookup_taxonomy(ipc_code: str) -> Optional[Tuple[str, str]]:
    """Try longest-prefix match against the hardcoded taxonomy."""
    ipc_upper = ipc_code.upper().strip()
    # Sort by length descending so the most specific prefix wins
    for prefix, domain in sorted(IPC_TAXONOMY.items(), key=lambda x: -len(x[0])):
        if ipc_upper.startswith(prefix):
            return domain
    return None


def classify_ipc_codes(ipc_codes: list) -> Tuple[Optional[str], Optional[str], list]:
    """
    Return (domain_l1, domain_l2, industry_tags) for a list of IPC codes.

    Uses hardcoded taxonomy for known codes.  Falls back to Claude for
    unrecognised ones.
    """
    if not ipc_codes:
        return None, None, []

    # Try each code in order and use the first hit
    for code in ipc_codes:
        result = _lookup_taxonomy(code)
        if result:
            l1, l2 = result
            tags = DOMAIN_INDUSTRY_TAGS.get(l1, [])
            return l1, l2, tags

    # None of the codes matched — call Claude for classification
    try:
        return _classify_with_claude(ipc_codes)
    except Exception as exc:
        logger.warning("Claude classifier failed for %s: %s", ipc_codes, exc)
        return None, None, []


def _classify_with_claude(
    ipc_codes: list,
) -> Tuple[Optional[str], Optional[str], list]:
    """Use Claude with structured output to classify unknown IPC codes."""
    settings = get_settings()
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    tools = [
        {
            "name": "classify_domain",
            "description": "Classify IPC codes into a technology domain taxonomy.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "domain_l1": {
                        "type": "string",
                        "description": "Top-level domain, e.g. Pharma, Agritech, Software/IT",
                    },
                    "domain_l2": {
                        "type": "string",
                        "description": "Sub-domain, e.g. Drug Delivery, AI/ML",
                    },
                    "industry_tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "2-4 relevant industry tags",
                    },
                },
                "required": ["domain_l1", "domain_l2", "industry_tags"],
            },
        }
    ]

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=256,
        tools=tools,
        tool_choice={"type": "any"},
        messages=[
            {
                "role": "user",
                "content": (
                    f"Classify these IPC codes into a technology domain: {ipc_codes}. "
                    "Use the classify_domain tool."
                ),
            }
        ],
    )

    for block in message.content:
        if block.type == "tool_use" and block.name == "classify_domain":
            inp = block.input
            return (
                inp.get("domain_l1"),
                inp.get("domain_l2"),
                inp.get("industry_tags", []),
            )

    return None, None, []
