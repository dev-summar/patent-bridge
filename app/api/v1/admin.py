"""Development-only admin utilities."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.config import get_settings
from typing import Annotated

from fastapi import Depends

router = APIRouter(prefix="/admin", tags=["Admin (development)"])


@router.post("/reset-database")
async def reset_database(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    Delete all entities, patents, matches, negotiations, messages, and deals.
    Only available when APP_ENV=development.
    """
    settings = get_settings()
    if settings.APP_ENV != "development":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Database reset is only allowed in development.",
        )

    await db.execute(
        text(
            """
            TRUNCATE TABLE
                messages,
                deals,
                negotiations,
                matches,
                patents,
                entities
            RESTART IDENTITY CASCADE
            """
        )
    )
    await db.commit()
    return {
        "status": "ok",
        "message": "All application data cleared. Register fresh accounts to test.",
    }
