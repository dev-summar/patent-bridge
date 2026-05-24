"""Shared entity registration logic for auth and legacy endpoints."""

import random
import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entity import Entity
from app.services.auth import hash_password


def _generate_profile_code(org_type: str, entity_type: str) -> str:
    org_prefix = org_type[:3].upper()
    ent_prefix = entity_type[:3].upper()
    rand = random.randint(100, 999)
    return f"{org_prefix}-{ent_prefix}-IN-{rand}"


def _mask_name(name: str) -> str:
    parts = name.split()
    if not parts:
        return "****"
    first = parts[0]
    rest = " ".join(parts[1:])
    masked_rest = "*" * min(len(rest), 6) if rest else "****"
    return f"{first[:4]}... {masked_rest}".strip()


async def create_entity(
    db: AsyncSession,
    *,
    name: str,
    contact_email: str,
    password: str,
    org_type: str,
    entity_type: str,
    domains: List[str],
    intent: str,
) -> Entity:
    email = contact_email.strip().lower()
    dup = await db.execute(select(Entity).where(Entity.contact_email == email))
    if dup.scalar_one_or_none():
        raise ValueError("An account with this email already exists. Log in instead.")

    profile_code = _generate_profile_code(org_type, entity_type)
    for _ in range(10):
        exists = await db.execute(
            select(Entity).where(Entity.profile_code == profile_code)
        )
        if not exists.scalar_one_or_none():
            break
        profile_code = _generate_profile_code(org_type, entity_type)

    entity = Entity(
        profile_code=profile_code,
        name=name,
        name_masked=_mask_name(name),
        contact_email=email,
        password_hash=hash_password(password),
        org_type=org_type,
        entity_type=entity_type,
        domains=domains,
        intent=intent,
        verified=False,
    )
    db.add(entity)
    await db.flush()
    await db.refresh(entity)
    return entity
