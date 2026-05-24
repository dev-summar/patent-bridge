"""IPC code → domain taxonomy mapper.

Provides fast lookups for known IPC prefixes and falls back to the MIET
LLM gateway (or Anthropic) for unrecognised codes.
"""

import logging
from typing import Dict, Optional, Tuple

import anthropic

from app.config import get_settings
from app.services import llm_gateway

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


# Title / abstract / summary keyword rules (used when IPC codes are missing)
_TEXT_DOMAIN_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (
        (
            "large language model",
            "llm",
            "language model",
            "orchestrator",
            "generative ai",
            "chatbot",
            "nlp",
            "transformer",
        ),
        "Software/IT",
        "AI/ML",
    ),
    (
        (
            "machine learning",
            "deep learning",
            "neural network",
            "computer vision",
            "tinyml",
            "federated learning",
            "artificial intelligence",
            " ai ",
        ),
        "Software/IT",
        "AI/ML",
    ),
    (
        (
            "video surveillance",
            "facial recognition",
            "image acquisition",
            "computer vision",
            "obfuscating faces",
            "web page",
            "browser extension",
        ),
        "Software/IT",
        "Computer Vision",
    ),
    (
        ("blockchain", "distributed ledger", "smart contract", "cryptograph"),
        "Software/IT",
        "Blockchain",
    ),
    (
        ("unmanned aerial", " uav", "drone", "aerial vehicle"),
        "Electronics",
        "Drones/UAV",
    ),
    (
        ("wireless", "wi-fi", "network traffic", "5g", "rf ", "radio frequency"),
        "Electronics",
        "Communications",
    ),
    (
        ("medical imaging", "health monitoring", "patient", "clinical", "hospital"),
        "Pharma",
        "MedTech",
    ),
    (
        ("drug", "pharma", "chemotherapeutic", "lipid nanoparticle"),
        "Pharma",
        "Drug Delivery",
    ),
    (
        ("concrete", "construction", "civil", "structural drawing", "scaffolding"),
        "Manufacturing",
        "Construction",
    ),
    (
        ("generator", "power supply", "electrical load", "smart grid", "renewable"),
        "Clean Energy",
        "Power Systems",
    ),
    (
        ("vehicle", "automotive", "campus vehicle", "transport"),
        "Manufacturing",
        "Automotive",
    ),
    (
        ("water", "food content", "consumability", "agriculture", "crop"),
        "Agritech",
        "Food/Water",
    ),
    (
        ("patent", "ipc", "semiconductor", "circuit", "sensor"),
        "Electronics",
        "Hardware",
    ),
    (
        (
            "cybersecurity",
            "decoy",
            "countermeasure",
            "unauthorized access",
            "threat",
            "cloning",
            "electromagnetic sensor",
        ),
        "Software/IT",
        "Cybersecurity",
    ),
    (
        (
            "operational audit",
            "device lifecycle",
            "it audit",
            "federated learning",
            "sustainability metric",
        ),
        "Software/IT",
        "Enterprise IT",
    ),
    (
        ("biomedical", "biosensor", "diagnostic", "therapeutic"),
        "Pharma",
        "MedTech",
    ),
    (
        ("nano", "composite material", "polymer", "coating"),
        "Materials",
        "Advanced Materials",
    ),
]


def _classify_from_text(
    title: str,
    abstract: Optional[str] = None,
    summary_short: Optional[str] = None,
) -> Optional[Tuple[str, str]]:
    blob = " ".join(
        filter(
            None,
            [
                (title or "").lower(),
                (abstract or "").lower(),
                (summary_short or "").lower(),
            ],
        )
    )
    if not blob.strip():
        return None
    for keywords, l1, l2 in _TEXT_DOMAIN_RULES:
        if any(kw in blob for kw in keywords):
            return l1, l2
    return None


