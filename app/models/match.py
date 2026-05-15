import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("entity_a", "entity_b"),
        CheckConstraint("entity_a != entity_b", name="ck_no_self_match"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    entity_a: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id"), nullable=False
    )
    entity_b: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id"), nullable=False
    )
    score: Mapped[float] = mapped_column(Float, nullable=False)
    domain_overlap_score: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="0"
    )
    semantic_score: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="0"
    )
    intent_score: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="0"
    )
    trl_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "exploring",
            "mutual",
            "negotiating",
            "closed",
            "passed",
            name="match_status",
            create_type=False,
        ),
        nullable=False,
        server_default="pending",
    )
    entity_a_action: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    entity_b_action: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    identity_revealed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cooling_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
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
    entity_a_rel: Mapped["Entity"] = relationship(  # noqa: F821
        "Entity", foreign_keys=[entity_a], back_populates="matches_as_a"
    )
    entity_b_rel: Mapped["Entity"] = relationship(  # noqa: F821
        "Entity", foreign_keys=[entity_b], back_populates="matches_as_b"
    )
    negotiations: Mapped[List["Negotiation"]] = relationship(
        "Negotiation", back_populates="match", lazy="select"
    )


class Negotiation(Base):
    __tablename__ = "negotiations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="active"
    )
    nda_signed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    concluded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    patent_ids: Mapped[List[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default="{}"
    )

    # Relationships
    match: Mapped["Match"] = relationship("Match", back_populates="negotiations")
    messages: Mapped[List["Message"]] = relationship(
        "Message", back_populates="negotiation", lazy="select"
    )
    deals: Mapped[List["Deal"]] = relationship(  # noqa: F821
        "Deal", back_populates="negotiation", lazy="select"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    negotiation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("negotiations.id"), nullable=False
    )
    sender_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id"), nullable=False
    )
    content_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    negotiation: Mapped["Negotiation"] = relationship(
        "Negotiation", back_populates="messages"
    )
