import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Patent(Base):
    __tablename__ = "patents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    patent_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    claims: Mapped[List[Any]] = mapped_column(JSONB, nullable=False, server_default="[]")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inventors: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    ipc_codes: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    applicant_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    filing_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    grant_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    raw_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    summary_short: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_long: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    domain_l1: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    domain_l2: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    industry_tags: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    trl_score: Mapped[Optional[int]] = mapped_column(
        Integer,
        CheckConstraint("trl_score BETWEEN 1 AND 9", name="ck_trl_score"),
        nullable=True,
    )
    embedding: Mapped[Optional[List[float]]] = mapped_column(Vector(1536), nullable=True)
    status: Mapped[str] = mapped_column(
        Enum(
            "active",
            "in_negotiation",
            "locked",
            "sold",
            "licensed",
            name="patent_status",
            create_type=False,
        ),
        nullable=False,
        server_default="active",
    )
    processing_status: Mapped[str] = mapped_column(
        Enum(
            "queued",
            "processing",
            "completed",
            "failed",
            name="processing_status",
            create_type=False,
        ),
        nullable=False,
        server_default="queued",
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    entity: Mapped["Entity"] = relationship(  # noqa: F821
        "Entity", back_populates="patents"
    )
