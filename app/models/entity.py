import uuid
from datetime import datetime
from typing import List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    Enum,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    profile_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_masked: Mapped[str] = mapped_column(String(50), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    org_type: Mapped[str] = mapped_column(
        Enum(
            "Corporate",
            "University",
            "Startup",
            "ResearchLab",
            "NGO",
            name="entity_org_type",
            create_type=False,
        ),
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(
        Enum("Public", "GovtFunded", "Private", name="entity_type", create_type=False),
        nullable=False,
    )
    domains: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    intent: Mapped[str] = mapped_column(
        Enum(
            "sell",
            "buy",
            "license",
            "collaborate",
            name="entity_intent",
            create_type=False,
        ),
        nullable=False,
    )
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    portfolio_embedding: Mapped[Optional[List[float]]] = mapped_column(
        Vector(1536), nullable=True
    )
    portfolio_updated_at: Mapped[Optional[datetime]] = mapped_column(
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
    patents: Mapped[List["Patent"]] = relationship(  # noqa: F821
        "Patent", back_populates="entity", lazy="select"
    )
    matches_as_a: Mapped[List["Match"]] = relationship(  # noqa: F821
        "Match",
        foreign_keys="Match.entity_a",
        back_populates="entity_a_rel",
        lazy="select",
    )
    matches_as_b: Mapped[List["Match"]] = relationship(  # noqa: F821
        "Match",
        foreign_keys="Match.entity_b",
        back_populates="entity_b_rel",
        lazy="select",
    )
