"""Tests for single-pass audio integrity triage and user_overrides_cache."""

from pathlib import Path
from types import SimpleNamespace

from core.metadata.dsp import probe_physical_audio
from core.metadata.engine import MetadataResolutionEngine
from core.metadata.schemas import ResolutionRequest
from core.models import EchosyncTrack
from database.working_database import WorkingBase, WorkingDatabase


def test_single_pass_audio_analysis_reused_by_auto_importer(tmp_path: Path, monkeypatch):
    import echosync_core
    from services.auto_importer import AutoImportService

    audio_file = tmp_path / "test_track.flac"
    audio_file.write_bytes(b"fLaC" + b"\x00" * 128)

    call_count = {"analyze": 0}

    def fake_extract(path):
        return {
            "title": "Clean Track",
            "artist": "Clean Artist",
            "album": "Clean Album",
            "duration_ms": 200000,
            "channels": 2,
        }

    def fake_analyze(path, trim_silence=True, check_spectral=True):
        call_count["analyze"] += 1
        return {
            "fingerprint": "FP_SINGLE_PASS",
            "duration_seconds": 200.0,
            "pcm_hash": "hash123",
            "active_duration_ms": 200000,
            "sample_rate": 44100,
            "is_fake_lossless": False,
            "estimated_cutoff_hz": 22050.0,
            "high_freq_drop_db": 0.0,
            "has_interior_silence_dropout": False,
            "max_interior_silence_ms": 0,
            "decode_error_count": 0,
            "is_corrupt": False,
        }

    monkeypatch.setattr(echosync_core, "extract_metadata", fake_extract)
    monkeypatch.setattr(echosync_core, "analyze_and_fingerprint_audio", fake_analyze, raising=False)

    probed = probe_physical_audio(audio_file)
    assert probed.fingerprint == "FP_SINGLE_PASS"
    assert probed.extra_metadata["audio_analysis"]["is_fake_lossless"] is False
    assert call_count["analyze"] == 1

    # Now verify _verify_downloaded_file_against_intent reuses extra_metadata["audio_analysis"]
    svc = AutoImportService.__new__(AutoImportService)
    target = EchosyncTrack(
        raw_title="Clean Track",
        title="Clean Track",
        display_title="Clean Track",
        artist_name="Clean Artist",
        duration_ms=200000,
    )
    resolved = EchosyncTrack(
        raw_title="Clean Track",
        title="Clean Track",
        display_title="Clean Track",
        artist_name="Clean Artist",
        duration_ms=200000,
        confidence_score=0.95,
        resolution_method="acoustid",
        musicbrainz_id="mbid-123",
        extra_metadata=probed.extra_metadata,
    )

    ok, reason = svc._verify_downloaded_file_against_intent(
        audio_file, target, resolved
    )
    assert ok is True
    assert reason == "OK"
    assert call_count["analyze"] == 1


