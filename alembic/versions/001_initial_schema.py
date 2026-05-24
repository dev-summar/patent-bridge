"""Initial schema

Revision ID: 001
Revises:
Create Date: 2024-01-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def _create_enum(name: str, values_sql: str) -> None:
    """Create a PostgreSQL enum if it does not already exist."""
    op.execute(
        sa.text(f"""
DO $do$
BEGIN
    CREATE TYPE {name} AS ENUM ({values_sql});
EXCEPTION
    WHEN duplicate_object THEN NULL;
END
$do$;
""")
)


def upgrade() -> None:
    # Enable extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

    # Enums (safe on re-run if a previous migrate failed midway)
    _create_enum(
        "entity_org_type",
        "'Corporate', 'University', 'Startup', 'ResearchLab', 'NGO'",
    )
    _create_enum("entity_type", "'Public', 'GovtFunded', 'Private'")
    _create_enum("entity_intent", "'sell', 'buy', 'license', 'collaborate'")
    _create_enum(
        "match_status",
        "'pending', 'exploring', 'mutual', 'negotiating', 'closed', 'passed'",
    )
    _create_enum(
        "patent_status",
        "'active', 'in_negotiation', 'locked', 'sold', 'licensed'",
    )
    _create_enum(
        "processing_status",
        "'queued', 'processing', 'completed', 'failed'",
    )
    _create_enum(
        "deal_type",
        "'sale', 'license', 'joint_venture', 'collaboration'",
    )

    entity_org_enum = postgresql.ENUM(
        "Corporate",
        "University",
        "Startup",
        "ResearchLab",
        "NGO",
        name="entity_org_type",
        create_type=False,
    )
    entity_type_enum = postgresql.ENUM(
        "Public",
        "GovtFunded",
        "Private",
        name="entity_type",
        create_type=False,
    )
    intent_enum = postgresql.ENUM(
        "sell",
        "buy",
        "license",
        "collaborate",
        name="entity_intent",
        create_type=False,
    )
    patent_status_enum = postgresql.ENUM(
        "active",
        "in_negotiation",
        "locked",
        "sold",
        "licensed",
        name="patent_status",
        create_type=False,
    )
    processing_status_enum = postgresql.ENUM(
        "queued",
        "processing",
        "completed",
        "failed",
        name="processing_status",
        create_type=False,
    )
    match_status_enum = postgresql.ENUM(
        "pending",
        "exploring",
        "mutual",
        "negotiating",
        "closed",
        "passed",
        name="match_status",
        create_type=False,
    )
    deal_type_enum = postgresql.ENUM(
        "sale",
        "license",
        "joint_venture",
        "collaboration",
        name="deal_type",
        create_type=False,
    )

    # entities table
    op.create_table(
        "entities",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("profile_code", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_masked", sa.String(50), nullable=False),
        sa.Column("contact_email", sa.String(255), nullable=False),
        sa.Column("org_type", entity_org_enum, nullable=False),
        sa.Column("entity_type", entity_type_enum, nullable=False),
        sa.Column(
            "domains",
            postgresql.ARRAY(sa.Text),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("intent", intent_enum, nullable=False),
        sa.Column("verified", sa.Boolean, server_default="false", nullable=False),
        sa.Column(
            "portfolio_embedding", sa.Text, nullable=True
        ),  # stored as text, cast by pgvector
        sa.Column("portfolio_updated_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
    )

    # Use raw SQL for vector columns to avoid ORM type issues
    op.execute(
        "ALTER TABLE entities DROP COLUMN IF EXISTS portfolio_embedding"
    )
    op.execute(
        "ALTER TABLE entities ADD COLUMN portfolio_embedding vector(1536)"
    )

    # patents table
    op.create_table(
        "patents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("patent_no", sa.String(50), nullable=False, unique=True),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("abstract", sa.Text, nullable=True),
        sa.Column("claims", postgresql.JSONB, server_default="[]", nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column(
            "inventors",
            postgresql.ARRAY(sa.Text),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "ipc_codes",
            postgresql.ARRAY(sa.Text),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("applicant_name", sa.String(255), nullable=True),
        sa.Column("filing_date", sa.Date, nullable=True),
        sa.Column("grant_date", sa.Date, nullable=True),
        sa.Column("raw_data", postgresql.JSONB, nullable=True),
        sa.Column("summary_short", sa.Text, nullable=True),
        sa.Column("summary_long", sa.Text, nullable=True),
        sa.Column("domain_l1", sa.String(100), nullable=True),
        sa.Column("domain_l2", sa.String(100), nullable=True),
        sa.Column(
            "industry_tags",
            postgresql.ARRAY(sa.Text),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("trl_score", sa.Integer, nullable=True),
        sa.Column(
            "status",
            patent_status_enum,
            server_default="active",
            nullable=False,
        ),
        sa.Column(
            "processing_status",
            processing_status_enum,
            server_default="queued",
            nullable=False,
        ),
        sa.Column("processing_error", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.CheckConstraint("trl_score BETWEEN 1 AND 9", name="ck_trl_score"),
    )

    op.execute("ALTER TABLE patents ADD COLUMN embedding vector(1536)")

    # matches table
    op.create_table(
        "matches",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("entity_a", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_b", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.Float, nullable=False),
        sa.Column(
            "domain_overlap_score", sa.Float, server_default="0", nullable=False
        ),
        sa.Column("semantic_score", sa.Float, server_default="0", nullable=False),
        sa.Column("intent_score", sa.Float, server_default="0", nullable=False),
        sa.Column("trl_score", sa.Float, server_default="0", nullable=False),
        sa.Column(
            "status",
            match_status_enum,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("entity_a_action", sa.String(20), nullable=True),
        sa.Column("entity_b_action", sa.String(20), nullable=True),
        sa.Column(
            "identity_revealed_at", sa.TIMESTAMP(timezone=True), nullable=True
        ),
        sa.Column("cooling_until", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["entity_a"], ["entities.id"]),
        sa.ForeignKeyConstraint(["entity_b"], ["entities.id"]),
        sa.UniqueConstraint("entity_a", "entity_b"),
        sa.CheckConstraint("entity_a != entity_b", name="ck_no_self_match"),
    )

    # negotiations table
    op.create_table(
        "negotiations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "started_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column("status", sa.String(30), server_default="active", nullable=False),
        sa.Column("nda_signed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "concluded_at", sa.TIMESTAMP(timezone=True), nullable=True
        ),
        sa.Column(
            "patent_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            server_default="{}",
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"]),
    )

    # messages table
    op.create_table(
        "messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("negotiation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content_encrypted", sa.Text, nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["negotiation_id"], ["negotiations.id"]),
        sa.ForeignKeyConstraint(["sender_entity_id"], ["entities.id"]),
    )

    # deals table
    op.create_table(
        "deals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuid_generate_v4()"),
            primary_key=True,
        ),
        sa.Column("negotiation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("deal_type", deal_type_enum, nullable=False),
        sa.Column("consideration_inr", sa.Numeric(15, 2), nullable=True),
        sa.Column(
            "patent_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "closed_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.ForeignKeyConstraint(["negotiation_id"], ["negotiations.id"]),
        sa.ForeignKeyConstraint(["recorded_by"], ["entities.id"]),
    )

    # Indexes
    op.create_index("idx_patents_entity_id", "patents", ["entity_id"])
    op.create_index("idx_patents_status", "patents", ["status"])
    op.create_index("idx_matches_entity_a", "matches", ["entity_a"])
    op.create_index("idx_matches_entity_b", "matches", ["entity_b"])
    op.create_index("idx_matches_status", "matches", ["status"])

    # pgvector IVFFlat indexes
    op.execute(
        "CREATE INDEX idx_patents_embedding ON patents "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )
    op.execute(
        "CREATE INDEX idx_entities_portfolio_embedding ON entities "
        "USING ivfflat (portfolio_embedding vector_cosine_ops) WITH (lists = 100)"
    )


def downgrade() -> None:
    op.drop_table("deals")
    op.drop_table("messages")
    op.drop_table("negotiations")
    op.drop_table("matches")
    op.drop_table("patents")
    op.drop_table("entities")

    for enum in [
        "deal_type",
        "processing_status",
        "patent_status",
        "match_status",
        "entity_intent",
        "entity_type",
        "entity_org_type",
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum}")

    op.execute("DROP EXTENSION IF EXISTS vector")
    op.execute('DROP EXTENSION IF EXISTS "uuid-ossp"')
