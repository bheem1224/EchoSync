"""Tests for DownloadManager resilience (drain, cross-loop lock, circuit breaker) and PluginLoader crash recovery."""

import asyncio
import json
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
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


@pytest.mark.asyncio
async def test_transfer_disappeared_recovers_file_on_disk_to_verifying(tmp_path: Path, monkeypatch):
    from core.database.models.working import DownloadQueue, DownloadStatus

    dm, w_db = _make_dm(tmp_path, monkeypatch)
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    completed_file = dl_dir / "Artist - Track.flac"
    completed_file.write_bytes(b"fLaC" + b"\x00" * 128)

    try:
        with w_db.session_scope() as s:
            s.add(
                DownloadQueue(
                    id=501,
                    status=DownloadStatus.DOWNLOADING.value,
                    active_candidate_id="peer1|Music\\Artist - Track.flac",
                    plugin_id="EchoSync.slskd",
                    echo_sync_track={"title": "Track", "artist_name": "Artist"},
                )
            )
            s.commit()

        prov = MagicMock()
        prov.name = "slskd"
        prov.download_path = dl_dir
        prov._async_get_download_status = AsyncMock(return_value=None)
        monkeypatch.setattr(dm, "_get_active_download_providers", lambda: [prov])
        monkeypatch.setattr(dm, "_track_exists_in_library", lambda *a, **kw: False)

        await dm._check_active_downloads()

        with w_db.session_scope() as s:
            row = s.get(DownloadQueue, 501)
            assert row is not None
            assert row.status == DownloadStatus.VERIFYING.value
            assert row.echo_sync_track.get("downloaded_file_path") == str(completed_file)
    finally:
        w_db.dispose()


@pytest.mark.asyncio
async def test_transfer_disappeared_recovers_library_match_to_completed(tmp_path: Path, monkeypatch):
    from core.database.models.working import DownloadQueue, DownloadStatus

    dm, w_db = _make_dm(tmp_path, monkeypatch)
    try:
        with w_db.session_scope() as s:
            s.add(
                DownloadQueue(
                    id=502,
                    status=DownloadStatus.DOWNLOADING.value,
                    active_candidate_id="peer2|Music\\Already Imported.flac",
                    plugin_id="EchoSync.slskd",
                    echo_sync_track={"title": "Already Imported", "artist_name": "Artist"},
                )
            )
            s.commit()

        prov = MagicMock()
        prov.name = "slskd"
        prov.download_path = tmp_path / "empty_downloads"
        prov._async_get_download_status = AsyncMock(return_value=None)
        monkeypatch.setattr(dm, "_get_active_download_providers", lambda: [prov])
        monkeypatch.setattr(dm, "_track_exists_in_library", lambda *a, **kw: True)

        await dm._check_active_downloads()

        with w_db.session_scope() as s:
            row = s.get(DownloadQueue, 502)
            assert row is not None
            assert row.status == DownloadStatus.COMPLETED.value
    finally:
        w_db.dispose()


@pytest.mark.asyncio
async def test_slskd_status_lookup_case_insensitive_and_disk_fallback(tmp_path: Path, monkeypatch):
    from plugins.EchoSync.slskd.client import SlskdProvider

    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    disk_file = dl_dir / "Song.flac"
    disk_file.write_bytes(b"fLaC" + b"\x00" * 64)

    prov = object.__new__(SlskdProvider)
    prov.base_url = "http://localhost:5030"
    prov.download_path = dl_dir

    # 1. Case-insensitive username & slash-normalized filename match
    monkeypatch.setattr(
        prov,
        "_make_request",
        AsyncMock(
            return_value=[
                {
                    "username": "PeerAlpha",
                    "directories": [
                        {
                            "files": [
                                {
                                    "filename": "Music/Artist/Song.flac",
                                    "state": "Completed, Succeeded",
                                    "percentComplete": 100,
                                }
                            ]
                        }
                    ],
                }
            ]
        ),
    )
    res1 = await prov._async_get_download_status("peeralpha|Music\\Artist\\Song.flac")
    assert res1 is not None
    assert res1["status"] == "complete"

    # 2. Pruned from slskd transfers list, but file exists on disk -> still complete
    monkeypatch.setattr(prov, "_make_request", AsyncMock(return_value=[]))
    res2 = await prov._async_get_download_status("peeralpha|Music\\Artist\\Song.flac")
    assert res2 is not None
    assert res2["status"] == "complete"
    assert res2["file_path"] == str(disk_file)


def test_auto_importer_download_file_ready_nudges_scan(monkeypatch):
    from core.task_manager.task_queue import job_queue
    from services.auto_importer import AutoImportService

    svc = object.__new__(AutoImportService)
    triggered = []
    monkeypatch.setattr(job_queue, "_running", True, raising=False)
    monkeypatch.setattr(job_queue, "_jobs", {"auto_import_scan": object()}, raising=False)
    monkeypatch.setattr(
        job_queue,
        "trigger_job_by_name",
        lambda name, params=None: triggered.append((name, params)),
    )

    svc._on_download_file_ready({"task_id": 123, "file_path": "/downloads/track.flac"})
    assert triggered == [("auto_import_scan", {"force_scan": True})]


