"""Login and registration — one account per organisation (step 1)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_entity, get_db
from app.models.entity import Entity
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.schemas.entity import EntityResponse
from app.services.auth import create_access_token, verify_password
from app.services.entity_registration import create_entity

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    """
    Step 1: Register organisation on PatentBridge.

    Org types: Corporate, University, Startup, ResearchLab, NGO.
    Entity types: Public, GovtFunded, Private.
    """
    try:
        entity = await create_entity(
            db,
            name=payload.name,
            contact_email=payload.contact_email,
            password=payload.password,
            org_type=payload.org_type,
            entity_type=payload.entity_type,
            domains=payload.domains,
            intent=payload.intent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    token = create_access_token(entity.id)
    return AuthResponse(
        access_token=token,
        entity=EntityResponse.model_validate(entity),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    """Log in with organisation email and password."""
    stmt = select(Entity).where(Entity.contact_email == payload.contact_email)
    result = await db.execute(stmt)
    entity = result.scalar_one_or_none()
    if not entity or not verify_password(payload.password, entity.password_hash or ""):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(entity.id)
    return AuthResponse(
        access_token=token,
        entity=EntityResponse.model_validate(entity),
    )


@router.get("/me", response_model=EntityResponse)
async def get_me(
    current: Annotated[Entity, Depends(get_current_entity)],
) -> EntityResponse:
    """Current logged-in organisation."""
    return EntityResponse.model_validate(current)
