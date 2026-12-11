"""Tests for DownloadManager resilience (drain, cross-loop lock, circuit breaker) and PluginLoader crash recovery."""

import asyncio
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.database.models.working import DownloadQueue, DownloadStatus
from core.nexus_framework.sdk.contracts import ProviderUnavailableError
from database.working_database import WorkingBase, WorkingDatabase


def _make_dm(tmp_path: Path, monkeypatch):
    from services.download_manager import DownloadManager

    w_db = WorkingDatabase(str(tmp_path / "working.db"))
    WorkingBase.metadata.create_all(w_db.engine)

    dm = DownloadManager.__new__(DownloadManager)
    dm.work_db = w_db
    dm._shutdown = False
    dm._active_providers = {}
    dm._transfer_progress_tracker = {}
    dm._active_search_ids = set()
    dm._same_candidate_retried = set()
    dm._processing_queue_thread_lock = __import__("threading").Lock()
    dm._queue_batch_size = 2
    dm._provider_backoff_until = 0.0
    dm.repo = SimpleNamespace(
        transition_to_retrying_or_failed=lambda *a, **kw: False,
    )
    monkeypatch.setattr(dm, "_reclaim_orphaned_searching_items", lambda: 0)
    monkeypatch.setattr(dm, "_deduplicate_queue", lambda: None)
    monkeypatch.setattr(dm, "_track_exists_in_library", lambda *a, **kw: False)
    return dm, w_db


def test_download_manager_cross_loop_and_drains_all_batches(tmp_path: Path, monkeypatch):
    dm, w_db = _make_dm(tmp_path, monkeypatch)
    try:
        # Enqueue 5 items while batch_size=2 -> must drain all 5 across 3 batches in 1 cycle
        with w_db.session_scope() as session:
            for i in range(5):
                session.add(
                    DownloadQueue(
                        sync_id=f"trk_{i}",
                        status=DownloadStatus.QUEUED.value,
                        echo_sync_track={"title": f"Song {i}", "artist_name": f"Artist {i}"},
                    )
                )

        fake_provider = SimpleNamespace(
            name="EchoSync.slskd",
            capabilities=SimpleNamespace(max_concurrency=2),
        )
        monkeypatch.setattr(dm, "_get_active_download_providers", lambda: [fake_provider])
        monkeypatch.setattr(dm, "_check_active_downloads", lambda: asyncio.sleep(0))

        processed_ids = []

        async def fake_execute(download_id, providers):
            processed_ids.append(download_id)
            with w_db.session_scope() as s:
                row = s.get(DownloadQueue, download_id)
                row.status = DownloadStatus.COMPLETED.value

        monkeypatch.setattr(dm, "_execute_waterfall_search_and_download", fake_execute)

        # Sequential fresh asyncio.run() loops must never fail or leave lock stuck
        asyncio.run(dm._process_queued_items())
        assert len(processed_ids) == 5

        asyncio.run(dm._process_queued_items())
        asyncio.run(dm._process_queued_items())
        assert not dm._processing_queue_thread_lock.locked()
    finally:
        w_db.dispose()


def test_download_manager_circuit_breaker_on_provider_unavailable(tmp_path: Path, monkeypatch):
    dm, w_db = _make_dm(tmp_path, monkeypatch)
    try:
        with w_db.session_scope() as session:
            for i in range(4):
                session.add(
                    DownloadQueue(
                        sync_id=f"trk_{i}",
                        status=DownloadStatus.QUEUED.value,
                        echo_sync_track={"title": f"Song {i}", "artist_name": f"Artist {i}"},
                    )
                )

        fake_provider = SimpleNamespace(
            name="EchoSync.slskd",
            capabilities=SimpleNamespace(max_concurrency=1),
        )
        monkeypatch.setattr(dm, "_get_active_download_providers", lambda: [fake_provider])

        async def fake_execute_unavailable(download_id, providers):
            raise ProviderUnavailableError("slskd daemon crashed")

        monkeypatch.setattr(dm, "_execute_waterfall_search_and_download", fake_execute_unavailable)

        asyncio.run(dm._process_queued_items())

        # All items must remain QUEUED (NOT FAILED), and backoff must be set
        with w_db.session_scope() as session:
            statuses = [r.status for r in session.query(DownloadQueue).all()]
        assert all(s == DownloadStatus.QUEUED.value for s in statuses)
        assert dm._provider_backoff_until > 0
    finally:
        w_db.dispose()


def test_check_active_downloads_preserves_downloading_when_provider_unreachable(tmp_path: Path, monkeypatch):
    dm, w_db = _make_dm(tmp_path, monkeypatch)
    try:
        with w_db.session_scope() as session:
            session.add(
                DownloadQueue(
                    sync_id="trk_active",
                    status=DownloadStatus.DOWNLOADING.value,
                    provider_id="peer|song.flac",
                    active_candidate_id="peer|song.flac",
                    echo_sync_track={"title": "Active Song", "artist_name": "Artist"},
                )
            )

        async def fake_status(pid):
            raise ProviderUnavailableError("slskd unreachable")

        fake_provider = SimpleNamespace(name="EchoSync.slskd", _async_get_download_status=fake_status)
        monkeypatch.setattr(dm, "_get_active_download_providers", lambda: [fake_provider])

        fail_calls = []

        async def fake_fail(*a, **kw):
            fail_calls.append(a)

        monkeypatch.setattr(dm, "_handle_active_download_failure", fake_fail)

        asyncio.run(dm._check_active_downloads())
        assert fail_calls == []
    finally:
        w_db.dispose()


