"""MIET JMU AI gateway client (OpenAI-style chat + local embeddings fallback)."""

import hashlib
import json
import logging
import re
from typing import Any, Dict, List

import httpx
import numpy as np

from app.config import get_settings

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 1536


def extract_json(text: str) -> Dict[str, Any]:
    """Parse JSON from an LLM reply (raw object or markdown code block)."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return json.loads(fenced.group(1))

    brace = re.search(r"\{.*\}", text, re.DOTALL)
    if brace:
        return json.loads(brace.group(0))

    raise ValueError(f"No JSON object found in LLM response: {text[:300]}")


def chat_completion(
    messages: List[Dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 1024,
) -> str:
    """POST to MIET gateway /gateway/llm/chat and return assistant text."""
    settings = get_settings()
    if not settings.MIET_GATEWAY_TOKEN:
        raise RuntimeError("MIET_GATEWAY_TOKEN is not set in .env")

    payload: Dict[str, Any] = {
        "model": settings.MIET_LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    # MIET/Qwen can take 60–120s per request on busy GPUs
    with httpx.Client(timeout=300.0) as client:
        response = client.post(
            settings.MIET_GATEWAY_URL,
            headers={
                "Authorization": f"Bearer {settings.MIET_GATEWAY_TOKEN}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    if isinstance(data.get("message"), dict):
        content = data["message"].get("content")
        if content:
            return str(content).strip()

    if "choices" in data:
        return str(data["choices"][0]["message"]["content"]).strip()

    if "content" in data:
        return str(data["content"]).strip()

    raise ValueError(f"Unexpected gateway response shape: {list(data.keys())}")


def chat_json(
    system: str,
    user: str,
    *,
    max_tokens: int = 1024,
) -> Dict[str, Any]:
    """Chat completion that must return a JSON object."""
    messages = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": (
                f"{user}\n\n"
                "Respond with ONLY a single valid JSON object. No markdown, no explanation."
            ),
        },
    ]
    return extract_json(chat_completion(messages, max_tokens=max_tokens))


def embed_text(text: str, dim: int = EMBEDDING_DIM) -> List[float]:
    """
    Deterministic 1536-d embedding when no embedding API is available.

    Uses feature hashing so pgvector matching still runs; quality is lower
    than dedicated embedding models but sufficient for local demos.
    """
    vec = np.zeros(dim, dtype=np.float32)
    normalized = text.lower().strip()
    if not normalized:
        return vec.tolist()

    for token in normalized.split():
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        for byte_idx in range(0, len(digest) - 1, 2):
            idx = int.from_bytes(digest[byte_idx : byte_idx + 2], "big") % dim
            sign = 1.0 if digest[byte_idx] % 2 == 0 else -1.0
            vec[idx] += sign

    for ngram in (2, 3):
        words = normalized.split()
        for i in range(len(words) - ngram + 1):
            chunk = " ".join(words[i : i + ngram])
            digest = hashlib.sha256(chunk.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % dim
            vec[idx] += 1.5

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.tolist()