def classify_patent_content(
    *,
    title: str,
    abstract: Optional[str] = None,
    summary_short: Optional[str] = None,
    ipc_codes: Optional[list] = None,
    allow_llm: bool = True,
) -> Tuple[Optional[str], Optional[str], list]:
    """
    Classify domain from IPC codes when present; otherwise title/abstract/summary.
    PI-360 catalogue imports typically have no IPC — text rules + LLM fill the gap.
    """
    codes = ipc_codes or []
    if codes:
        l1, l2, tags = classify_ipc_codes(codes)
        if l1:
            return l1, l2, tags

    text_hit = _classify_from_text(title, abstract, summary_short)
    if text_hit:
        l1, l2 = text_hit
        return l1, l2, DOMAIN_INDUSTRY_TAGS.get(l1, [])

    if allow_llm:
        settings = get_settings()
        try:
            if settings.use_miet_gateway:
                return _classify_text_with_miet(title, abstract, summary_short)
            if settings.ANTHROPIC_API_KEY:
                return _classify_text_with_anthropic(title, abstract, summary_short)
        except Exception as exc:
            logger.warning("LLM text classifier failed: %s", exc)

    return "Software/IT", "General", DOMAIN_INDUSTRY_TAGS.get("Software/IT", [])


def _classify_text_with_miet(
    title: str,
    abstract: Optional[str],
    summary_short: Optional[str],
) -> Tuple[Optional[str], Optional[str], list]:
    result = llm_gateway.chat_json(
        "Classify this patent into technology domains for an IP marketplace.",
        (
            f"Title: {title}\n"
            f"Abstract: {abstract or ''}\n"
            f"Summary: {summary_short or ''}\n\n"
            "Pick ONE domain_l1 from: Software/IT, Electronics, Pharma, Biotech, "
            "Agritech, Clean Energy, Materials, Manufacturing.\n"
            'Return JSON: {"domain_l1":"...","domain_l2":"...","industry_tags":["..."]}'
        ),
        max_tokens=256,
    )
    l1 = result.get("domain_l1")
    l2 = result.get("domain_l2")
    tags = result.get("industry_tags", DOMAIN_INDUSTRY_TAGS.get(l1, []))
    return l1, l2, tags


def _classify_text_with_anthropic(
    title: str,
    abstract: Optional[str],
    summary_short: Optional[str],
) -> Tuple[Optional[str], Optional[str], list]:
    settings = get_settings()
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=256,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Classify this patent:\nTitle: {title}\n"
                    f"Abstract: {abstract or ''}\n"
                    f"Summary: {summary_short or ''}\n"
                    "Reply JSON only: domain_l1, domain_l2, industry_tags"
                ),
            }
        ],
    )
    import json
    import re

    text = message.content[0].text if message.content else "{}"
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        data = json.loads(match.group())
        l1 = data.get("domain_l1")
        return l1, data.get("domain_l2"), data.get("industry_tags", [])
    return None, None, []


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

    # None of the codes matched — call LLM for classification
    settings = get_settings()
    try:
        if settings.use_miet_gateway:
            return _classify_with_miet(ipc_codes)
        if settings.ANTHROPIC_API_KEY:
            return _classify_with_anthropic(ipc_codes)
    except Exception as exc:
        logger.warning("LLM classifier failed for %s: %s", ipc_codes, exc)
    return None, None, []


def _classify_with_miet(ipc_codes: list) -> Tuple[Optional[str], Optional[str], list]:
    """Classify unknown IPC codes via MIET gateway."""
    result = llm_gateway.chat_json(
        "You classify patent IPC codes into technology domains for a marketplace.",
        (
            f"IPC codes: {ipc_codes}\n\n"
            'Return JSON: {"domain_l1": "...", "domain_l2": "...", '
            '"industry_tags": ["...", "..."]}'
        ),
        max_tokens=256,
    )
    return (
        result.get("domain_l1"),
        result.get("domain_l2"),
        result.get("industry_tags", []),
    )


def _classify_with_anthropic(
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
