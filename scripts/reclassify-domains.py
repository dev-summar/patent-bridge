#!/usr/bin/env python3
"""Backfill domain_l1/domain_l2 from title, abstract, and AI summaries (PI-360 imports)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.models.entity import Entity
from app.services.patent_reclassify import reclassify_entity_domains
from app.workers.tasks import update_portfolio_embedding


async def main(email: str) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        result = await db.execute(
            select(Entity).where(Entity.contact_email == email)
        )
        entity = result.scalar_one_or_none()
        if not entity:
            print(f"No entity for {email}", file=sys.stderr)
            sys.exit(1)
        summary = await reclassify_entity_domains(db, entity.id, only_missing=True)
        await db.commit()
        if summary.get("domains_updated"):
            update_portfolio_embedding(str(entity.id))
        print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--email",
        default="summar.adm@mietjammu.in",
        help="University account email",
    )
    args = parser.parse_args()
    asyncio.run(main(args.email))
