"""Celery tasks for asynchronous patent processing.

process_patent_ai:
    1. Fetch patent from DB (sync via psycopg2)
    2. Call Claude for summaries
    3. Infer TRL score
    4. Call classifier for domain tags
    5. Call OpenAI for embedding
    6. Update patent record
    7. Trigger portfolio embedding update
    8. On any failure: set processing_status='failed', store error

update_portfolio_embedding:
    1. Fetch all active patent embeddings for entity
    2. Compute mean vector
    3. Update entities.portfolio_embedding
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from celery import shared_task
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.services.ai_pipeline import (
    compute_portfolio_embedding,
    embed_patent,
    infer_trl_score,
    summarise_patent,
)
from app.services.classifier import classify_ipc_codes
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _get_sync_session() -> sessionmaker:
    settings = get_settings()
    engine = create_engine(settings.SYNC_DATABASE_URL, pool_pre_ping=True)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


@celery_app.task(
    name="app.workers.tasks.process_patent_ai",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def process_patent_ai(self, patent_id: str) -> dict:
    """
    Full AI processing pipeline for a single patent.

    Performs summarisation, TRL inference, domain classification, and
    embedding generation, then persists the results to the database.
    """
    SessionLocal = _get_sync_session()
    p_uuid = uuid.UUID(patent_id)

    with SessionLocal() as db:
        # Import models here to avoid circular import issues in worker
        from app.models.patent import Patent

        # Mark as processing
        db.execute(
            update(Patent)
            .where(Patent.id == p_uuid)
            .values(processing_status="processing", updated_at=datetime.now(timezone.utc))
        )
        db.commit()

        try:
            # 1. Fetch patent
            stmt = select(Patent).where(Patent.id == p_uuid)
            result = db.execute(stmt)
            patent = result.scalar_one_or_none()

            if patent is None:
                raise ValueError(f"Patent {patent_id} not found")

            # 2. Claude summaries
            logger.info("Generating summaries for patent %s", patent_id)
            summary_short, summary_long = summarise_patent(
                title=patent.title,
                abstract=patent.abstract,
                claims=patent.claims or [],
                ipc_codes=patent.ipc_codes or [],
            )

            # 3. TRL inference
            domain_l1_tmp = None  # Compute after classification
            trl = infer_trl_score(
                grant_date=patent.grant_date,
                claims=patent.claims or [],
                ipc_codes=patent.ipc_codes or [],
                domain_l1=None,
            )

            # 4. Domain classification
            logger.info("Classifying domain for patent %s", patent_id)
            domain_l1, domain_l2, industry_tags = classify_ipc_codes(
                patent.ipc_codes or []
            )

            # Re-run TRL with domain knowledge
            trl = infer_trl_score(
                grant_date=patent.grant_date,
                claims=patent.claims or [],
                ipc_codes=patent.ipc_codes or [],
                domain_l1=domain_l1,
            )

            # 5. OpenAI embedding
            logger.info("Generating embedding for patent %s", patent_id)
            embedding = embed_patent(
                title=patent.title,
                abstract=patent.abstract,
                claims=patent.claims or [],
            )
            embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

            # 6. Update patent record
            db.execute(
                text(
                    """
                    UPDATE patents SET
                        summary_short = :summary_short,
                        summary_long = :summary_long,
                        trl_score = :trl_score,
                        domain_l1 = :domain_l1,
                        domain_l2 = :domain_l2,
                        industry_tags = :industry_tags,
                        embedding = CAST(:embedding AS vector),
                        processing_status = 'completed',
                        processing_error = NULL,
                        updated_at = NOW()
                    WHERE id = :patent_id
                    """
                ),
                {
                    "summary_short": summary_short,
                    "summary_long": summary_long,
                    "trl_score": trl,
                    "domain_l1": domain_l1,
                    "domain_l2": domain_l2,
                    "industry_tags": industry_tags,
                    "embedding": embedding_str,
                    "patent_id": str(p_uuid),
                },
            )
            db.commit()

            # 7. Update entity domains from accumulated patent tags and
            #    trigger portfolio embedding update
            _sync_entity_domains(db, patent.entity_id, domain_l1)
            db.commit()

            update_portfolio_embedding.delay(str(patent.entity_id))

            logger.info("Successfully processed patent %s", patent_id)
            return {
                "patent_id": patent_id,
                "status": "completed",
                "domain_l1": domain_l1,
                "domain_l2": domain_l2,
                "trl_score": trl,
            }

        except Exception as exc:
            logger.error("Failed to process patent %s: %s", patent_id, exc, exc_info=True)
            db.execute(
                update(Patent)
                .where(Patent.id == p_uuid)
                .values(
                    processing_status="failed",
                    processing_error=str(exc)[:1000],
                    updated_at=datetime.now(timezone.utc),
                )
            )
            db.commit()
            raise self.retry(exc=exc)


def _sync_entity_domains(db: Session, entity_id: uuid.UUID, new_domain: Optional[str]) -> None:
    """Merge new domain into entity.domains list (deduped)."""
    if not new_domain:
        return
    from app.models.entity import Entity

    stmt = select(Entity).where(Entity.id == entity_id)
    result = db.execute(stmt)
    entity = result.scalar_one_or_none()
    if entity is None:
        return
    existing = set(entity.domains or [])
    existing.add(new_domain)
    db.execute(
        text("UPDATE entities SET domains = :domains WHERE id = :eid"),
        {"domains": list(existing), "eid": str(entity_id)},
    )


@celery_app.task(
    name="app.workers.tasks.update_portfolio_embedding",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def update_portfolio_embedding(self, entity_id: str) -> dict:
    """
    Compute mean embedding across all active patents for the given entity
    and persist it to entities.portfolio_embedding.
    """
    SessionLocal = _get_sync_session()
    e_uuid = uuid.UUID(entity_id)

    with SessionLocal() as db:
        try:
            rows = db.execute(
                text(
                    """
                    SELECT embedding::text
                    FROM patents
                    WHERE entity_id = :eid
                      AND status = 'active'
                      AND embedding IS NOT NULL
                    """
                ),
                {"eid": str(e_uuid)},
            ).fetchall()

            if not rows:
                logger.info(
                    "No active embeddings found for entity %s; skipping portfolio update.",
                    entity_id,
                )
                return {"entity_id": entity_id, "status": "skipped", "patent_count": 0}

            # Parse vector text representations  "[0.1,0.2,...]"
            embeddings: List[List[float]] = []
            for (vec_str,) in rows:
                if vec_str:
                    cleaned = vec_str.strip()[1:-1]  # Remove [ ]
                    values = [float(x) for x in cleaned.split(",")]
                    embeddings.append(values)

            if not embeddings:
                return {"entity_id": entity_id, "status": "skipped", "patent_count": 0}

            portfolio_vec = compute_portfolio_embedding(embeddings)
            vec_str = "[" + ",".join(str(x) for x in portfolio_vec) + "]"

            db.execute(
                text(
                    """
                    UPDATE entities
                    SET portfolio_embedding = CAST(:vec AS vector),
                        portfolio_updated_at = NOW(),
                        updated_at = NOW()
                    WHERE id = :eid
                    """
                ),
                {"vec": vec_str, "eid": str(e_uuid)},
            )
            db.commit()

            logger.info(
                "Updated portfolio embedding for entity %s (%d patents)",
                entity_id,
                len(embeddings),
            )
            return {
                "entity_id": entity_id,
                "status": "completed",
                "patent_count": len(embeddings),
            }

        except Exception as exc:
            logger.error(
                "Failed to update portfolio embedding for entity %s: %s",
                entity_id,
                exc,
                exc_info=True,
            )
            raise self.retry(exc=exc)
