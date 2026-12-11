"""Tests for v2.5.1 rolling config backups, SQLite VACUUM, and EventBus passport."""

import sqlite3
import time
from pathlib import Path


def test_rolling_config_backup_enforces_3_file_retention(tmp_path: Path, monkeypatch):
    from core.backup_manager import BackupManager
    from core.settings import config_manager

    src_db = tmp_path / "config.db"
    conn = sqlite3.connect(str(src_db))
    conn.execute("CREATE TABLE test_tbl (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO test_tbl (val) VALUES ('ok')")
    conn.commit()
    conn.close()

    monkeypatch.setattr(config_manager, "data_dir", tmp_path)
    monkeypatch.setattr(config_manager, "database_path", src_db)

    mgr = BackupManager()
    created = []
    for _ in range(5):
        p = mgr.create_config_rolling_backup(max_retention=3)
        created.append(Path(p))
        time.sleep(0.01)

    rolling_files = list((tmp_path / "backups" / "config_rolling").glob("config_backup_*.db"))
    assert len(rolling_files) == 3
    # Oldest 2 should be pruned, newest 3 retained
    retained_names = {f.name for f in rolling_files}
    assert {p.name for p in created[-3:]} == retained_names


def test_vacuum_databases_executes_autocommit_vacuum(tmp_path: Path, monkeypatch):
    from core.backup_manager import BackupManager
    from core.settings import config_manager
    from database.working_database import WorkingBase, WorkingDatabase

    cfg_db = tmp_path / "config.db"
    c1 = sqlite3.connect(str(cfg_db))
    c1.execute("CREATE TABLE t (x TEXT)")
    c1.execute("INSERT INTO t VALUES ('a')")
    c1.execute("DELETE FROM t")
    c1.commit()
    c1.close()

    wrk_db_path = tmp_path / "working.db"
    w_db = WorkingDatabase(str(wrk_db_path))
    WorkingBase.metadata.create_all(w_db.engine)

    monkeypatch.setattr(config_manager, "data_dir", tmp_path)
    monkeypatch.setattr(config_manager, "database_path", cfg_db)
    monkeypatch.setattr("database.working_database.get_working_database", lambda: w_db)

    try:
        mgr = BackupManager()
        res = mgr.vacuum_databases()
        assert res == {"config.db": True, "working.db": True}
    finally:
        w_db.dispose()


def test_system_jobs_registers_backup_and_vacuum():
    from core.task_manager.system_jobs import register_all_system_jobs
    from core.task_manager.task_queue import job_queue

    register_all_system_jobs()
    assert "config_rolling_backup" in job_queue._jobs
    assert "database_vacuum" in job_queue._jobs


def test_event_bus_publish_lightweight_passport():
    from core.event_bus import EventBus

    bus = EventBus()
    received = []
    bus.subscribe("TEST_PASSPORT", lambda p: received.append(p))
    try:
        bus.publish_lightweight({"event": "TEST_PASSPORT", "k": "v"})
        deadline = time.monotonic() + 2.0
        while not received and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(received) == 1
        assert isinstance(received[0]["_passport"], int)
        assert 0 <= received[0]["_passport"] <= 0xFFFFFFFF
        assert "_origin" in received[0]
    finally:
        bus.stop(timeout=2.0)


def test_plugin_abi_legacy_echo_sync_track_reexport():
    import core.models
    from core.db.echo_sync_track import (
        DownloadStatus,
        EchosyncAlbum,
        EchosyncArtist,
        EchosyncMedia,
        EchosyncTrack,
        QualityTag,
    )

    assert EchosyncTrack is core.models.EchosyncTrack
    assert EchosyncMedia is core.models.EchosyncMedia
    assert EchosyncAlbum is core.models.EchosyncAlbum
    assert EchosyncArtist is core.models.EchosyncArtist
    assert DownloadStatus is core.models.DownloadStatus
    assert QualityTag is core.models.QualityTag