def test_request_manager_max_retries_one_prevents_duplicate_post(monkeypatch):
    from core.request_manager import HttpError, RateLimitConfig, RequestManager, RetryConfig

    calls = []

    class FakeSession:
        def request(self, method, url, timeout=15, **kwargs):
            calls.append((method, url))
            raise TimeoutError("simulated read timeout")

    rm = RequestManager(
        provider="slskd",
        session_factory=FakeSession,
        retry=RetryConfig(max_retries=3, base_backoff=0.0, max_backoff=0.0),
        rate=RateLimitConfig(requests_per_second=0.0),
    )
    with pytest.raises(HttpError):
        rm.request("POST", "http://localhost:5030/api/v0/searches", json={"searchText": "NEXZ loco"}, max_retries=1)

    assert len(calls) == 1


@pytest.mark.asyncio
async def test_slskd_search_sends_client_uuid_and_cleans_up_on_failed_post(monkeypatch):
    from plugins.EchoSync.slskd.client import SlskdProvider

    prov = object.__new__(SlskdProvider)
    prov.base_url = "http://localhost:5030"
    prov.min_search_interval_s = 0.0
    prov._last_search_post_ts = 0.0
    prov._last_connected_ok_ts = 1e12
    prov._last_stale_sweep_ts = 1e12
    prov._in_flight_search_ids = set()

    recorded = []

    async def fake_make_request(method, endpoint, **kwargs):
        recorded.append((method, endpoint, kwargs))
        if method == "POST" and endpoint == "searches":
            return None
        return {}

    monkeypatch.setattr(prov, "_check_soulseek_connected", AsyncMock(return_value=True))
    monkeypatch.setattr(prov, "_make_request", fake_make_request)

    with pytest.raises(ProviderUnavailableError):
        await prov._do_async_search("NEXZ loco", timeout=10)

    posts = [r for r in recorded if r[0] == "POST" and r[1] == "searches"]
    deletes = [r for r in recorded if r[0] == "DELETE" and r[1].startswith("searches/")]
    assert len(posts) == 1
    assert posts[0][2].get("max_retries") == 1
    sent_uuid = posts[0][2]["json"]["id"]
    assert len(deletes) == 1
    assert deletes[0][1] == f"searches/{sent_uuid}"
    assert sent_uuid not in prov._in_flight_search_ids


@pytest.mark.asyncio
async def test_slskd_search_aborts_immediately_on_404_poll(monkeypatch):
    from core.request_manager import HttpError
    from plugins.EchoSync.slskd.client import SlskdProvider

    prov = object.__new__(SlskdProvider)
    prov.base_url = "http://localhost:5030"
    prov.min_search_interval_s = 0.0
    prov._last_search_post_ts = 0.0
    prov._last_connected_ok_ts = 1e12
    prov._last_stale_sweep_ts = 1e12
    prov._in_flight_search_ids = set()

    calls = []

    async def fake_make_request(method, endpoint, **kwargs):
        calls.append((method, endpoint))
        if method == "POST" and endpoint == "searches":
            return {"id": kwargs["json"]["id"]}
        if method == "GET" and endpoint.startswith("searches/") and not endpoint.endswith("/responses"):
            raise HttpError("HTTP 404", status=404)
        return []

    monkeypatch.setattr(prov, "_check_soulseek_connected", AsyncMock(return_value=True))
    monkeypatch.setattr(prov, "_make_request", fake_make_request)
    monkeypatch.setattr("plugins.EchoSync.slskd.client.asyncio.sleep", AsyncMock())

    res = await prov._do_async_search("Fast Lane", timeout=60)
    assert res == []
    # Never polled /responses and never looped a second GET /searches/{id}
    assert not any(ep.endswith("/responses") for _, ep in calls)
    assert sum(1 for m, ep in calls if m == "GET" and ep.startswith("searches/")) == 1


@pytest.mark.asyncio
async def test_slskd_cleanup_preserves_in_flight_and_deletes_ended_orphans(monkeypatch):
    from plugins.EchoSync.slskd.client import SlskdProvider

    prov = object.__new__(SlskdProvider)
    prov.base_url = "http://localhost:5030"
    prov._in_flight_search_ids = {"active-sibling-1", "ended-sibling-2"}

    deleted = []

    async def fake_make_request(method, endpoint, **kwargs):
        if method == "GET" and endpoint == "searches":
            return [
                {"id": "active-sibling-1", "state": "InProgress"},
                {"id": "ended-sibling-2", "state": "Completed, TimedOut"},
                {"id": "orphan-3", "state": "InProgress"},
            ]
        if method == "DELETE":
            deleted.append(endpoint)
            return {}
        return None

    monkeypatch.setattr(prov, "_make_request", fake_make_request)
    count = await prov._cleanup_all_searches(include_active=False)
    assert count == 2
    assert "searches/active-sibling-1" not in deleted
    assert "searches/ended-sibling-2" in deleted
    assert "searches/orphan-3" in deleted
