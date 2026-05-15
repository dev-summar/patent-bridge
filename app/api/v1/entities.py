"""Entity registration, profile, and verification endpoints."""

import random
import re
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entity import Entity
from app.models.patent import Patent
from app.schemas.entity import (
    EntityCreate,
    EntityPublicProfile,
    EntityResponse,
    EntityVerifyResponse,
)

router = APIRouter(prefix="/entities", tags=["Entities"])


def _generate_profile_code(org_type: str, entity_type: str) -> str:
    """Generate profile_code like COR-PRI-IN-742."""
    org_prefix = org_type[:3].upper()
    ent_prefix = entity_type[:3].upper()
    rand = random.randint(100, 999)
    return f"{org_prefix}-{ent_prefix}-IN-{rand}"


def _mask_name(name: str) -> str:
    """Produce a masked version: first word + stars e.g. 'Acme ****'."""
    parts = name.split()
    if not parts:
        return "****"
    first = parts[0]
    rest = " ".join(parts[1:])
    masked_rest = "*" * min(len(rest), 6) if rest else "****"
    return f"{first[:4]}... {masked_rest}".strip()


@router.post("", response_model=EntityResponse, status_code=status.HTTP_201_CREATED)
async def register_entity(
    payload: EntityCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EntityResponse:
    """Register a new entity on PatentBridge."""
    # Check for duplicate email
    stmt = select(Entity).where(Entity.contact_email == payload.contact_email.lower())
    result = await db.execute(stmt)
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An entity with this email is already registered.",
        )

    profile_code = _generate_profile_code(payload.org_type, payload.entity_type)
    # Ensure uniqueness of profile_code
    for _ in range(10):
        stmt = select(Entity).where(Entity.profile_code == profile_code)
        result = await db.execute(stmt)
        if not result.scalar_one_or_none():
            break
        profile_code = _generate_profile_code(payload.org_type, payload.entity_type)

    entity = Entity(
        profile_code=profile_code,
        name=payload.name,
        name_masked=_mask_name(payload.name),
        contact_email=payload.contact_email.lower(),
        org_type=payload.org_type,
        entity_type=payload.entity_type,
        domains=payload.domains,
        intent=payload.intent,
        verified=False,
    )
    db.add(entity)
    await db.flush()
    await db.refresh(entity)
    return entity


@router.get("/{entity_id}/profile", response_model=EntityPublicProfile)
async def get_entity_profile(
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EntityPublicProfile:
    """
    Get the public anonymised profile for an entity.

    Never exposes real name or email — returns only profile_code, org_type,
    entity_type, domains, intent, and portfolio size.
    """
    stmt = select(Entity).where(Entity.id == entity_id)
    result = await db.execute(stmt)
    entity = result.scalar_one_or_none()
    if not entity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

    # Count active patents
    patent_stmt = (
        select(Patent)
        .where(Patent.entity_id == entity_id)
        .where(Patent.status.in_(["active", "in_negotiation"]))
    )
    patent_result = await db.execute(patent_stmt)
    portfolio_size = len(patent_result.scalars().all())

    return EntityPublicProfile(
        profile_code=entity.profile_code,
        org_type=entity.org_type,
        entity_type=entity.entity_type,
        domains=entity.domains,
        intent=entity.intent,
        verified=entity.verified,
        portfolio_size=portfolio_size,
    )


@router.post("/{entity_id}/verify", response_model=EntityVerifyResponse)
async def verify_entity(
    entity_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EntityVerifyResponse:
    """Mark an entity as verified. In production this would be gated on admin auth."""
    stmt = select(Entity).where(Entity.id == entity_id)
    result = await db.execute(stmt)
    entity = result.scalar_one_or_none()
    if not entity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")
    if entity.verified:
        return EntityVerifyResponse(
            id=entity.id,
            profile_code=entity.profile_code,
            verified=True,
            message="Entity was already verified.",
        )
    entity.verified = True
    entity.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return EntityVerifyResponse(
        id=entity.id,
        profile_code=entity.profile_code,
        verified=True,
        message="Entity successfully verified.",
    )