def test_manual_drop_integrity_triage_quarantine_and_strict(tmp_path: Path, monkeypatch):
    from core.settings import config_manager
    from services.auto_importer import AutoImportService

    flac_file = tmp_path / "fake.flac"
    flac_file.write_bytes(b"fLaC" + b"\x00" * 70000)

    corrupt_file = tmp_path / "corrupt.flac"
    corrupt_file.write_bytes(b"fLaC" + b"\x00" * 70000)

    svc = AutoImportService.__new__(AutoImportService)
    svc._recently_completed = {}
    svc._processing_lock = __import__("threading").Lock()
    svc._processing_files = set()
    svc._staged_unidentifiable = {}
    svc._get_auto_import_settings = lambda: (True, 0.7)
    svc._find_verifying_download_item = lambda p: None
    svc._is_importable_metadata = lambda d: True
    svc._cap_unimportable_confidence = lambda d, c: c
    svc._cleanup_empty_directories = lambda p: None

    review_calls = []
    svc.enhancer = SimpleNamespace(
        create_or_update_review_task=lambda path, reason, match_data=None, confidence_score=0.0: review_calls.append(
            (path, reason, match_data, confidence_score)
        )
    )
    svc.finalize_import = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Should not auto-import"))

    fake_res = EchosyncTrack(
        raw_title="Song",
        title="Song",
        display_title="Song",
        artist_name="Artist",
        confidence_score=0.99,
        resolution_method="acoustid",
        extra_metadata={
            "audio_analysis": {
                "is_corrupt": False,
                "is_fake_lossless": True,
                "estimated_cutoff_hz": 16000.0,
                "high_freq_drop_db": 42.0,
                "has_interior_silence_dropout": False,
            }
        },
    )
    svc.engine = SimpleNamespace(resolve_track=lambda req: fake_res)

    monkeypatch.setattr(config_manager, "get", lambda k, default=None: "quarantine" if k == "import.integrity_triage_policy" else default)
    monkeypatch.setattr("os.path.getmtime", lambda p: 0.0)  # bypass 4s cool-off

    stats = svc.process_batch([flac_file])
    assert stats["pending_review"] == 1
    assert stats["imported"] == 0
    assert len(review_calls) == 1
    assert review_calls[0][2]["integrity_warning"]["code"] == "FAKE_LOSSLESS"

    # Strict mode auto-purges CORRUPT_AUDIO via Gatekeeper
    deleted = []
    monkeypatch.setattr(
        "core.io_gatekeeper.Gatekeeper.authorize_and_execute",
        lambda payload: deleted.append(payload),
    )
    corrupt_res = EchosyncTrack(
        raw_title="Bad",
        title="Bad",
        display_title="Bad",
        artist_name="Artist",
        confidence_score=0.99,
        resolution_method="acoustid",
        extra_metadata={"audio_analysis": {"is_corrupt": True, "decode_error_count": 3}},
    )
    svc.engine = SimpleNamespace(resolve_track=lambda req: corrupt_res)
    monkeypatch.setattr(config_manager, "get", lambda k, default=None: "strict" if k == "import.integrity_triage_policy" else default)

    stats2 = svc.process_batch([corrupt_file])
    assert stats2["failed"] == 1
    assert len(deleted) == 1
    assert deleted[0]["operation"] == "delete"


def test_user_overrides_cache_and_waterfall_short_circuit(tmp_path: Path, monkeypatch):
    import echosync_core

    w_db = WorkingDatabase(str(tmp_path / "working.db"))
    WorkingBase.metadata.create_all(w_db.engine)
    try:
        w_db.upsert_user_override(
            chromaprint="FP_OVERRIDE_123",
            duration_seconds=185,
            title="Admin Overridden Title",
            artist="Admin Overridden Artist",
            album="Admin Album",
            musicbrainz_id="mbid-override-1",
            source="manual_review",
        )

        # Exact match
        hit = w_db.find_user_override("FP_OVERRIDE_123", 185)
        assert hit is not None
        assert hit["title"] == "Admin Overridden Title"
        assert hit["artist"] == "Admin Overridden Artist"

        # Near-match via compare_chromaprints
        monkeypatch.setattr(echosync_core, "compare_chromaprints", lambda a, b: 0.95)
        near_hit = w_db.find_user_override("FP_SLIGHT_VARIANT", 186)
        assert near_hit is not None
        assert near_hit["musicbrainz_id"] == "mbid-override-1"

        # Waterfall short-circuits at Stage 1.5 without calling AcoustID
        audio_file = tmp_path / "override.mp3"
        audio_file.write_bytes(b"ID3" + b"\x00" * 128)

        monkeypatch.setattr("database.working_database.get_working_database", lambda: w_db)
        monkeypatch.setattr(
            echosync_core,
            "extract_metadata",
            lambda p: {"title": "Wrong Tag", "artist": "Wrong Artist", "duration_ms": 185000, "channels": 2},
        )
        monkeypatch.setattr(
            echosync_core,
            "analyze_and_fingerprint_audio",
            lambda p, trim_silence=True, check_spectral=False: {
                "fingerprint": "FP_OVERRIDE_123",
                "duration_seconds": 185.0,
                "is_corrupt": False,
                "is_fake_lossless": False,
                "has_interior_silence_dropout": False,
            },
            raising=False,
        )

        engine = MetadataResolutionEngine(
            acoustid_provider=SimpleNamespace(
                lookup=lambda *a, **kw: (_ for _ in ()).throw(AssertionError("AcoustID must not be called"))
            )
        )
        resolved = engine.resolve_track(ResolutionRequest(media_id="med_1", file_path=audio_file))
        assert resolved.resolution_method == "user_override"
        assert resolved.title == "Admin Overridden Title"
        assert resolved.artist_name == "Admin Overridden Artist"
        assert resolved.musicbrainz_id == "mbid-override-1"
        assert resolved.confidence_score == 1.0
    finally:
        w_db.dispose()
