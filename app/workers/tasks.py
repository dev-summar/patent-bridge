"""In-process background tasks for patent processing.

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

from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.services.ai_pipeline import (
    compute_portfolio_embedding,
    embed_patent,
    infer_trl_score,
    summarise_patent,
)
from app.services.classifier import classify_patent_content

logger = logging.getLogger(__name__)


def _is_transient_error(exc: BaseException) -> bool:
    """Retry only on likely network/timeout issues."""
    msg = str(exc).lower()
    transient_markers = (
        "timeout",
        "timed out",
        "connection",
        "temporarily unavailable",
        "503",
        "502",
        "504",
    )
    return any(m in msg for m in transient_markers)


def _get_sync_session() -> sessionmaker:
    settings = get_settings()
    engine = create_engine(settings.resolved_sync_database_url, pool_pre_ping=True)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


def process_patent_ai(patent_id: str) -> dict:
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

        last_error: Optional[BaseException] = None
        for attempt in range(2):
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
                trl = infer_trl_score(
                    grant_date=patent.grant_date,
                    claims=patent.claims or [],
                    ipc_codes=patent.ipc_codes or [],
                    domain_l1=None,
                )

                # 4. Domain classification (IPC if present, else title/abstract/summary)
                logger.info("Classifying domain for patent %s", patent_id)
                domain_l1, domain_l2, industry_tags = classify_patent_content(
                    title=patent.title,
                    abstract=patent.abstract,
                    summary_short=summary_short,
                    ipc_codes=patent.ipc_codes or [],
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

                # Portfolio vector + domain summary refresh after each patent completes
                update_portfolio_embedding(str(patent.entity_id))

                logger.info("Successfully processed patent %s", patent_id)
                return {
                    "patent_id": patent_id,
                    "status": "completed",
                    "domain_l1": domain_l1,
                    "domain_l2": domain_l2,
                    "trl_score": trl,
                }

            except Exception as exc:
                db.rollback()
                last_error = exc
                if attempt == 0 and _is_transient_error(exc):
                    logger.warning(
                        "Transient patent processing error for %s; retrying once: %s",
                        patent_id,
                        exc,
                    )
                    continue
                break

        exc = last_error or RuntimeError("Unknown patent processing failure")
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
        return {"patent_id": patent_id, "status": "failed", "error": str(exc)[:500]}


def update_portfolio_embedding(entity_id: str) -> dict:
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
            from app.services.portfolio_domains import rebuild_entity_domains_sync

            summary_domains = rebuild_entity_domains_sync(db, e_uuid)
            db.commit()

            logger.info(
                "Updated portfolio embedding for entity %s (%d patents, %d domain tags)",
                entity_id,
                len(embeddings),
                len(summary_domains),
            )
            return {
                "entity_id": entity_id,
                "status": "completed",
                "patent_count": len(embeddings),
                "domain_summary_count": len(summary_domains),
            }

        except Exception as exc:
            logger.error(
                "Failed to update portfolio embedding for entity %s: %s",
                entity_id,
                exc,
                exc_info=True,
            )
            raise