@pytest.mark.asyncio
async def test_slskd_raises_provider_unavailable_on_disconnect_and_unreachable(monkeypatch):
    from plugins.EchoSync.slskd.client import SlskdProvider

    prov = SlskdProvider.__new__(SlskdProvider)
    prov.base_url = "http://localhost:5030"
    prov.api_key = "test"
    prov.download_path = Path(".")
    prov.min_search_interval_s = 0.0
    prov._last_connected_ok_ts = 0.0
    prov._loop_semaphores = __import__("weakref").WeakKeyDictionary()
    prov._loop_post_locks = __import__("weakref").WeakKeyDictionary()

    async def fake_req(method, endpoint, **kwargs):
        return None

    monkeypatch.setattr(prov, "_make_request", fake_req)

    with pytest.raises(ProviderUnavailableError):
        await prov._async_get_download_status("peer|track.flac")

    async def fake_disconnected():
        return False

    monkeypatch.setattr(prov, "_check_soulseek_connected", fake_disconnected)
    with pytest.raises(ProviderUnavailableError):
        await prov._do_async_search("test query")


def test_download_manager_evicts_cached_provider_on_reload_event(tmp_path: Path, monkeypatch):
    dm, w_db = _make_dm(tmp_path, monkeypatch)
    try:
        dm._active_providers[12345] = object()
        dm._on_plugin_lifecycle_event({"event": "PLUGIN_RELOADED", "plugin_id": 12345})
        assert 12345 not in dm._active_providers
    finally:
        w_db.dispose()


def test_plugin_recovery_watchdog_and_lazy_create_instance(tmp_path: Path, monkeypatch):
    from core.nexus_framework.plugin_loader import PluginLoader, PluginRegistry
    from core.plugins.sdk import compute_plugin_crc32
    from core.settings import config_manager
    from core.task_manager.models import PluginLifecycleState
    from core.task_manager.plugin_state import plugin_state_manager
    from database.config_database import ConfigDatabase

    plugins_dir = tmp_path / "plugins"
    author_dir = plugins_dir / "EchoSync" / "slskd"
    src_slskd = (Path(__file__).resolve().parents[2] / "plugins" / "EchoSync" / "slskd").resolve()
    shutil.copytree(src_slskd, author_dir)

    monkeypatch.setattr(config_manager, "get_plugins_dir", lambda: str(plugins_dir))
    monkeypatch.setattr(config_manager, "get_disabled_plugins", lambda: [])

    cfg_db = ConfigDatabase(str(tmp_path / "config.db"))
    pid = compute_plugin_crc32("echosync.slskd")
    cfg_db.register_service(
        name="EchoSync.slskd",
        service_type="download",
        description="slskd",
        absolute_install_path=str(author_dir),
        plugin_id=pid,
        version="2.5.0",
    )
    # Pre-grant manifest permissions in the isolated test DB so consent gate allows reload
    manifest_data = json.loads((author_dir / "manifest.json").read_text(encoding="utf-8"))
    perms = manifest_data.get("permissions", [])
    with cfg_db._open_connection() as conn:
        conn.execute(
            "UPDATE services SET granted_scopes=?, permissions=? WHERE plugin_id=?",
            (json.dumps(perms), json.dumps(perms), pid),
        )
        conn.commit()

    monkeypatch.setattr("database.config_database.get_config_database", lambda: cfg_db)

    PluginLoader._recovery_state.clear()
    PluginLoader._recovering_ids.clear()
    PluginRegistry.unregister(pid)
    plugin_state_manager.set_state("EchoSync.slskd", PluginLifecycleState.ERROR, "Simulated crash")

    try:
        # 1. Watchdog recovers unloaded/crashed plugin
        loader = PluginLoader(Path(__file__).resolve().parents[2])
        res = loader.recover_unloaded_plugins()
        assert pid in res["recovered"]
        assert PluginRegistry.get_plugin_class(pid) is not None

        # 2. Lazy on-demand recovery in create_instance()
        PluginRegistry.unregister(pid)
        inst = PluginRegistry.create_instance(pid)
        assert inst is not None
        assert PluginRegistry.get_plugin_class(pid) is not None

        # 3. Verify slskd/plugin.py _get_slskd_provider uses get_plugin cleanly
        from plugins.EchoSync.slskd.plugin import _get_slskd_provider

        prov = _get_slskd_provider()
        assert prov is not None
    finally:
        PluginRegistry.unregister(pid)
        PluginLoader._recovery_state.clear()
        PluginLoader._recovering_ids.clear()
        PluginLoader._ever_loaded_ids.discard(pid)
