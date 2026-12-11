"""Add user_overrides_cache table to working.db

Revision ID: fedcba654326
Revises: fedcba654325
Create Date: 2026-12-11 12:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fedcba654326"
down_revision: str | None = "fedcba654325"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "user_overrides_cache" not in inspector.get_table_names():
        op.create_table(
            "user_overrides_cache",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("chromaprint", sa.String(), nullable=False),
            sa.Column("duration_seconds", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("artist", sa.String(), nullable=False),
            sa.Column("album", sa.String(), nullable=True),
            sa.Column("edition", sa.String(), nullable=True),
            sa.Column("musicbrainz_id", sa.String(), nullable=True),
            sa.Column("mb_release_id", sa.String(), nullable=True),
            sa.Column("isrc", sa.String(), nullable=True),
            sa.Column("source", sa.String(), nullable=False, server_default="manual_review"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("chromaprint", "duration_seconds", name="uq_user_override_fp_dur"),
        )
        op.create_index(
            "ix_user_overrides_cache_chromaprint",
            "user_overrides_cache",
            ["chromaprint"],
            unique=False,
        )
        op.create_index(
            "ix_user_overrides_cache_duration_seconds",
            "user_overrides_cache",
            ["duration_seconds"],
            unique=False,
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "user_overrides_cache" in inspector.get_table_names():
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("user_overrides_cache")}
        if "ix_user_overrides_cache_duration_seconds" in existing_indexes:
            op.drop_index("ix_user_overrides_cache_duration_seconds", table_name="user_overrides_cache")
        if "ix_user_overrides_cache_chromaprint" in existing_indexes:
            op.drop_index("ix_user_overrides_cache_chromaprint", table_name="user_overrides_cache")
        op.drop_table("user_overrides_cache")
