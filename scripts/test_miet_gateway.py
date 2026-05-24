"""Quick smoke test for MIET gateway wiring."""

from app.config import get_settings
from app.services.llm_gateway import chat_json, embed_text

get_settings.cache_clear()

result = chat_json(
    "You are helpful.",
    'Say hello in JSON: {"greeting": "hi"}',
)
print("chat_json:", result)

vec = embed_text("nanoparticle drug delivery patent")
norm = sum(x * x for x in vec) ** 0.5
print("embedding dim:", len(vec), "L2 norm:", round(norm, 4))
