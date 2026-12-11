"""Tests for prefixed Artist (art_) and Album (alb_) NanoIDs and Alembic backfill."""

import re
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from core.models.entities import EchosyncAlbum, EchosyncArtist
from database.music_database import Album, Artist, Base, MusicDatabase, generate_nanoid


def test_generate_nanoid_with_and_without_prefix():
    bare = generate_nanoid()
    assert re.fullmatch(r"[A-Za-z0-9]{8}", bare)

    art_id = generate_nanoid(prefix="art_")
    alb_id = generate_nanoid(prefix="alb_")
    assert re.fullmatch(r"art_[A-Za-z0-9]{8}", art_id)
    assert re.fullmatch(r"alb_[A-Za-z0-9]{8}", alb_id)


def test_artist_and_album_orm_default_prefixed_sync_ids(tmp_path: Path):
    db_path = tmp_path / "music.db"
    db = MusicDatabase(str(db_path))
    Base.metadata.create_all(db.engine)
    try:
        with db.session_scope() as session:
            artist = Artist(name="Prefixed Artist")
            session.add(artist)
            session.flush()

            album = Album(title="Prefixed Album", artist_id=artist.id)
            session.add(album)
            session.flush()

            assert re.fullmatch(r"art_[A-Za-z0-9]{8}", artist.sync_id)
            assert re.fullmatch(r"alb_[A-Za-z0-9]{8}", album.sync_id)
            assert artist.sync_id != album.sync_id

            artist_dto = EchosyncArtist.from_orm(artist)
            album_dto = EchosyncAlbum.from_orm(album)
            assert artist_dto.sync_id == artist.sync_id
            assert album_dto.sync_id == album.sync_id
            assert artist_dto.to_dict()["sync_id"] == artist.sync_id
            assert album_dto.to_dict()["sync_id"] == album.sync_id
            assert EchosyncArtist.from_dict(artist_dto.to_dict()).sync_id == artist.sync_id
            assert EchosyncAlbum.from_dict(album_dto.to_dict()).sync_id == album.sync_id
    finally:
        db.dispose()


def test_alembic_migration_backfills_prefixed_sync_ids(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "legacy_music.db"

    # Create legacy pre-migration tables without sync_id on artists/albums
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL);
        INSERT INTO alembic_version (version_num) VALUES ('g1a2b3c4d5e6');
        CREATE TABLE artists (
            id INTEGER PRIMARY KEY,
            name VARCHAR NOT NULL,
            normalized_name VARCHAR DEFAULT '',
            sort_name VARCHAR,
            musicbrainz_id VARCHAR,
            image_url VARCHAR,
            metadata_status JSON DEFAULT '{}',
            parent_artist_id INTEGER
        );
        CREATE TABLE albums (
            id INTEGER PRIMARY KEY,
            title VARCHAR NOT NULL,
            normalized_title VARCHAR DEFAULT '',
            artist_id INTEGER NOT NULL,
            release_date DATE,
            cover_image_url VARCHAR,
            release_group_id VARCHAR,
            mb_release_id VARCHAR,
            original_release_date DATE,
            album_type VARCHAR
        );
        INSERT INTO artists (id, name) VALUES (1, 'Artist One'), (2, 'Artist Two');
        INSERT INTO albums (id, title, artist_id) VALUES (1, 'Album One', 1), (2, 'Album Two', 2);
        CREATE TABLE tracks (
            id INTEGER PRIMARY KEY,
            title VARCHAR NOT NULL,
            artist_id INTEGER NOT NULL,
            album_id INTEGER,
            FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE CASCADE,
            FOREIGN KEY (album_id) REFERENCES albums(id) ON DELETE CASCADE
        );
        INSERT INTO tracks (id, title, artist_id, album_id) VALUES (10, 'Cascade Guard Track', 1, 1);
        """
    )
    conn.commit()
    conn.close()

    db = MusicDatabase(str(db_path))
    monkeypatch.setattr("database.music_database._music_db_instance", db, raising=False)
    monkeypatch.setattr("database.music_database.get_database", lambda *a, **kw: db)
    try:
        repo_root = Path(__file__).resolve().parents[2]
        music_ini = repo_root / "database" / "migrations" / "music" / "alembic.ini"
        cfg = Config(str(music_ini))
        cfg.attributes["configure_logger"] = False
        cfg.set_main_option("script_location", str(music_ini.parent))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
        command.upgrade(cfg, "h2b3c4d5e6f7")
    finally:
        db.dispose()

    # Verify schema, NOT NULL, unique index, prefixed values, and FK-cascade preservation
    verify_conn = sqlite3.connect(str(db_path))
    artist_rows = verify_conn.execute("SELECT id, sync_id FROM artists ORDER BY id").fetchall()
    album_rows = verify_conn.execute("SELECT id, sync_id FROM albums ORDER BY id").fetchall()
    track_row = verify_conn.execute("SELECT id, title FROM tracks WHERE id = 10").fetchone()
    verify_conn.close()

    assert track_row == (10, "Cascade Guard Track")

    assert len(artist_rows) == 2
    assert len(album_rows) == 2
    assert all(re.fullmatch(r"art_[A-Za-z0-9]{8}", row[1]) for row in artist_rows)
    assert all(re.fullmatch(r"alb_[A-Za-z0-9]{8}", row[1]) for row in album_rows)
    assert len({row[1] for row in artist_rows}) == 2
    assert len({row[1] for row in album_rows}) == 2

    from sqlalchemy import create_engine

    eng = create_engine(f"sqlite:///{db_path}")
    try:
        insp = inspect(eng)
        art_cols = {c["name"]: c for c in insp.get_columns("artists")}
        alb_cols = {c["name"]: c for c in insp.get_columns("albums")}
        assert art_cols["sync_id"]["nullable"] is False
        assert alb_cols["sync_id"]["nullable"] is False
        assert any(idx["name"] == "ix_artists_sync_id" and idx["unique"] for idx in insp.get_indexes("artists"))
        assert any(idx["name"] == "ix_albums_sync_id" and idx["unique"] for idx in insp.get_indexes("albums"))
    finally:
        eng.dispose()
