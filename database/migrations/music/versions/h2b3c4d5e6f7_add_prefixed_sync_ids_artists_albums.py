"""Add prefixed sync_id columns to artists and albums

Revision ID: h2b3c4d5e6f7
Revises: g1a2b3c4d5e6
Create Date: 2026-12-11 12:25:00.000000

"""

import secrets
import string
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "h2b3c4d5e6f7"
down_revision: str | None = "g1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALPHABET = string.ascii_letters + string.digits


def _generate_prefixed_nanoid(prefix: str, size: int = 8) -> str:
    return f"{prefix}{''.join(secrets.choice(_ALPHABET) for _ in range(size))}"


def _upgrade_entity_sync_id(
    conn: sa.Connection,
    table_name: str,
    prefix: str,
    index_name: str,
) -> None:
    inspector = sa.inspect(conn)
    if table_name not in inspector.get_table_names():
        return

    columns = {col["name"]: col for col in inspector.get_columns(table_name)}
    if "sync_id" not in columns:
        op.add_column(table_name, sa.Column("sync_id", sa.String(), nullable=True))

    rows = conn.execute(sa.text(f"SELECT id, sync_id FROM {table_name}")).fetchall()
    seen: set[str] = {
        str(row[1])
        for row in rows
        if row[1] and str(row[1]).startswith(prefix)
    }
    for row_id, current_sync_id in rows:
        if current_sync_id and str(current_sync_id).startswith(prefix):
            continue
        candidate = _generate_prefixed_nanoid(prefix)
        while candidate in seen:
            candidate = _generate_prefixed_nanoid(prefix)
        seen.add(candidate)
        conn.execute(
            sa.text(f"UPDATE {table_name} SET sync_id = :sync_id WHERE id = :row_id"),
            {"sync_id": candidate, "row_id": row_id},
        )

    inspector = sa.inspect(conn)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    col_info = {col["name"]: col for col in inspector.get_columns(table_name)}.get("sync_id")
    needs_not_null = col_info is None or col_info.get("nullable", True)
    needs_index = index_name not in existing_indexes

    if needs_not_null or needs_index:
        with op.batch_alter_table(table_name, schema=None) as batch_op:
            if needs_not_null:
                batch_op.alter_column(
                    "sync_id",
                    existing_type=sa.String(),
                    nullable=False,
                )
            if needs_index:
                batch_op.create_index(index_name, ["sync_id"], unique=True)


def _downgrade_entity_sync_id(
    conn: sa.Connection,
    table_name: str,
    index_name: str,
) -> None:
    inspector = sa.inspect(conn)
    if table_name not in inspector.get_table_names():
        return

    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    columns = {col["name"] for col in inspector.get_columns(table_name)}
    if index_name in existing_indexes or "sync_id" in columns:
        with op.batch_alter_table(table_name, schema=None) as batch_op:
            if index_name in existing_indexes:
                batch_op.drop_index(index_name)
            if "sync_id" in columns:
                batch_op.drop_column("sync_id")


def upgrade() -> None:
    conn = op.get_bind()
    _upgrade_entity_sync_id(conn, "artists", "art_", "ix_artists_sync_id")
    _upgrade_entity_sync_id(conn, "albums", "alb_", "ix_albums_sync_id")


def downgrade() -> None:
    conn = op.get_bind()
    _downgrade_entity_sync_id(conn, "albums", "ix_albums_sync_id")
    _downgrade_entity_sync_id(conn, "artists", "ix_artists_sync_id")
