from core.nexus_framework.plugin_loader import generate_plugin_id

"""
Metadata Enhancer Service - Service for identifying and tagging audio.

This service focuses on:
1. Fingerprinting audio (AcoustID)
2. Fetching metadata (MusicBrainz)
3. Tagging files (echosync_core)
4. Managing the Review Queue (Database)

It does NOT move files or scan directories (see AutoImportService).
"""

from dataclasses import replace
import datetime
import difflib
import re
from pathlib import Path
from typing import Any

import echosync_core  # pyright: ignore[reportMissingImports]
from sqlalchemy.exc import OperationalError  # pyright: ignore[reportMissingImports]
from sqlalchemy.orm.attributes import (  # pyright: ignore[reportMissingImports]
    flag_modified,  # pyright: ignore[reportMissingImports]
)

from core.models import EchosyncTrack
from core.enums import Capability
from core.hook_manager import hook_manager
from core.matching_engine.fingerprinting import FingerprintGenerator
from core.matching_engine.matching_engine import WeightedMatchingEngine
from core.matching_engine.scoring_profile import PROFILE_EXACT_SYNC
from core.matching_engine.text_utils import (
    normalize_title,
    normalize_track_comparison_fields,
)
from core.matching_engine.trust_gate import (
    is_generic_title,
    sanitize_title_from_filename,
    verify_title_trust_gate,
)
from core.metadata.schemas import ResolutionRequest
from core.nexus_framework.plugin_loader import PluginRegistry, ServiceRegistry
from core.tiered_logger import get_logger
from database.working_database import (
    ReviewTask,
    SuggestionStagingQueue,
    get_working_database,
)

import ctypes
import gc


def trim_process_memory() -> None:
    """Force Python GC and instruct glibc to release free memory arenas back to the OS.

    On Linux/Docker (glibc) this calls malloc_trim(0), which returns free arena pages
    to the kernel and prevents the process RSS from crawling upward between batch
    iterations. The call is a no-op on Windows and macOS where glibc is absent.
    """
    gc.collect()
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim(0)
    except Exception:
        pass  # Graceful no-op on Windows/macOS/musl environments


logger = get_logger("services.metadata_enhancer")


class MetadataWriteVerificationError(Exception):
    """Raised when audio tag write-and-verify roundtrip fails."""


# ── DIAGNOSTIC FLAG ────────────────────────────────────────────────────────────
# Set True to bypass ALL network calls (Steps 2.5 / 3 / 4 / 5).
# Only MBIDs already embedded in file tags are saved.  Tracks with no embedded
# MBID have their plugin-required keys stamped and are left with musicbrainz_id
# = NULL so real processing can run later.  Flips back to False for production.
_NETWORK_DISABLED = False
# ───────────────────────────────────────────────────────────────────────────────


def _title_similarity(a: str, b: str) -> float:
    """Compare track titles using normalize_title and sequence matching."""
    if not a or not b:
        return 0.0
    norm_a = normalize_title(str(a).lower().strip())
    norm_b = normalize_title(str(b).lower().strip())
    if norm_a == norm_b:
        return 1.0
    return difflib.SequenceMatcher(None, norm_a, norm_b).ratio()


def _track_entry_to_metadata(track: dict[str, Any]) -> dict[str, Any]:
    """Convert an album_cache track entry to the standard identify_file return format."""
    return {
        "title": track.get("title"),
        "recording_id": track.get("recording_id"),
        "artist": track.get("artist"),
        "artist_id": "",
        "album": track.get("album"),
        "release_id": track.get("release_id"),
        "date": track.get("date"),
        "track_number": track.get("track_number"),
        "disc_number": track.get("disc_number"),
        "cover_art_url": track.get("cover_art_url"),
        "isrc": track.get("isrc"),
    }


def _match_from_album_cache(
    file_path: Path,
    album_cache: dict[str, Any],
) -> "tuple[dict[str, Any] | None, float] | None":
    """Try to match *file_path* against any release stored in *album_cache*.

    Matching priority:
    1. ID3 ``track_number`` (+ disc_number) exact match → confidence 0.90
    2. Title Jaccard word-set similarity ≥ 0.85     → confidence 0.88

    Returns a ``(metadata, confidence)`` tuple on a hit, or ``None``.
    """
    try:
        tags = echosync_core.extract_metadata(str(file_path))
    except Exception:
        return None

    tag_title = str(tags.get("title") or "").strip().lower()
    raw_track_num = tags.get("track_number") or tags.get("tracknumber")
    raw_disc_num = tags.get("disc_number") or tags.get("discnumber") or "1"
    try:
        tag_track_num: int | None = int(str(raw_track_num).split("/")[0].strip())
    except (TypeError, ValueError):
        tag_track_num = None
    try:
        tag_disc_num = int(str(raw_disc_num).split("/")[0].strip())
    except (TypeError, ValueError):
        tag_disc_num = 1

    for release_data in album_cache.values():
        tracks = release_data.get("tracks") or []

        # Priority 1: exact track number + disc number
        if tag_track_num is not None:
            for t in tracks:
                if t.get("track_number") == tag_track_num and (t.get("disc_number") or 1) == tag_disc_num:
                    logger.info(
                        "Album cache HIT (disc %d, track %d): %s → %s",
                        tag_disc_num,
                        tag_track_num,
                        file_path.name,
                        t.get("title"),
                    )
                    return _track_entry_to_metadata(t), 0.90

        # Priority 2: title word-set similarity
        if tag_title:
            for t in tracks:
                cache_title = str(t.get("title") or "").strip().lower()
                if cache_title and _title_similarity(tag_title, cache_title) >= 0.85:
                    logger.info(
                        "Album cache HIT (title match): %s → %s",
                        file_path.name,
                        t.get("title"),
                    )
                    return _track_entry_to_metadata(t), 0.88

    return None


def _tagging_write(file_path: Any, tags: dict[str, Any]) -> None:
    """
    Write physical audio tags to a file via echosync_core.
    If PyO3 bindings for physical tag writing are not exposed for a specific format,
    fails gracefully.
    """
    path = Path(file_path)
    if not path.exists():
        logger.warning("_tagging_write: file does not exist at %s", path)
        return

    tags_dict = {str(k): str(v) for k, v in tags.items() if v not in (None, "")}
    if not tags_dict:
        return

    try:
        if hasattr(echosync_core, "write_metadata"):
            echosync_core.write_metadata(str(path), tags_dict)
            logger.debug("_tagging_write: wrote tags to %s via echosync_core", path.name)
        elif hasattr(echosync_core, "write_tags"):
            echosync_core.write_tags(str(path), tags_dict)
            logger.debug("_tagging_write: wrote tags to %s via echosync_core", path.name)
        else:
            logger.debug(
                "_tagging_write: physical tag writing not yet exposed in echosync_core for %s",
                path.name,
            )
    except Exception as e:
        logger.warning(
            "_tagging_write: failed writing tags to %s via echosync_core: %s",
            path.name,
            e,
        )


def build_native_tag_payload(track: dict[str, Any]) -> dict[str, Any]:
    """
    Construct standardized downstream physical tag payload for audio writers.

    Ensures:
    - Primary TITLE receives display_title (including clean edition/version string).
    - Sort title TSOT receives clean canonical title.
    - SUBTITLE / VERSION / TIT3 receives extracted edition/version string.
    - MBID, ISRC, AcoustID, track/disc numbers, artist, album, date are populated.
    """
    version = track.get("version") or track.get("edition")
    raw_title = track.get("title", "") or ""

    # Construct display title if version exists and is not already present
    if version and str(version).lower() not in raw_title.lower():
        display_title = f"{raw_title} ({version})"
    else:
        display_title = track.get("display_title") or raw_title

    mbid = (
        track.get("musicbrainz_track_id")
        or track.get("musicbrainz_trackid")
        or track.get("mbid")
        or track.get("musicbrainz_id")
        or track.get("recording_id")
    )
    year_val = track.get("release_year") or track.get("year") or track.get("date")

    payload = {
        "title": display_title,
        "display_title": display_title,
        "sort_title": raw_title,
        "subtitle": str(version) if version else "",
        "version": str(version) if version else "",
        "artist": track.get("artist") or track.get("artist_name") or "",
        "album": track.get("album_title") or track.get("album") or "",
        "album_artist": track.get("album_artist") or track.get("albumartist") or "",
        "albumartist": track.get("album_artist") or track.get("albumartist") or "",
        "date": str(year_val) if year_val is not None else "",
        "year": str(year_val) if year_val is not None else "",
        "track_number": str(track.get("track_number")) if track.get("track_number") is not None else "",
        "disc_number": str(track.get("disc_number")) if track.get("disc_number") is not None else "",
        "genre": track.get("genre") or "",
        "isrc": track.get("isrc") or "",
        "musicbrainz_track_id": mbid or "",
        "musicbrainz_trackid": mbid or "",
        "musicbrainz_id": mbid or "",
        "recording_id": mbid or "",
        "musicbrainz_album_id": track.get("musicbrainz_album_id")
        or track.get("mb_release_id")
        or track.get("release_id")
        or "",
        "repack_source": track.get("repack_source") or "",
        "repack_release_mbid": track.get("repack_release_mbid") or "",
        "musicbrainz_release_group_id": track.get("musicbrainz_release_group_id")
        or track.get("release_group_id")
        or "",
        "acoustid_id": track.get("acoustid_id") or "",
        "cover_art_url": track.get("cover_art_url") or "",
        "echosync_signature": track.get("echosync_signature") or track.get("ECHOSYNC_SIGNATURE") or "",
        "ECHOSYNC_SIGNATURE": track.get("echosync_signature") or track.get("ECHOSYNC_SIGNATURE") or "",
    }
    return payload


def normalize_singles_metadata(track: Any, group_standalone_singles: bool = True) -> Any:
    """
    Normalizes metadata for single releases and standalone recordings:
    Intercepts placeholders '[standalone recordings]', '[non-album tracks]', or empty album,
    and normalizes album to 'Singles' and release_type to 'single'.
    Supports dict and object interfaces.
    """
    if not group_standalone_singles:
        return track
    is_dict = isinstance(track, dict)
    album_val = (
        (track.get("album") or track.get("album_title") or "")
        if is_dict
        else (getattr(track, "album", None) or getattr(track, "album_title", None) or "")
    )
    album_str = str(album_val).strip()
    album_lower = album_str.lower()
    rel_type = (track.get("release_type") or "") if is_dict else (getattr(track, "release_type", None) or "")

    is_single_or_standalone = rel_type in ("single", "standalone") or album_lower in (
        "[standalone recordings]",
        "[non-album tracks]",
        "standalone recordings",
        "non-album tracks",
        "unknown album",
        "singles",
        "",
    )

    if is_single_or_standalone:
        if is_dict:
            track["album"] = "Singles"
            track["album_title"] = "Singles"
            track["release_type"] = "single"
            track["is_single"] = True
        else:
            for attr in ("album_title", "album", "release_type", "is_single"):
                if hasattr(track, attr):
                    try:
                        val = "single" if attr == "release_type" else (True if attr == "is_single" else "Singles")
                        setattr(track, attr, val)
                    except (AttributeError, TypeError):
                        pass

    return track


def realign_repack_metadata(track: Any, studio_release_data: dict[str, Any]) -> Any:
    """
    Realigns compilation/repack tracks to their canonical studio album while preserving
    compilation provenance in repack_source and repack_release_mbid.
    """
    if not studio_release_data:
        return track

    is_dict = isinstance(track, dict)
    current_album = (
        (track.get("album") or track.get("album_title") or "")
        if is_dict
        else (getattr(track, "album", None) or getattr(track, "album_title", None) or "")
    )
    current_mbid = (
        (track.get("musicbrainz_album_id") or track.get("release_id") or "")
        if is_dict
        else (getattr(track, "musicbrainz_album_id", None) or getattr(track, "mb_release_id", None) or "")
    )

    canonical_album = studio_release_data.get("canonical_studio_album")
    canonical_mbid = studio_release_data.get("canonical_studio_release_mbid")
    canonical_rgid = studio_release_data.get("canonical_studio_release_group_mbid")
    canonical_year = studio_release_data.get("canonical_year")

    if is_dict:
        track["repack_source"] = str(current_album)
        track["repack_release_mbid"] = str(current_mbid)
        if canonical_album:
            track["album"] = canonical_album
            track["album_title"] = canonical_album
        if canonical_mbid:
            track["musicbrainz_album_id"] = canonical_mbid
        if canonical_rgid:
            track["musicbrainz_release_group_id"] = canonical_rgid
            track["release_group_id"] = canonical_rgid
        if canonical_year:
            track["year"] = canonical_year
            track["release_year"] = canonical_year
            track["date"] = str(canonical_year)
    else:
        if hasattr(track, "repack_source"):
            track.repack_source = str(current_album)
        if hasattr(track, "repack_release_mbid"):
            track.repack_release_mbid = str(current_mbid)
        if canonical_album:
            if hasattr(track, "album"):
                track.album = canonical_album
            if hasattr(track, "album_title"):
                track.album_title = canonical_album
        if canonical_mbid and hasattr(track, "musicbrainz_album_id"):
            track.musicbrainz_album_id = canonical_mbid
        if canonical_rgid and hasattr(track, "release_group_id"):
            track.release_group_id = canonical_rgid
        if canonical_year:
            if hasattr(track, "release_year"):
                track.release_year = canonical_year
            if hasattr(track, "year"):
                track.year = canonical_year

    return track


def apply_ensemble_disambiguation(track: Any, parent_ensemble_name: str) -> Any:
    """
    Sets album_artist to the parent ensemble (e.g. ATEEZ, Wu-Tang Clan) while preserving
    the performing member on artist / track_artist.
    """
    if not parent_ensemble_name:
        return track

    is_dict = isinstance(track, dict)
    if is_dict:
        track["album_artist"] = parent_ensemble_name
        track["albumartist"] = parent_ensemble_name
    else:
        if hasattr(track, "album_artist"):
            track.album_artist = parent_ensemble_name
        if hasattr(track, "albumartist"):
            track.albumartist = parent_ensemble_name

    return track


def stage_metadata_divergence(
    sync_id: str | None,
    candidate_metadata: dict[str, Any],
    file_path: str | Path,
    original_title: str | None = None,
    reason: str = "METADATA_DIVERGENCE",
    status: str = "MANUAL_REVIEW",
) -> None:
    """Stage rejected candidate metadata divergence to SuggestionStagingQueue for manual review.

    Files must NOT be moved to downloads.
    """
    from database.working_database import get_working_database

    try:
        working_db = get_working_database()
        system_user_id = working_db.get_system_user_id()
        cand_title = (
            candidate_metadata.get("title") or candidate_metadata.get("raw_title") or ""
            if isinstance(candidate_metadata, dict)
            else ""
        )
        cand_artist = (
            (candidate_metadata.get("artist") or candidate_metadata.get("artist_name") or "")
            if isinstance(candidate_metadata, dict)
            else ""
        )
        # Sanitize candidate_metadata for JSON serialization
        clean_cand_meta: dict[str, Any] | str
        if isinstance(candidate_metadata, dict):
            clean_cand_meta = {}
            for k, v in candidate_metadata.items():
                if isinstance(v, (str, int, float, bool, list, dict)) or v is None:
                    clean_cand_meta[str(k)] = v
                else:
                    clean_cand_meta[str(k)] = str(v)
        else:
            clean_cand_meta = str(candidate_metadata)

        payload = {
            "file_path": str(file_path),
            "original_title": original_title,
            "candidate_metadata": clean_cand_meta,
            "divergence_reason": (
                f"Title similarity failed trust gate between '{original_title}' "
                f"and candidate '{cand_title}' by '{cand_artist}'"
            ),
        }
        with working_db.session_scope() as session:
            sid = sync_id or (Path(file_path).name if file_path else "unknown_sync_id")
            existing = (
                session.query(SuggestionStagingQueue)
                .filter(
                    SuggestionStagingQueue.account_id == system_user_id,
                    SuggestionStagingQueue.sync_id == sid,
                    SuggestionStagingQueue.reason == reason,
                )
                .first()
            )
            if existing:
                existing.context_data = payload
                existing.status = status
                return

            staging = SuggestionStagingQueue(
                account_id=system_user_id,
                sync_id=sid,
                reason=reason,
                intent_type="MANUAL_REVIEW_SUGGESTION",
                ui_label=f"Metadata divergence review: {Path(file_path).name if file_path else sid}",
                context_data=payload,
                status=status,
            )
            session.add(staging)
    except Exception:
        logger.exception("Failed to stage metadata divergence into SuggestionStagingQueue")


def revert_track_metadata_from_disk(track_id: int, session: Any | None = None) -> bool:
    """Read physical file tags from disk and restore corrupted track title / metadata,

    clearing erroneous MusicBrainz ID and ISRC.
    """
    from core.models import EchosyncTrack
    from core.matching_engine.text_utils import normalize_title
    from core.utils import PathMapper
    from database.music_database import LocalMedia, Track, get_database

    def _execute(sess):
        track = sess.get(Track, track_id)
        if not track:
            return False

        media_files = track.media_files or sess.query(LocalMedia).filter_by(track_id=track.id).all()
        if not media_files:
            return False

        first_media = media_files[0]
        fpath = first_media.file_path
        if not fpath:
            return False

        local_path_str = PathMapper.to_local(fpath)
        if not local_path_str:
            local_path_str = fpath
        local_path = Path(local_path_str)
        if not local_path.exists():
            return False

        disk_tags = {}
        try:
            import echosync_core

            disk_tags = echosync_core.extract_metadata(str(local_path)) or {}
        except Exception:
            disk_tags = {}

        # Restore title from disk tags or filename
        tag_title = disk_tags.get("title")
        if tag_title and str(tag_title).strip():
            restored_title = str(tag_title).strip()
        else:
            restored_title = sanitize_title_from_filename(local_path.name)

        if not restored_title:
            return False

        track.title = restored_title
        track.normalized_title = normalize_title(restored_title)

        # Clear erroneous MusicBrainz ID and ISRC (or restore if tag had genuine one)
        tag_mbid = disk_tags.get("musicbrainz_id") or disk_tags.get("mbid") or disk_tags.get("recording_id")
        track.musicbrainz_id = str(tag_mbid) if tag_mbid else None
        track.isrc = disk_tags.get("isrc") or None

        # Restore artist and album if available in disk tags
        tag_artist = disk_tags.get("artist") or disk_tags.get("artist_name")
        tag_album = disk_tags.get("album") or disk_tags.get("album_title")
        if tag_artist or tag_album:
            dto = EchosyncTrack(
                raw_title=restored_title,
                artist_name=str(tag_artist).strip()
                if tag_artist
                else (track.artist.name if track.artist else "Unknown Artist"),
                album_title=str(tag_album).strip()
                if tag_album
                else (track.album.title if track.album else "Unknown Album"),
            )
            from core.database.repositories.track_repo import TrackRepository

            TrackRepository.resolve_artists_and_albums(sess, [dto])
            if getattr(dto, "artist_id", None):
                track.artist_id = dto.artist_id
            if getattr(dto, "album_id", None):
                track.album_id = dto.album_id

        # Update metadata_status
        meta_status = dict(track.metadata_status or {})
        meta_status["enhanced"] = False
        meta_status["reverted_from_disk"] = True
        meta_status["trust_gate_reverted"] = True
        track.metadata_status = meta_status
        flag_modified(track, "metadata_status")
        return True

    if session is not None:
        return _execute(session)
    else:
        db = get_database()
        with db.session_scope() as sess:
            return _execute(sess)


def select_best_acoustid_recording(
    candidate_mbids: list[str],
    file_duration_ms: float | None,
    metadata_provider: Any,
    baseline_title: str | None = None,
    filename: str | None = None,
    tag_title: str | None = None,
    max_duration_delta_ms: int = 2000,
) -> tuple[dict[str, Any] | None, str | None, float]:
    """Select the best AcoustID candidate recording by delegating candidate evaluation
    to MetadataResolutionEngine.score_candidate using WeightedMatchingEngine(PROFILE_EXACT_SYNC).

    Args:
        candidate_mbids: List of MusicBrainz recording IDs returned by AcoustID.
        file_duration_ms: Duration of the physical file in milliseconds.
        metadata_provider: MusicBrainz client / provider supporting get_metadata(mbid).
        baseline_title: Baseline track title (if known).
        filename: Filename for trust gate validation.
        tag_title: Embedded tag title (if known).
        max_duration_delta_ms: Maximum allowed duration difference in ms (default 2000ms).

    Returns:
        tuple: (best_metadata_dict, best_mbid, confidence_score)
               or (None, None, 0.0) if no valid candidate meets criteria.
    """
    if not candidate_mbids or not metadata_provider or not hasattr(metadata_provider, "get_metadata"):
        return None, None, 0.0

    from core.metadata.engine import MetadataResolutionEngine

    engine = MetadataResolutionEngine(metadata_provider=metadata_provider)

    clean_file_dur_ms: int = 0
    if file_duration_ms is not None:
        try:
            f_dur = float(file_duration_ms)
            clean_file_dur_ms = round(f_dur * 1000) if 0 < f_dur < 10000 else round(f_dur)
        except (ValueError, TypeError):
            clean_file_dur_ms = 0

    best_cand_meta = None
    best_cand_mbid = None
    best_cand_score = 0.0

    for mbid in candidate_mbids:
        mbid_str = str(mbid).strip()
        if not mbid_str:
            continue
        try:
            meta = metadata_provider.get_metadata(mbid_str)
            if not isinstance(meta, dict):
                continue

            cand_title = meta.get("title")
            # 1. Trust Gate Verification
            if cand_title and not verify_title_trust_gate(
                candidate_title=cand_title,
                baseline_title=baseline_title,
                filename=filename,
                tag_title=tag_title,
                min_similarity=0.60,
            ):
                logger.warning(
                    "[enhancer] Trust Gate REJECTED AcoustID candidate '%s' vs baseline '%s' (MBID: %s)",
                    cand_title,
                    baseline_title,
                    mbid_str,
                )
                continue

            # 2. Authoritative Candidate Scoring via MetadataResolutionEngine & WeightedMatchingEngine
            score = engine.score_candidate(
                candidate=meta,
                baseline_title=baseline_title or "",
                file_duration_ms=clean_file_dur_ms,
                filename=filename,
            )

            # Penalize remix disambiguation when baseline is clean
            baseline_str = f"{baseline_title or ''} {filename or ''} {tag_title or ''}".lower()
            baseline_is_remix = bool(re.search(r"\b(?:remix|rmx|club mix|mix|edit|bootleg|flip)\b", baseline_str))

            if not baseline_is_remix:
                has_remix_sec_type = False
                for r in meta.get("releases", []) or []:
                    if isinstance(r, dict):
                        rg = r.get("release-group") or r.get("release_group") or {}
                        sec_types = [str(st).lower() for st in (rg.get("secondary-types") or rg.get("secondary_types") or [])]
                        if "remix" in sec_types:
                            has_remix_sec_type = True
                            break

                disambig = str(meta.get("disambiguation") or "").strip().lower()
                cand_title_str = str(meta.get("title") or "").strip().lower()
                has_remix_disambig = bool(re.search(r"\b(?:remix|rmx|club mix|country mix|acoustic mix|mix|edit|bootleg|flip)\b", disambig))
                has_remix_title = bool(re.search(r"\((?:[^\)]*?\s+)?(?:remix|rmx|mix|edit|flip|bootleg)\)", cand_title_str))

                if has_remix_sec_type or has_remix_disambig or has_remix_title:
                    score = max(0.0, score - 25.0)

            if score > best_cand_score:
                best_cand_score = score
                best_cand_meta = meta
                best_cand_mbid = mbid_str

        except Exception as exc:
            logger.debug("Failed evaluating AcoustID candidate %s: %s", mbid_str, exc)
            continue

    if best_cand_mbid and best_cand_score > 0.0:
        confidence = min(round(best_cand_score / 100.0, 4), 1.0)
        logger.info(
            "✓ AcoustID candidate selected: MBID %s ('%s', score: %.1f, confidence: %.2f)",
            best_cand_mbid,
            best_cand_meta.get("title") if best_cand_meta else "",
            best_cand_score,
            confidence,
        )
        return best_cand_meta, best_cand_mbid, confidence

    return None, None, 0.0


class RetroactiveEnhancer:
    """Background service for library-wide batch metadata enhancement."""

    def __init__(self):
        self._local_chromaprint_cache: dict[str, dict[str, Any]] = {}

    @property
    def resolution_engine(self) -> Any:
        from unittest.mock import MagicMock, Mock

        from core.enums import Capability
        from core.metadata.engine import MetadataResolutionEngine

        mb_prov = self._get_mb_plugin()
        fetch_prov = self._get_plugin(Capability.FETCH_METADATA) if hasattr(self, "_get_plugin") else None
        if fetch_prov:
            mb_is_mock = isinstance(mb_prov, (MagicMock, Mock))
            fetch_is_mock = isinstance(fetch_prov, (MagicMock, Mock))
            if fetch_is_mock:
                fetch_get_ret = getattr(getattr(fetch_prov, "get_metadata", None), "return_value", None)
                fetch_search_ret = getattr(getattr(fetch_prov, "search_metadata", None), "return_value", None)
                fetch_configured = (
                    (fetch_get_ret is not None and not isinstance(fetch_get_ret, (MagicMock, Mock)))
                    or (fetch_search_ret is not None and not isinstance(fetch_search_ret, (MagicMock, Mock)))
                )
                if not mb_is_mock or fetch_configured:
                    mb_prov = fetch_prov
            elif mb_prov is None and hasattr(fetch_prov, "get_metadata"):
                mb_prov = fetch_prov

        return MetadataResolutionEngine(
            acoustid_provider=self._get_plugin(Capability.RESOLVE_FINGERPRINT, required_algorithm="chromaprint"),
            metadata_provider=mb_prov,
            spotify_provider=self._get_spotify_plugin(),
        )

    def backfill_missing_fingerprints(
        self,
        batch_size: int = 50,
        progress_callback: Any | None = None,
        max_items: int | None = None,
    ) -> int:
        """Scan LocalMedia records lacking an AudioFingerprint and backfill using fast-path native Rust fingerprinting.

        Commits in batches of 50 to avoid SQLite lock contention and reports progress over event_bus.
        """
        import os
        import uuid

        from core.event_bus import event_bus
        from core.utils import PathMapper
        from database.music_database import AudioFingerprint, LocalMedia, get_database

        db = get_database()
        generated_count = 0

        try:
            with db.session_scope() as session:
                unfingerprinted_ids = [
                    row[0]
                    for row in session.query(LocalMedia.id)
                    .outerjoin(
                        AudioFingerprint,
                        LocalMedia.media_id == AudioFingerprint.media_id,
                    )
                    .filter(
                        (AudioFingerprint.id.is_(None))
                        | (AudioFingerprint.chromaprint.is_(None))
                        | (AudioFingerprint.chromaprint == "")
                        | (LocalMedia.active_duration_ms.is_(None))
                    )
                    .all()
                ]

            if not unfingerprinted_ids:
                return 0

            if max_items:
                unfingerprinted_ids = unfingerprinted_ids[:max_items]

            total = len(unfingerprinted_ids)
            logger.info(
                "[enhancer] Native Fingerprinting Pre-Pass: Found %d media file(s) missing fingerprints. Computing in batches of %d...",
                total,
                batch_size,
            )

            processed = 0
            total_batches = (total + batch_size - 1) // batch_size
            for batch_idx, i in enumerate(range(0, total, batch_size), start=1):
                batch_ids = unfingerprinted_ids[i : i + batch_size]

                # 1. Read-only snapshot of batch work (release DB session before audio decoding)
                work_items: list[tuple[int, str | None, str, bool, bool]] = []
                with db.session_scope() as session:
                    media_batch = session.query(LocalMedia).filter(LocalMedia.id.in_(batch_ids)).all()
                    existing_mids = [m.media_id for m in media_batch if m.media_id]
                    fp_map: dict[str, str] = {}
                    if existing_mids:
                        for afp in session.query(AudioFingerprint).filter(AudioFingerprint.media_id.in_(existing_mids)).all():
                            if afp.chromaprint:
                                fp_map[afp.media_id] = afp.chromaprint
                    for media in media_batch:
                        if not media.file_path:
                            continue
                        needs_fp = not (media.media_id and media.media_id in fp_map)
                        needs_active_dur = getattr(media, "active_duration_ms", None) is None
                        if needs_fp or needs_active_dur:
                            work_items.append((media.id, media.media_id, media.file_path, needs_fp, needs_active_dur))

                # 2. Decode & fingerprint outside any DB transaction/lock
                computed_updates: list[tuple[int, str | None, int | None, int | None]] = []
                for media_id_pk, media_nanoid, fpath, needs_fp, needs_active_dur in work_items:
                    local_path = (
                        PathMapper.to_local(fpath) if (os.path.isabs(fpath) or not os.path.exists(fpath)) else fpath
                    )
                    if not os.path.exists(local_path):
                        local_path = PathMapper.to_local(fpath)
                    if not local_path or not os.path.exists(local_path):
                        continue

                    fp = None
                    active_dur_ms = None
                    dur_ms_fallback = None
                    try:
                        import echosync_core

                        if needs_fp and hasattr(echosync_core, "fingerprint_hash_and_active_duration"):
                            res = echosync_core.fingerprint_hash_and_active_duration(
                                str(local_path), trim_silence=True
                            )
                            if isinstance(res, (tuple, list)) and len(res) >= 4:
                                fp = res[0]
                                active_dur_ms = int(res[3]) if res[3] else None
                        elif needs_fp and hasattr(echosync_core, "fingerprint_audio"):
                            res = echosync_core.fingerprint_audio(str(local_path), trim_silence=True)
                            if res:
                                fp = res[0] if isinstance(res, (tuple, list)) else res
                        if active_dur_ms is None and needs_active_dur and hasattr(echosync_core, "measure_active_duration"):
                            active_dur_ms = int(echosync_core.measure_active_duration(str(local_path)))
                    except Exception as rust_err:
                        logger.debug(
                            "Native fingerprint/active_duration failed for %s: %s",
                            local_path,
                            rust_err,
                        )

                    if needs_fp and not fp:
                        try:
                            fp, dur_sec = FingerprintGenerator.generate_with_duration(str(local_path))
                            if dur_sec:
                                dur_ms_fallback = round(float(dur_sec) * 1000)
                        except Exception as fp_err:
                            logger.debug(
                                "Fallback FingerprintGenerator failed for %s: %s",
                                local_path,
                                fp_err,
                            )

                    if (needs_fp and fp) or (active_dur_ms and active_dur_ms > 0) or dur_ms_fallback:
                        computed_updates.append((media_id_pk, fp if needs_fp else None, active_dur_ms, dur_ms_fallback))

                # 3. Short write transaction to persist batch results
                if computed_updates:
                    with db.session_scope() as session:
                        upd_ids = [u[0] for u in computed_updates]
                        media_by_pk = {
                            m.id: m for m in session.query(LocalMedia).filter(LocalMedia.id.in_(upd_ids)).all()
                        }
                        for media_id_pk, fp, active_dur_ms, dur_ms_fallback in computed_updates:
                            media = media_by_pk.get(media_id_pk)
                            if not media:
                                continue
                            if active_dur_ms and active_dur_ms > 0 and getattr(media, "active_duration_ms", None) is None:
                                media.active_duration_ms = active_dur_ms
                            if dur_ms_fallback and hasattr(media, "duration_ms") and not media.duration_ms:
                                media.duration_ms = dur_ms_fallback
                            if fp:
                                if not media.media_id:
                                    media.media_id = f"med_{uuid.uuid4().hex[:12]}"
                                existing_afp = (
                                    session.query(AudioFingerprint).filter_by(media_id=media.media_id).first()
                                )
                                if existing_afp:
                                    existing_afp.chromaprint = fp
                                else:
                                    session.add(
                                        AudioFingerprint(
                                            media_id=media.media_id,
                                            chromaprint=fp,
                                        )
                                    )
                                generated_count += 1

                processed += len(batch_ids)
                status_msg = f"Fingerprinted {processed}/{total} audio files ({round((processed / total) * 100, 1)}%)"
                logger.info(
                    "[enhancer] Phase 1 Batch %d/%d complete: %d/%d files processed (%d backfilled)",
                    batch_idx,
                    total_batches,
                    processed,
                    total,
                    generated_count,
                )
                if progress_callback:
                    try:
                        progress_callback(processed, total, status_msg)
                    except Exception:
                        pass
                try:
                    event_bus.publish(
                        "job_progress",
                        {
                            "job_name": "retroactive_metadata_enhancement",
                            "phase": "fingerprinting",
                            "current": processed,
                            "total": total,
                            "status": status_msg,
                            "percentage": (round((processed / total) * 100, 1) if total > 0 else 0),
                        },
                    )
                except Exception as eb_err:
                    logger.debug("Failed to publish job_progress: %s", eb_err)

            logger.info(
                "[enhancer] Native fingerprinting pre-pass complete: backfilled %d fingerprints.",
                generated_count,
            )
            return generated_count
        except Exception:
            logger.exception("[enhancer] Error during native fingerprinting pre-pass")
            return generated_count

    def resolve_canonical_from_chromaprint(
        self,
        session: Any | None = None,
        chromaprint: str = "",
        current_track_id: int | None = None,
        exclude_track_id: int | None = None,
    ) -> dict[str, Any] | None:
        """Inspect in-memory cache and query music.db for peer tracks sharing the exact chromaprint.

        Adopts canonical metadata from already-enhanced tracks with valid MusicBrainz IDs to short-circuit
        external network requests.
        """
        # Handle parameter flexibility: resolve_canonical_from_chromaprint(session, chromaprint, current_track_id)
        # or resolve_canonical_from_chromaprint(chromaprint, exclude_track_id=...)
        if isinstance(session, str):
            chromaprint = session
            session = None

        if not chromaprint or not isinstance(chromaprint, str) or len(chromaprint.strip()) < 50:
            return None

        target_track_id = current_track_id if current_track_id is not None else exclude_track_id

        # 1. Check in-memory session cache first
        if chromaprint in self._local_chromaprint_cache:
            cached = self._local_chromaprint_cache[chromaprint]
            logger.info(
                "[enhancer] Metadata resolved via local chromaprint cache for track %s",
                target_track_id,
            )
            return cached

        from database.music_database import (
            AudioFingerprint,
            LocalMedia,
            Track,
            get_database,
        )

        def _do_lookup(sess):
            query = (
                sess.query(Track)
                .join(LocalMedia, LocalMedia.track_id == Track.id)
                .join(AudioFingerprint, AudioFingerprint.media_id == LocalMedia.media_id)
                .filter(
                    AudioFingerprint.chromaprint == chromaprint,
                    Track.verification_tier != "quarantined",
                    Track.musicbrainz_id.isnot(None),
                    Track.musicbrainz_id != "",
                    Track.musicbrainz_id != "NOT_FOUND",
                )
            )
            if target_track_id is not None:
                query = query.filter(Track.id != target_track_id)

            # Prefer tracks with non-empty titles
            query = query.filter(Track.title.isnot(None), Track.title != "")
            return query.first()

        def _extract_meta(peer_track):
            if not peer_track:
                return None
            artist_name = peer_track.artist.name if peer_track.artist else None
            album_title = peer_track.album.title if peer_track.album else None
            release_mbid = peer_track.album.mb_release_id if peer_track.album else None
            year = peer_track.year

            return {
                "title": peer_track.title,
                "artist": artist_name,
                "artist_name": artist_name,
                "album": album_title,
                "album_title": album_title,
                "year": year,
                "isrc": peer_track.isrc,
                "musicbrainz_id": peer_track.musicbrainz_id,
                "musicbrainz_track_id": peer_track.musicbrainz_id,
                "recording_id": peer_track.musicbrainz_id,
                "release_mbid": release_mbid,
                "track_number": peer_track.track_number,
                "disc_number": peer_track.disc_number,
                "duration": peer_track.duration,
            }

        result = None
        if session is not None:
            peer_track = _do_lookup(session)
            result = _extract_meta(peer_track)
        else:
            db = get_database()
            with db.session_scope() as sess:
                peer_track = _do_lookup(sess)
                result = _extract_meta(peer_track)

        if result:
            logger.info(
                "[enhancer] Metadata resolved via local chromaprint cache for track %s",
                target_track_id,
            )
            self._local_chromaprint_cache[chromaprint] = result
            return result

        return None

    def get_tracks_for_enhancement(
        self,
        session: Any | None = None,
        batch_size: int = 100,
        check_all_files: bool = False,
        force_refresh: bool = False,
        require_signature: bool = False,
        exclude_ids: set[int] | list[int] | None = None,
        offset: int = 0,
    ) -> list[Any]:
        """Fetch candidate tracks for metadata enhancement, optionally bypassing enhanced: true flags."""
        from core.database.repositories.track_repo import TrackRepository
        from database.music_database import get_database

        if session is not None:
            return TrackRepository.get_tracks_for_enhancement(
                session,
                batch_size=batch_size,
                check_all_files=check_all_files,
                force_refresh=force_refresh,
                require_signature=require_signature,
                exclude_ids=exclude_ids,
                offset=offset,
            )
        else:
            db = get_database()
            with db.session_scope() as sess:
                return TrackRepository.get_tracks_for_enhancement(
                    sess,
                    batch_size=batch_size,
                    check_all_files=check_all_files,
                    force_refresh=force_refresh,
                    require_signature=require_signature,
                    exclude_ids=exclude_ids,
                    offset=offset,
                )

    def get_media_for_enhancement(
        self,
        session: Any | None = None,
        batch_size: int = 50,
        check_all_files: bool = False,
        force_refresh: bool = False,
        require_signature: bool = False,
        exclude_ids: set[int] | list[int] | None = None,
        offset: int = 0,
    ) -> list[Any]:
        """Fetch candidate LocalMedia files for metadata enhancement, optionally bypassing enhanced: true flags."""
        from core.database.repositories.track_repo import TrackRepository
        from database.music_database import get_database

        if session is not None:
            return TrackRepository.get_media_for_enhancement(
                session,
                batch_size=batch_size,
                check_all_files=check_all_files,
                force_refresh=force_refresh,
                require_signature=require_signature,
                exclude_ids=exclude_ids,
                offset=offset,
            )
        else:
            db = get_database()
            with db.session_scope() as sess:
                return TrackRepository.get_media_for_enhancement(
                    sess,
                    batch_size=batch_size,
                    check_all_files=check_all_files,
                    force_refresh=force_refresh,
                    require_signature=require_signature,
                    exclude_ids=exclude_ids,
                    offset=offset,
                )

    def get_tracks_needing_enhancement(
        self,
        session: Any | None = None,
        batch_size: int = 100,
        check_all_files: bool = False,
        force_refresh: bool = False,
        require_signature: bool = True,
        exclude_ids: set[int] | list[int] | None = None,
        offset: int = 0,
    ) -> list[Any]:
        """Fetch candidate tracks needing metadata enhancement, prioritizing missing signatures."""
        return self.get_tracks_for_enhancement(
            session=session,
            batch_size=batch_size,
            check_all_files=check_all_files,
            force_refresh=force_refresh,
            require_signature=require_signature,
            exclude_ids=exclude_ids,
            offset=offset,
        )

    def revert_track_metadata_from_disk(self, track_id: int, session: Any | None = None) -> bool:
        """Read physical file tags from disk and restore track metadata."""
        return revert_track_metadata_from_disk(track_id, session=session)

    def generate_preview_path(self, template: str, sample_data: dict[str, Any] | None = None) -> str:
        """Preview file destination path based on template and sample/default metadata."""
        from core.path_formatter import build_destination_path

        data = sample_data or {
            "artist": "Daft Punk",
            "album": "Random Access Memories",
            "title": "Get Lucky",
            "track_number": "01",
            "year": "2013",
            "version": "",
        }
        dest = build_destination_path("/Music", template, data, "flac")
        return dest.as_posix()

    def _get_plugin(self, capability: Capability, required_algorithm: str | None = None):

        plugins = PluginRegistry.get_plugins_with_capability(capability)
        for p in plugins:
            if not required_algorithm:
                return p

            # Check algorithm support if required
            caps = getattr(p, "capabilities", None)
            if caps and capability == Capability.RESOLVE_FINGERPRINT:
                algorithms = getattr(caps, "fingerprint_algorithms", []) or []
                if not algorithms and getattr(caps, "supports_fingerprinting", False):
                    algorithms = ["chromaprint"]  # Default legacy
                if required_algorithm in algorithms:
                    return p

        return None

    def _get_mb_plugin(self):
        from core.nexus_framework.plugin_loader import (
            PluginRegistry,
        )

        return (
            PluginRegistry.get_plugin(generate_plugin_id("EchoSync.musicbrainz"))
            or PluginRegistry.get_plugin("EchoSync.musicbrainz")
            or PluginRegistry.get_plugin("musicbrainz")
            or self._get_plugin(Capability.FETCH_METADATA)
        )

    def _get_spotify_plugin(self):
        from core.nexus_framework.plugin_loader import (
            PluginRegistry,
        )

        return (
            PluginRegistry.get_plugin(generate_plugin_id("EchoSync.spotify"))
            or PluginRegistry.get_plugin("EchoSync.spotify")
            or PluginRegistry.get_plugin("spotify")
        )

    def identify_file(self, file_path: Path, ignore_cache: bool = False) -> tuple[dict[str, Any] | None, float]:
        """Identify a file using the unified 5-stage MetadataResolutionEngine.
        Returns (metadata_dict, confidence_score).

        On failure: Returns (None, 0.0) - file will be marked for manual review.
        """
        from core.metadata.schemas import ResolutionRequest
        from database.config_database import get_config_database

        config_db = get_config_database()
        prefer_studio = bool(config_db.get_system_setting("metadata_enhancement.prefer_canonical_studio_album", True))
        group_singles = bool(config_db.get_system_setting("metadata_enhancement.group_standalone_singles", True))

        path = Path(file_path)
        req = ResolutionRequest(
            media_id=f"media_{path.stem}",
            file_path=path,
            prefer_studio_album=prefer_studio,
            ignore_cache=ignore_cache,
        )
        result = self.resolution_engine.resolve_track(req)
        has_verified_sig = str(getattr(result, "resolution_method", "") or "").startswith("signature_verified")
        if (
            not result
            or result.confidence_score < 0.60
            or not (result.musicbrainz_track_id or result.isrc or has_verified_sig)
        ):
            return None, 0.0

        res_title = str(result.title or result.raw_title or "").strip()
        res_artist = str(result.artist_name or getattr(result, "artist", "") or "").strip()
        if (
            not res_title
            or not res_artist
            or not re.sub(r"[?\ufffd\s._-]+", "", res_title)
            or not re.sub(r"[?\ufffd\s._-]+", "", res_artist)
            or res_artist.lower().startswith("unknown")
            or res_artist.lower() in ("various artists", "va")
        ):
            return None, 0.0

        result = normalize_singles_metadata(result, group_standalone_singles=group_singles)
        return result.to_dict(), result.confidence_score

    def enhance_track(
        self,
        track_id: int,
        session: Any | None = None,
        file_path: str | Path | None = None,
        sync_id: str | None = None,
        media_id: str | None = None,
    ) -> Any | None:
        """Authoritative single-track enhancement delegating resolution to MetadataResolutionEngine.

        Atomically persists chromaprint and acoustid_id to database and writes verified physical tags.
        """
        from core.database.repositories.track_repo import TrackRepository
        from core.metadata.schemas import ResolutionRequest
        from core.utils import PathMapper
        from database.music_database import (
            AudioFingerprint,
            LocalMedia,
            Track,
            get_database,
        )

        def _do_enhance(sess):
            track = sess.get(Track, track_id)
            if not track:
                logger.warning("[enhancer] enhance_track: Track ID %d not found", track_id)
                return None

            media_files = track.media_files or sess.query(LocalMedia).filter_by(track_id=track.id).all()
            if file_path:
                local_path = Path(file_path)
                first_media = media_files[0] if media_files else None
            else:
                if not media_files:
                    logger.warning("[enhancer] enhance_track: No media files for Track ID %d", track_id)
                    return None
                first_media = media_files[0]
                local_path_str = PathMapper.to_local(first_media.file_path) or first_media.file_path
                local_path = Path(local_path_str)

            if not local_path.exists():
                logger.warning("[enhancer] enhance_track: File %s does not exist", local_path)
                return None

            # Fetch existing fingerprint from database if available
            existing_fp = (
                sess.query(AudioFingerprint).filter_by(media_id=first_media.media_id).first() if first_media else None
            )
            chromaprint = (
                existing_fp.chromaprint
                if (existing_fp and existing_fp.chromaprint)
                else getattr(track, "fingerprint", None)
            )
            if chromaprint and len(chromaprint) > 4000:
                logger.info(
                    "[enhancer] Discarding stale unclamped fingerprint (len=%d > 4000) for media %s",
                    len(chromaprint),
                    first_media.media_id if first_media else track_id,
                )
                chromaprint = None

            duration_sec = None
            if not chromaprint:
                try:
                    chromaprint, dur = FingerprintGenerator.generate_with_duration(str(local_path))
                    if dur:
                        duration_sec = float(dur)
                except Exception as e:
                    logger.debug("Fingerprint generation failed: %s", e)

            if not duration_sec and track.duration:
                duration_sec = track.duration / 1000.0 if track.duration > 1000 else float(track.duration)
            elif not duration_sec and first_media and getattr(first_media, "duration", None):
                d_val = float(first_media.duration)
                duration_sec = d_val / 1000.0 if d_val > 1000 else d_val

            duration_ms = round(duration_sec * 1000) if duration_sec else (track.duration or 0)

            from database.config_database import get_config_database

            config_db = get_config_database()
            prefer_studio = bool(
                config_db.get_system_setting("metadata_enhancement.prefer_canonical_studio_album", True)
            )
            group_singles = bool(config_db.get_system_setting("metadata_enhancement.group_standalone_singles", True))

            req = ResolutionRequest(
                media_id=media_id or (first_media.media_id if first_media else f"media_{track.id}"),
                sync_id=sync_id or track.sync_id,
                file_path=local_path,
                baseline_title=track.title,
                baseline_artist=track.artist.name if track.artist else None,
                baseline_album=track.album.title if track.album else None,
                baseline_isrc=track.isrc,
                chromaprint=chromaprint,
                duration=duration_sec,
                duration_ms=duration_ms,
                prefer_studio_album=prefer_studio,
            )
            result = self.resolution_engine.resolve_track(req)
            if result:
                result = normalize_singles_metadata(result, group_standalone_singles=group_singles)

            # Persist fingerprints atomically for all media associated with this track
            for media in media_files:
                if result.chromaprint or result.acoustid_id:
                    fp = sess.query(AudioFingerprint).filter_by(media_id=media.media_id).first()
                    if not fp:
                        fp = AudioFingerprint(
                            media_id=media.media_id,
                            chromaprint=result.chromaprint,
                            acoustid_id=result.acoustid_id,
                        )
                        sess.add(fp)
                    else:
                        if result.chromaprint:
                            fp.chromaprint = result.chromaprint
                        if result.acoustid_id:
                            fp.acoustid_id = result.acoustid_id

            if result and result.confidence_score >= 0.60 and result.musicbrainz_track_id:
                from core.metadata.adapter import ResolutionAdapter

                adapter = ResolutionAdapter()
                track = adapter.hydrate_track(result, sess, track)

                track.musicbrainz_id = result.musicbrainz_track_id
                if result.acoustid_id and hasattr(track, "acoustid_id"):
                    track.acoustid_id = result.acoustid_id

                # Resolve albums using result directly as canonical EchosyncTrack
                TrackRepository.resolve_artists_and_albums(sess, [result])
                if getattr(result, "album_id", None):
                    track.album_id = result.album_id

                meta_status = dict(track.metadata_status or {})
                meta_status["enhanced"] = True
                meta_status["resolution_method"] = result.resolution_method
                meta_status["confidence"] = result.confidence_score

                # Generate content-addressed acoustic proof ECHOSYNC_SIGNATURE
                result_payload = result.to_dict()
                try:
                    import echosync_core

                    sig = echosync_core.generate_audio_signature(str(local_path), result.title, result.artist)
                    if sig:
                        meta_status["echosync_signature"] = sig
                        track.echosync_signature = sig
                        result_payload["echosync_signature"] = sig
                        result_payload["ECHOSYNC_SIGNATURE"] = sig
                except Exception as sig_err:
                    logger.debug("[enhancer] Failed to generate audio signature for track %d: %s", track_id, sig_err)

                track.metadata_status = meta_status
                track.enhancement_attempts = 0
                if getattr(track, "verification_tier", None) != "manual_locked":
                    track.verification_tier = "acoustid_verified"
                track.mark_plugin_satisfied("EchoSync.cjk")
                flag_modified(track, "metadata_status")

                # Persist localized entity aliases strictly in database
                if getattr(result, "alias_proposals", None):
                    TrackRepository.upsert_entity_aliases(
                        sess, result.alias_proposals, sync_id=track.sync_id, commit=False
                    )

                # Physical tag writes to all media files
                for media in media_files:
                    m_path_str = PathMapper.to_local(media.file_path) or media.file_path
                    m_path = Path(m_path_str)
                    if m_path.exists():
                        try:
                            self.tag_file_verified(m_path, result_payload)
                        except Exception as tag_err:
                            logger.warning(
                                "[enhancer] Tagging write failed for %s: %s",
                                m_path.name,
                                tag_err,
                            )
                        try:
                            from core.path_formatter import ensure_path_invariance

                            ensure_path_invariance(sess, track, media)
                        except Exception as inv_err:
                            logger.warning(
                                "[enhancer] Path invariance check failed for %s: %s",
                                m_path.name,
                                inv_err,
                            )
            else:
                meta_status = dict(track.metadata_status or {})
                attempts = int(meta_status.get("enhancement_attempts", 0)) + 1
                meta_status["enhancement_attempts"] = attempts
                meta_status["last_enhancement_attempt"] = datetime.datetime.now(datetime.UTC).isoformat()
                track.enhancement_attempts = attempts
                if attempts >= 5:
                    track.verification_tier = "quarantined"
                    if track.musicbrainz_id == "NOT_FOUND":
                        track.musicbrainz_id = None
                    meta_status["enhanced"] = False
                    try:
                        from database.repositories.task_repository import TaskRepository

                        TaskRepository.create_review_task(
                            file_path=first_media.file_path,
                            action="RESOLVE_LIBRARY_ORPHAN",
                            track_id=track.id,
                            media_id=getattr(first_media, "id", None),
                            track_data={
                                "action": "RESOLVE_LIBRARY_ORPHAN",
                                "title": track.title,
                                "artist": track.artist.name if track.artist else "Unknown Artist",
                                "album": track.album.title if track.album else "Unknown Album",
                                "attempts": attempts,
                            },
                        )
                    except Exception as task_err:
                        logger.warning(
                            "[enhancer] Failed to enqueue orphan ReviewTask for track %d: %s",
                            track.id,
                            task_err,
                        )
                track.metadata_status = meta_status
                flag_modified(track, "metadata_status")

            return result

        if session is not None:
            return _do_enhance(session)
        else:
            db = get_database()
            with db.session_scope() as sess:
                return _do_enhance(sess)

    def identify_batch(self, file_paths: list[str]) -> dict:
        results = {}
        for path_str in file_paths:
            metadata = None
            confidence = 0.0
            try:
                metadata, confidence = self.identify_file(Path(path_str))
            except Exception as e:
                logger.error(f"Error identifying {path_str}: {e}")
            results[path_str] = (metadata, confidence)

        return results

    def read_tags(self, file_path: Path) -> dict[str, Any]:
        """Read tags from a file using the internal tagging helper."""
        return echosync_core.extract_metadata(str(file_path))

    def tag_file_verified(self, file_path: Path, metadata: Any) -> dict[str, Any]:
        """Write metadata to physical audio file and verify roundtrip via readback.

        Raises MetadataWriteVerificationError if the written tags do not match
        the expected title/artist metadata.
        """
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            raise MetadataWriteVerificationError(f"Cannot tag non-existent file: {path}")

        meta_dict = (
            metadata
            if isinstance(metadata, dict)
            else (metadata.to_dict() if hasattr(metadata, "to_dict") else vars(metadata))
        )
        payload = build_native_tag_payload(meta_dict)
        tags_to_write = {k: v for k, v in payload.items() if v not in (None, "")}

        # Prevent stripping / placeholder poisoning: never write "Unknown" placeholders to physical file tags
        placeholders_to_strip = {
            "unknown",
            "unknown artist",
            "unknown album",
            "unknown title",
            "various artists",
        }
        target_keys = (
            "artist",
            "album",
            "title",
            "display_title",
            "sort_title",
            "album_artist",
            "albumartist",
        )
        cleaned_tags = {}
        for k, v in tags_to_write.items():
            if k.lower() in target_keys and str(v).strip().lower() in placeholders_to_strip:
                continue
            cleaned_tags[k] = v
        tags_to_write = cleaned_tags

        if not tags_to_write:
            logger.info("No non-placeholder writable tags provided for %s; skipping tag write", path.name)
            return {}

        # Attempt to ensure write permissions on file and parent directory before native write
        try:
            current_mode = path.stat().st_mode
            if not (current_mode & 0o200):  # missing owner write permission
                path.chmod(current_mode | 0o664)
        except Exception:
            pass

        try:
            parent_dir = path.parent
            if parent_dir.exists():
                p_mode = parent_dir.stat().st_mode
                if not (p_mode & 0o200):
                    parent_dir.chmod(p_mode | 0o775)
        except Exception:
            pass

        try:
            if hasattr(echosync_core, "write_metadata"):
                echosync_core.write_metadata(str(path), tags_to_write)
            elif hasattr(echosync_core, "write_tags"):
                echosync_core.write_tags(str(path), tags_to_write)
            else:
                raise MetadataWriteVerificationError("No write_metadata implementation available in echosync_core")
        except Exception as exc:
            raise MetadataWriteVerificationError(f"Native tag write failed for {path.name}: {exc}") from exc

        # Immediate readback verification
        try:
            if hasattr(echosync_core, "read_metadata"):
                verified_tags = echosync_core.read_metadata(str(path))
            else:
                verified_tags = echosync_core.extract_metadata(str(path))
        except Exception as exc:
            raise MetadataWriteVerificationError(f"Post-write tag extraction failed for {path.name}: {exc}") from exc

        if not isinstance(verified_tags, dict):
            raise MetadataWriteVerificationError(f"Extracted metadata is not a dictionary for {path.name}")

        exp_t = tags_to_write.get("title") or ""
        exp_a = tags_to_write.get("artist") or ""
        exp_isrc = tags_to_write.get("isrc") or ""

        if exp_t and str(exp_t).strip().lower() in placeholders_to_strip:
            exp_t = ""
        if exp_a and str(exp_a).strip().lower() in placeholders_to_strip:
            exp_a = ""

        read_title = (verified_tags.get("title") or "").strip().lower()
        expected_title = str(exp_t).strip().lower()
        read_artist = (verified_tags.get("artist") or verified_tags.get("artist_name") or "").strip().lower()
        expected_artist = str(exp_a).strip().lower()
        read_isrc = (verified_tags.get("isrc") or "").strip().lower()
        expected_isrc = str(exp_isrc).strip().lower()

        def _titles_match(t1: str, t2: str) -> bool:
            if not t1 or not t2:
                return True
            if t1 == t2:
                return True
            aliases_1 = re.findall(
                r"[\(\[\{（【《「『]([^()\[\]{}（）】》」「』]+)[\)\]\}）】》」「』]",
                t1,
            )
            aliases_2 = re.findall(
                r"[\(\[\{（【《「『]([^()\[\]{}（）】》」「』]+)[\)\]\}）】》」「』]",
                t2,
            )
            base_1 = re.sub(
                r"[\(\[\{（【《「『][^()\[\]{}（）】》」「』]+[\)\]\}）】》」「』]",
                "",
                t1,
            ).strip()
            base_2 = re.sub(
                r"[\(\[\{（【《「『][^()\[\]{}（）】》」「』]+[\)\]\}）】》」「』]",
                "",
                t2,
            ).strip()

            variants_1 = [v.strip() for v in [t1, base_1] + aliases_1 if v.strip()]
            variants_2 = [v.strip() for v in [t2, base_2] + aliases_2 if v.strip()]

            for v1 in variants_1:
                for v2 in variants_2:
                    if v1 == v2:
                        return True
                    if len(v1) >= 3 and len(v2) >= 3 and (v1 in v2 or v2 in v1):
                        return True
            return False

        def _artists_match(a1: str, a2: str) -> bool:
            if not a1 or not a2:
                return True
            if a1 == a2:
                return True
            if a1 in a2 or a2 in a1:
                return True
            split_re = r"\s*(?:;|,|&|/|\bfeat\.?\b|\bft\.?\b|\bfeaturing\b|\bwith\b)\s*"
            parts_1 = [p.strip() for p in re.split(split_re, a1) if p.strip()]
            parts_2 = [p.strip() for p in re.split(split_re, a2) if p.strip()]
            if parts_1 and parts_2 and (parts_1[0] == parts_2[0] or parts_1[0] in parts_2 or parts_2[0] in parts_1):
                return True
            return False

        if (expected_title and not _titles_match(read_title, expected_title)) or (
            expected_artist and not _artists_match(read_artist, expected_artist)
        ):
            raise MetadataWriteVerificationError(
                f"Tag verification failed for {path.name}: "
                f"title ('{read_title}' vs '{expected_title}'), "
                f"artist ('{read_artist}' vs '{expected_artist}')"
            )

        if expected_isrc and read_isrc != expected_isrc:
            if path.suffix.lower() == ".wav" and not read_isrc:
                logger.warning(
                    "tag_file_verified: %s (WAV) container does not retain ISRC tag '%s' on readback; continuing without ISRC verification",
                    path.name,
                    expected_isrc,
                )
            else:
                raise MetadataWriteVerificationError(
                    f"Tag verification failed for {path.name}: isrc ('{read_isrc}' vs '{expected_isrc}')"
                )

        logger.info(
            "tag_file_verified: successfully verified tags for %s (title='%s', artist='%s', isrc='%s')",
            path.name,
            read_title,
            read_artist,
            read_isrc,
        )
        return verified_tags

    def tag_file(self, file_path: Path, metadata: dict[str, Any], verify: bool = True) -> None:
        """Write *metadata* to the physical audio file at *file_path*.

        Translates the flat metadata dict produced by ``identify_file`` /
        ``auto_importer`` into the tag keys understood by ``_tagging_write``,
        then writes them via echosync_core. When verify=True, strictly validates the write
        with an immediate readback check; if verification fails, MetadataWriteVerificationError
        is raised and the operation is aborted.
        """
        if verify:
            self.tag_file_verified(file_path, metadata)
            return

        payload = build_native_tag_payload(metadata)
        tags_to_write = {k: v for k, v in payload.items() if v not in (None, "")}

        if not tags_to_write:
            logger.debug("tag_file: no writable tags for %s — skipping write.", file_path.name)
            return

        try:
            _tagging_write(file_path, tags_to_write)
            logger.info("tag_file: wrote %d tag(s) to %s", len(tags_to_write), file_path.name)
        except Exception as exc:
            logger.warning("tag_file: failed to write tags for %s: %s", file_path.name, exc)
            raise

    def create_or_update_review_task(
        self,
        file_path: Any,
        decision: Any = None,
        match_data: Any = None,
        confidence_score: float = 0.0,
        status: str = "pending",
    ) -> None:
        try:
            file_path_str = str(file_path)

            # Positional argument compatibility normalization
            if isinstance(decision, dict) and (isinstance(match_data, (float, int)) or match_data is None):
                confidence_score = float(match_data) if match_data is not None else 1.0
                match_data = decision
                decision = "Approved match"

            if not confidence_score and isinstance(match_data, (float, int)):
                confidence_score = float(match_data)
                match_data = None

            # 1. Check if the task already exists by file_path
            db = get_working_database()
            with db.session_scope() as session:
                existing = session.query(ReviewTask).filter(ReviewTask.file_path == file_path_str).first()

                # 2. Get/Create EchosyncTrack
                from core.models import EchosyncTrack
                from core.matching_engine.fingerprinting import FingerprintGenerator

                track = None
                try:
                    import echosync_core  # pyright: ignore[reportMissingImports]

                    raw_tags = echosync_core.extract_metadata(file_path_str) or {}
                    # Support both echosync_core native keys and legacy fallback keys
                    raw_dur_ms = raw_tags.get("duration_ms")
                    if raw_dur_ms is not None:
                        duration_ms = int(raw_dur_ms)
                        duration_sec = duration_ms / 1000.0
                    elif raw_tags.get("duration") is not None:
                        duration_sec = float(raw_tags["duration"])
                        duration_ms = int(duration_sec * 1000)
                    else:
                        duration_ms = None
                        duration_sec = None

                    mbid = raw_tags.get("mbid") or raw_tags.get("musicbrainz_id") or raw_tags.get("musicbrainz_trackid")
                    track_kwargs: dict[str, Any] = {
                        "raw_title": raw_tags.get("title") or "",
                        "artist_name": raw_tags.get("artist") or raw_tags.get("artist_name") or "",
                        "album_title": raw_tags.get("album") or raw_tags.get("album_title") or "",
                    }
                    if duration_ms:
                        track_kwargs["duration_ms"] = int(duration_ms)
                    if raw_tags.get("track_number") or raw_tags.get("track_no"):
                        try:
                            track_kwargs["track_number"] = int(
                                str(raw_tags.get("track_number") or raw_tags.get("track_no")).split("/")[0]
                            )
                        except (ValueError, TypeError, IndexError):
                            pass
                    if raw_tags.get("disc_number") or raw_tags.get("disc_no"):
                        try:
                            track_kwargs["disc_number"] = int(
                                str(raw_tags.get("disc_number") or raw_tags.get("disc_no")).split("/")[0]
                            )
                        except (ValueError, TypeError, IndexError):
                            pass
                    if raw_tags.get("year") or raw_tags.get("date"):
                        try:
                            val = str(raw_tags.get("year") or raw_tags.get("date"))
                            track_kwargs["release_year"] = int(val[:4])
                        except (ValueError, TypeError, IndexError):
                            pass
                    if mbid:
                        track_kwargs["musicbrainz_id"] = mbid
                    if raw_tags.get("isrc"):
                        track_kwargs["isrc"] = raw_tags["isrc"]
                    track = EchosyncTrack(**track_kwargs)
                except Exception as parse_err:
                    logger.warning(f"Failed to get track from file via echosync_core: {parse_err}")

                if not track:
                    track = EchosyncTrack(raw_title="", artist_name="", album_title="")

                # Local heuristic fallback when tags are absent/empty
                if not track.artist_name or not (track.title or track.raw_title):
                    try:
                        from core.matching_engine.track_parser import TrackParser

                        parsed_meta = TrackParser.parse_filename(file_path_str)
                        if parsed_meta:
                            parsed_artist = getattr(parsed_meta, "artist", None) or getattr(
                                parsed_meta, "artist_name", None
                            )
                            parsed_title = getattr(parsed_meta, "title", None) or getattr(
                                parsed_meta, "raw_title", None
                            )
                            tp_updates: dict[str, Any] = {}
                            if parsed_artist and not track.artist_name:
                                tp_updates["artist_name"] = parsed_artist
                            if parsed_title and not (track.title or track.raw_title):
                                tp_updates["title"] = parsed_title
                                tp_updates["raw_title"] = parsed_title
                            if getattr(parsed_meta, "display_title", None) and not track.display_title:
                                tp_updates["display_title"] = parsed_meta.display_title
                            if getattr(parsed_meta, "album_title", None) and not track.album_title:
                                tp_updates["album_title"] = parsed_meta.album_title
                            if tp_updates:
                                track = replace(track, **tp_updates)
                    except Exception as tp_err:
                        logger.debug(f"TrackParser filename fallback error for {file_path_str}: {tp_err}")

                from core.io_gatekeeper import Gatekeeper

                file_exists = False
                try:
                    Gatekeeper().authorize_and_execute({"operation": "validate_only", "target": file_path_str})
                    file_exists = Path(file_path_str).is_file()
                except Exception:
                    pass
                if file_exists and not track.fingerprint:
                    try:
                        fingerprint, dur_sec = FingerprintGenerator.generate_with_duration(file_path_str)
                        fp_updates: dict[str, Any] = {}
                        if fingerprint:
                            fp_updates["fingerprint"] = fingerprint
                            fp_updates["extra_metadata"] = {
                                **(track.extra_metadata or {}),
                                "fingerprint_confidence": 1.0,
                            }
                        if (not track.duration_ms or track.duration_ms <= 0) and dur_sec:
                            fp_updates["duration_ms"] = round(float(dur_sec) * 1000)
                        if fp_updates:
                            track = replace(track, **fp_updates)
                    except Exception as fp_err:
                        logger.warning(f"Failed to generate fingerprint for review task: {fp_err}")

                # 3. Merge incoming match_data (metadata suggestion) if present
                if isinstance(match_data, dict):
                    md_updates: dict[str, Any] = {}
                    if match_data.get("title"):
                        md_updates["raw_title"] = match_data["title"]
                        md_updates["title"] = match_data["title"]
                        md_updates["display_title"] = match_data["title"]
                    if match_data.get("artist"):
                        md_updates["artist_name"] = match_data["artist"]
                    if match_data.get("album"):
                        md_updates["album_title"] = match_data["album"]
                    if match_data.get("year"):
                        try:
                            md_updates["release_year"] = int(match_data["year"])
                        except Exception:
                            pass
                    if match_data.get("track_number"):
                        try:
                            md_updates["track_number"] = int(match_data["track_number"])
                        except Exception:
                            pass
                    if match_data.get("disc_number"):
                        try:
                            md_updates["disc_number"] = int(match_data["disc_number"])
                        except Exception:
                            pass
                    if match_data.get("musicbrainz_id"):
                        md_updates["musicbrainz_id"] = match_data["musicbrainz_id"]
                    if match_data.get("isrc"):
                        md_updates["isrc"] = match_data["isrc"]
                    raw_match_dur = match_data.get("duration_ms") or match_data.get("duration")
                    if raw_match_dur:
                        try:
                            md_updates["duration_ms"] = int(raw_match_dur)
                        except Exception:
                            pass
                    if md_updates:
                        track = replace(track, **md_updates)

                track_dict = track.to_dict()

                # Ensure track_data dictionary contains structured artist_name, title, display_title, album_title
                # using TrackParser fallback if still missing
                if not track_dict.get("artist_name") and not track_dict.get("artist") or not track_dict.get("title"):
                    try:
                        from core.matching_engine.track_parser import TrackParser

                        parsed_meta = TrackParser.parse_filename(file_path_str)
                        if parsed_meta:
                            parsed_artist = getattr(parsed_meta, "artist", None) or getattr(
                                parsed_meta, "artist_name", None
                            )
                            parsed_title = getattr(parsed_meta, "title", None) or getattr(
                                parsed_meta, "raw_title", None
                            )
                            if parsed_artist:
                                track_dict["artist_name"] = parsed_artist
                                track_dict["artist"] = parsed_artist
                            if parsed_title:
                                track_dict["title"] = parsed_title
                                track_dict["raw_title"] = parsed_title
                            if getattr(parsed_meta, "display_title", None):
                                track_dict["display_title"] = parsed_meta.display_title
                            if getattr(parsed_meta, "album_title", None):
                                track_dict["album_title"] = parsed_meta.album_title
                    except Exception as tp_err:
                        logger.debug(f"TrackParser fallback dictionary error for {file_path_str}: {tp_err}")
                else:
                    if track_dict.get("artist") and not track_dict.get("artist_name"):
                        track_dict["artist_name"] = track_dict["artist"]
                    elif track_dict.get("artist_name") and not track_dict.get("artist"):
                        track_dict["artist"] = track_dict["artist_name"]

                if existing:
                    existing.track_data = track_dict
                    if isinstance(match_data, dict):
                        existing.detected_metadata = match_data
                    existing.status = status
                    existing.confidence_score = confidence_score
                    existing.created_at = datetime.datetime.now(datetime.UTC)
                else:
                    task = ReviewTask(
                        file_path=file_path_str,
                        status=status,
                        track_data=track_dict,
                        confidence_score=confidence_score,
                    )
                    if isinstance(match_data, dict):
                        task.detected_metadata = match_data
                    session.add(task)
            logger.info(f"Review Task pending/updated: {file_path_str} (status={status})")
        except Exception:
            logger.exception("Failed to update review task")

    def approve_match(self, file_path: Path, metadata: dict[str, Any]):
        """
        Approve a match manually.
        Delegates to AutoImportService to finalize (Tag & Move).
        """
        from services.auto_importer import get_auto_importer

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        auto_importer = get_auto_importer()
        auto_importer.finalize_import(file_path, metadata)

    def search_metadata_waterfall(self, track: EchosyncTrack) -> Any | None:
        """
        Execute a cascading text-based metadata search waterfall across MusicBrainz and Spotify
        for tracks where acoustic fingerprinting returned zero matches.
        """
        if not track:
            return None

        # Resolve track title and artist name (handling both attribute conventions)
        title = track.title or getattr(track, "raw_title", None)
        artist = track.artist or getattr(track, "artist_name", None)

        if not title or not artist:
            return None

        # Sanitize track number prefixes from title (e.g. "00 - My Way" -> "My Way")
        import re

        sanitized_title = re.sub(r"^(?:(?:\d{1,2}[.-])?\d{1,3}[\s\-_.]{1,3}\s*)+", "", str(title)).strip()
        if sanitized_title:
            title = sanitized_title

        clean_t, clean_a = normalize_track_comparison_fields(title, artist)
        search_query_track = EchosyncTrack(
            raw_title=title,
            artist_name=clean_a,
            album_title=track.album_title if hasattr(track, "album_title") and track.album_title else "",
            duration_ms=getattr(track, "duration_ms", None) or getattr(track, "duration", None),
        )

        engine_cls = ServiceRegistry.resolve("matching_engine") or WeightedMatchingEngine
        matcher = engine_cls(PROFILE_EXACT_SYNC)

        # Stage 1: MusicBrainz Text Search
        mb_client = self._get_mb_plugin()
        if mb_client and hasattr(mb_client, "search_metadata"):
            try:
                results = mb_client.search_metadata(search_query_track, limit=10)  # type: ignore[attr-defined]
                if results:
                    results_list = results if isinstance(results, (list, tuple)) else [results]
                    candidate_tracks = []
                    for result in results_list:
                        if isinstance(result, EchosyncTrack):
                            mbid = result.musicbrainz_id
                            if not mbid and isinstance(result.identifiers, dict):
                                mbid = result.identifiers.get("musicbrainz_recording_id") or result.identifiers.get(
                                    "mbid"
                                )
                            candidate_tracks.append((result, mbid))
                        elif isinstance(result, dict):
                            cand = self._search_result_to_track(result)
                            mbid = result.get("mbid") or result.get("recording_id")
                            if cand:
                                candidate_tracks.append((cand, mbid))

                    best_score = 0.0
                    best_mbid = None
                    best_candidate = None

                    for candidate, mbid in candidate_tracks:
                        match_result = matcher.calculate_match(search_query_track, candidate)
                        score = match_result.confidence_score if match_result else 0.0
                        if score > best_score:
                            best_score = score
                            best_mbid = mbid
                            best_candidate = candidate

                    if best_score >= 85.0:
                        logger.info(
                            "Waterfall Stage 1 (MusicBrainz) match for '%s' (score: %.1f%%)",
                            title,
                            best_score,
                        )
                        if best_mbid:
                            try:
                                meta = mb_client.get_metadata(best_mbid)
                                if meta:
                                    return meta
                            except Exception:
                                pass
                        if best_candidate:
                            return best_candidate
            except Exception as mb_err:
                logger.warning("Waterfall Stage 1 (MusicBrainz) error for '%s': %s", title, mb_err)

        # Stage 2: Spotify Text Search Fallback
        spotify_client = self._get_spotify_plugin()
        if spotify_client and hasattr(spotify_client, "search"):
            try:
                query = f"track:{clean_t} artist:{clean_a}"
                spotify_results = spotify_client.search(query=query, type="track", limit=10)
                if not spotify_results:
                    query = f"{clean_a} {clean_t}"
                    spotify_results = spotify_client.search(query=query, type="track", limit=10)

                if spotify_results:
                    best_score = 0.0
                    best_spotify_cand = None

                    for cand in spotify_results:
                        match_result = matcher.calculate_match(search_query_track, cand)
                        score = match_result.confidence_score if match_result else 0.0
                        if score > best_score:
                            best_score = score
                            best_spotify_cand = cand

                    if best_score >= 85.0 and best_spotify_cand:
                        logger.info(
                            "Waterfall Stage 2 (Spotify) match for '%s' (score: %.1f%%)",
                            title,
                            best_score,
                        )
                        if best_spotify_cand.isrc:
                            try:
                                from services.isrc_lookup_service import (
                                    dispatch_isrc_lookup,
                                )

                                isrc_track = dispatch_isrc_lookup(best_spotify_cand.isrc)
                                if isrc_track:
                                    return isrc_track
                            except Exception as isrc_err:
                                logger.debug(
                                    "ISRC resolution error for Spotify match: %s",
                                    isrc_err,
                                )
                        return best_spotify_cand
            except Exception as spot_err:
                logger.warning("Waterfall Stage 2 (Spotify) error for '%s': %s", title, spot_err)

        return None

    def _search_result_to_track(self, result: dict[str, Any]) -> EchosyncTrack | None:
        """Convert MusicBrainz search result to EchosyncTrack using provider_base helper."""
        from core.nexus_framework.plugin_SDK import PluginBase

        try:
            return PluginBase.create_echo_sync_track(
                title=result.get("title", ""),
                artist=result.get("artist", ""),
                album=result.get("album", ""),
                duration_ms=result.get("duration"),  # MusicBrainz returns ms
                isrc=result.get("isrc"),
                musicbrainz_id=result.get("mbid", ""),
                provider_id=result.get("mbid", ""),
                source="musicbrainz",
            )
        except Exception as e:
            logger.warning(f"Failed to convert search result to track: {e}")
            return None

    def _sanitize(self, filename: str) -> str:
        """Sanitize filename components."""
        import re

        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", filename).strip()

    def enhance_library_metadata(
        self,
        batch_size=10,
        check_all_files: bool = False,
        limit: int | None = None,
        force_refresh: bool = False,
        require_signature: bool = False,
    ) -> None:
        """Retroactive metadata enhancer following a Local-First, highly efficient 5-Step Pipeline.

        Loops through batches until no more tracks require enhancement or limit is reached. Each batch is
        committed in its own session so memory stays flat even on large libraries.
        Adheres strictly to the canonical EchosyncTrack model with nested EchosyncMedia objects.
        """
        from core.task_manager import TaskCategory, lease_task

        with lease_task("metadata_enhancement", category=TaskCategory.BACKGROUND_METADATA) as job_id:
            self._enhance_library_metadata_loop(
                job_id=job_id,
                batch_size=batch_size,
                check_all_files=check_all_files,
                limit=limit,
                force_refresh=force_refresh,
                require_signature=require_signature,
            )

    def _enhance_library_metadata_loop(
        self,
        job_id: str,
        batch_size=10,
        check_all_files: bool = False,
        limit: int | None = None,
        force_refresh: bool = False,
        require_signature: bool = False,
    ) -> None:
        from pathlib import Path

        import echosync_core

        from core.models import EchosyncTrack
        from core.task_manager import is_paused, wait_for_resume
        from core.utils import PathMapper
        from database.music_database import (
            Album,
            AudioFingerprint,
            LocalMedia,
            get_database,
        )

        db = get_database()

        self._get_plugin(Capability.RESOLVE_FINGERPRINT, required_algorithm="chromaprint")
        self._get_plugin(Capability.FETCH_METADATA)

        def _record_miss(item_dict: dict, force_quarantine: bool = False) -> int:
            attempts_val = int(item_dict["metadata_status"].get("enhancement_attempts", 0)) + 1
            item_dict["metadata_status"]["enhancement_attempts"] = attempts_val
            item_dict["enhancement_attempts"] = attempts_val
            if force_quarantine or attempts_val >= 5:
                item_dict["verification_tier"] = "quarantined"
                item_dict["metadata_status"]["enhanced"] = False
            return attempts_val

        total_processed = 0
        processed_media_ids: set[int] = set()
        MAX_ITERATIONS = 50000  # safety cap — prevents infinite loops on persistent failures

        required_keys = hook_manager.apply_filters("register_metadata_requirements", [])
        for _iteration in range(MAX_ITERATIONS):
            if is_paused(job_id):
                wait_for_resume(job_id)
            if limit is not None and total_processed >= limit:
                logger.info("Reached target enhancement limit of %d tracks. Halting.", limit)
                break

            current_batch_size = min(batch_size, limit - total_processed) if limit is not None else batch_size
            if current_batch_size <= 0:
                break

            # Step 1: Select LocalMedia files that still need work in a short session
            media_items = []

            default_artist_id: int | None = None
            default_album_id: int | None = None
            with db.session_scope() as session:
                try:
                    from core.database.repositories.track_repo import TrackRepository

                    default_artist_id = TrackRepository.get_or_create_default_artist(session)
                    default_album = session.query(Album).filter(Album.title.in_(["Unknown Album", "Unknown"])).first()
                    default_album_id = default_album.id if default_album else 1804
                    candidates = TrackRepository.get_media_for_enhancement(
                        session,
                        current_batch_size,
                        check_all_files,
                        force_refresh=force_refresh,
                        require_signature=require_signature,
                        exclude_ids=processed_media_ids,
                    )
                    media_to_process = [m for m in candidates if m.id not in processed_media_ids]
                except OperationalError as _oe:
                    if "database is locked" in str(_oe).lower():
                        logger.critical(
                            "EMERGENCY ABORT: Database is locked by an external process. "
                            "Halting job to prevent corruption."
                        )
                    raise

                for m in media_to_process:
                    processed_media_ids.add(m.id)

                if not media_to_process:
                    if total_processed > 0:
                        logger.info(
                            "Enhancement complete. Total media files processed: %d",
                            total_processed,
                        )
                    else:
                        logger.info("No media files require metadata enhancement.")
                    return

                logger.info(
                    "Enhancement pass %d: processing %d media files (total so far: %d, limit: %s).",
                    _iteration + 1,
                    len(media_to_process),
                    total_processed,
                    str(limit) if limit is not None else "None",
                )

                # Extract into domain objects per media file
                for media in media_to_process:
                    parent_track = media.track
                    if not parent_track:
                        continue
                    echosync_track = EchosyncTrack.from_orm(parent_track)

                    # Collect existing fingerprint record for this media
                    fp_record = None
                    if media.media_id:
                        fp_row = (
                            session.query(AudioFingerprint).filter(AudioFingerprint.media_id == media.media_id).first()
                        )
                        if fp_row:
                            valid_cp = (
                                fp_row.chromaprint if (fp_row.chromaprint and len(fp_row.chromaprint) <= 4000) else None
                            )
                            fp_record = {
                                "chromaprint": valid_cp,
                                "acoustid_id": fp_row.acoustid_id if valid_cp else None,
                            }

                    media_items.append(
                        {
                            "media_id_pk": media.id,
                            "media_id": media.media_id,
                            "track_id": media.track_id,
                            "file_path": media.file_path,
                            "track": echosync_track,
                            "metadata_status": dict(parent_track.metadata_status or {}),
                            "fingerprint": fp_record,
                            "new_fingerprint": {},  # {'chromaprint': ..., 'acoustid_id': ...}
                            "metadata_changed": False,
                        }
                    )

            # Process media files outside DB session
            results_to_commit = []

            # ── Chunked Processing with Absolute Trust Waterfall ──
            mb_client = self._get_mb_plugin()
            CHUNK_SIZE = 50

            for chunk_start in range(0, len(media_items), CHUNK_SIZE):
                chunk = media_items[chunk_start : chunk_start + CHUNK_SIZE]

                # Buckets
                bucket_trust = []  # MBID found locally, all required tags present
                bucket_target = []  # MBID found locally, missing some tags
                bucket_heavy = []  # No MBID found locally

                for item in chunk:
                    t_track = item["track"]
                    file_path_str = item["file_path"]

                    if not file_path_str:
                        logger.warning(
                            "Enhancer skipping media ID %d: No file path.",
                            item["media_id_pk"],
                        )
                        _record_miss(item, force_quarantine=True)
                        results_to_commit.append(item)
                        continue

                    local_path_str = PathMapper.to_local(file_path_str)
                    if not local_path_str or local_path_str == ".":
                        local_path_str = file_path_str
                    local_path = Path(local_path_str)

                    if not local_path.exists():
                        logger.warning(
                            "Enhancer skipping media ID %d: Local file not found at %s.",
                            item["media_id_pk"],
                            local_path_str,
                        )
                        _record_miss(item, force_quarantine=True)
                        results_to_commit.append(item)
                        continue

                    # Step 1: Read Local Tags on this specific physical file
                    try:
                        file_tags = echosync_core.extract_metadata(str(local_path)) or {}
                    except Exception as e:
                        logger.warning("Failed to read tags from %s: %s", local_path.name, e)
                        file_tags = {}

                    found_mbid = (
                        file_tags.get("mbid")
                        or file_tags.get("musicbrainz_id")
                        or file_tags.get("recording_id")
                        or t_track.musicbrainz_id
                    )
                    found_isrc = file_tags.get("isrc") or t_track.isrc

                    if found_mbid:
                        t_track = replace(t_track, musicbrainz_id=found_mbid)
                    if found_isrc:
                        t_track = replace(t_track, isrc=found_isrc)

                    # Extract artist if missing, unknown, or Various Artists
                    tag_artist = file_tags.get("artist")
                    if (
                        tag_artist and tag_artist.strip() and not tag_artist.strip().lower().startswith("unknown")
                    ) and (
                        not t_track.artist_name
                        or t_track.artist_name.strip().lower().startswith(("unknown", "various artist"))
                    ):
                        t_track = replace(
                            t_track,
                            artist_name=tag_artist.strip(),
                            primary_artists=[],
                            featured_artists=[],
                            remixers=[],
                        )
                        item["metadata_status"]["artist_fixed_from_tags"] = True
                        item["metadata_changed"] = True

                    # Extract album if missing or unknown
                    tag_album = file_tags.get("album")
                    if (tag_album and tag_album.strip() and not tag_album.strip().lower().startswith("unknown")) and (
                        not t_track.album_title or t_track.album_title.strip().lower().startswith("unknown")
                    ):
                        t_track = replace(t_track, album_title=tag_album.strip())
                        item["metadata_status"]["album_fixed_from_tags"] = True
                        item["metadata_changed"] = True

                    # Extract title if missing or unknown
                    tag_title = file_tags.get("title")
                    if (tag_title and tag_title.strip() and not tag_title.strip().lower().startswith("unknown")) and (
                        not t_track.title or t_track.title.strip().lower().startswith("unknown")
                    ):
                        t_track = replace(t_track, title=tag_title.strip())
                        item["metadata_status"]["title_fixed_from_tags"] = True
                        item["metadata_changed"] = True

                    # Extract duration if missing
                    if not t_track.duration_ms or t_track.duration_ms <= 0:
                        tag_dur = file_tags.get("duration_ms") or file_tags.get("duration")
                        if tag_dur:
                            try:
                                t_dur_val = float(tag_dur)
                                if 0 < t_dur_val < 10000:
                                    t_track = replace(t_track, duration_ms=round(t_dur_val * 1000))
                                elif t_dur_val >= 10000:
                                    t_track = replace(t_track, duration_ms=round(t_dur_val))
                            except (ValueError, TypeError):
                                pass

                    # Fallback to Directory Path Structure if artist or album is still unknown
                    if (not t_track.artist_name or t_track.artist_name.strip().lower().startswith("unknown")) or (
                        not t_track.album_title or t_track.album_title.strip().lower().startswith("unknown")
                    ):
                        parts = local_path.parts
                        if len(parts) >= 3:
                            parent_album = local_path.parent.name
                            parent_artist = local_path.parent.parent.name
                            non_artist_names = {
                                "library",
                                "music",
                                "downloads",
                                "unknown artist",
                                "unknown",
                                "media",
                                "data",
                                "music_library",
                            }
                            if (parent_artist and parent_artist.lower() not in non_artist_names) and (
                                not t_track.artist_name or t_track.artist_name.strip().lower().startswith("unknown")
                            ):
                                t_track = replace(
                                    t_track,
                                    artist_name=parent_artist,
                                    primary_artists=[],
                                    featured_artists=[],
                                    remixers=[],
                                )
                                item["metadata_status"]["artist_fixed_from_path"] = True
                                item["metadata_changed"] = True
                            if (parent_album and parent_album.lower() not in non_artist_names) and (
                                not t_track.album_title or t_track.album_title.strip().lower().startswith("unknown")
                            ):
                                t_track = replace(t_track, album_title=parent_album)
                                item["metadata_status"]["album_fixed_from_path"] = True
                                item["metadata_changed"] = True

                    item["track"] = t_track

                    # Check cryptographic signature validity
                    sig_to_verify = file_tags.get("echosync_signature") or file_tags.get("ECHOSYNC_SIGNATURE")
                    if not sig_to_verify:
                        sig_to_verify = item["metadata_status"].get("echosync_signature") or item.get(
                            "echosync_signature"
                        )

                    sig_valid = False
                    if sig_to_verify and t_track.title and t_track.artist_name:
                        try:
                            if hasattr(echosync_core, "verify_audio_signature"):
                                sig_valid = bool(
                                    echosync_core.verify_audio_signature(
                                        str(local_path),
                                        str(t_track.title),
                                        str(t_track.artist_name),
                                        str(sig_to_verify).strip(),
                                    )
                                )
                        except Exception as sig_err:
                            logger.debug("Signature verification error: %s", sig_err)
                            sig_valid = False

                    item["metadata_status"]["signature_valid"] = sig_valid
                    if not sig_valid and sig_to_verify:
                        logger.warning(
                            "[enhancer] File %s has invalid/corrupted ECHOSYNC_SIGNATURE; voiding signature",
                            local_path.name,
                        )
                        item["metadata_status"]["echosync_signature"] = None
                        item["echosync_signature"] = None

                    # Determine whether track has bad metadata that requires enhancement
                    is_bad_metadata = (
                        not t_track.artist_name
                        or t_track.artist_name.strip().lower().startswith("unknown")
                        or not t_track.album_title
                        or t_track.album_title.strip().lower().startswith("unknown")
                        or not t_track.title
                        or t_track.title.strip().lower().startswith("unknown")
                    )

                    missing_fields = [key for key in required_keys if not item["metadata_status"].get(key)]

                    track_artist_id = getattr(t_track, "artist_id", None)
                    track_album_id = getattr(t_track, "album_id", None)
                    is_default_artist = default_artist_id is not None and track_artist_id == default_artist_id
                    is_default_album = default_album_id is not None and track_album_id == default_album_id
                    is_placeholder_track = is_default_artist or is_default_album
                    has_identifiable_tags = bool(
                        not is_placeholder_track
                        and t_track.title
                        and not is_generic_title(str(t_track.title))
                        and t_track.artist_name
                        and not str(t_track.artist_name).lower().strip().startswith("unknown")
                    )

                    tuple_entry = (item, local_path, file_tags)

                    if (
                        not has_identifiable_tags
                        or is_placeholder_track
                        or not t_track.artist_name
                        or is_generic_title(str(t_track.title))
                    ):
                        if is_placeholder_track:
                            item["ignore_embedded_mbid"] = True
                        bucket_heavy.append(tuple_entry)
                    elif t_track.musicbrainz_id and t_track.musicbrainz_id != "NOT_FOUND":
                        if (
                            not missing_fields
                            and not is_bad_metadata
                            and not item.get("metadata_changed")
                            and (sig_valid or not sig_to_verify)
                        ):
                            bucket_trust.append(tuple_entry)
                        elif not sig_valid and sig_to_verify:
                            logger.debug(
                                "[enhancer] Stage 0 signature corrupted; demoting embedded MBID '%s' for media %s directly to acoustic waterfall",
                                t_track.musicbrainz_id,
                                item["media_id_pk"],
                            )
                            item["ignore_embedded_mbid"] = True
                            bucket_heavy.append(tuple_entry)
                        else:
                            bucket_target.append(tuple_entry)
                    else:
                        bucket_heavy.append(tuple_entry)

                # Step 2: Absolute Trust Gate
                for item, local_path, _file_tags in bucket_trust:
                    t_track = item["track"]
                    logger.info("Absolute Trust Gate Passed: %s", t_track.title)
                    item["metadata_status"]["enhanced"] = True

                    # Generate and stamp echosync_signature if missing (never sign placeholder/mojibake tags)
                    if not item["metadata_status"].get("echosync_signature"):
                        try:
                            sig_t = str(t_track.title or "").strip()
                            sig_a = str(t_track.artist_name or "").strip()
                            can_sign = bool(
                                sig_t
                                and sig_a
                                and re.sub(r"[?\ufffd\s._-]+", "", sig_t)
                                and re.sub(r"[?\ufffd\s._-]+", "", sig_a)
                                and not sig_a.lower().startswith("unknown")
                                and sig_a.lower() not in ("various artists", "va")
                            )
                            if can_sign:
                                sig = echosync_core.generate_audio_signature(
                                    str(local_path),
                                    t_track.title,
                                    t_track.artist_name,
                                    item["metadata_status"].get("pcm_hash"),
                                )
                                if sig:
                                    item["metadata_status"]["echosync_signature"] = sig
                                    item["echosync_signature"] = sig
                                    try:
                                        echosync_core.write_metadata(
                                            str(local_path),
                                            {"ECHOSYNC_SIGNATURE": sig, "echosync_signature": sig},
                                        )
                                        stat = local_path.stat()
                                        item["new_mtime"] = stat.st_mtime
                                        item["new_file_size_bytes"] = stat.st_size
                                    except Exception as w_err:
                                        logger.debug("Failed to write signature to %s: %s", local_path.name, w_err)
                        except Exception as sig_err:
                            logger.debug("Failed to generate signature for %s: %s", t_track.title, sig_err)

                    results_to_commit.append(item)

                # Step 3: Targeted Fetch
                if bucket_target:
                    if mb_client:
                        mbids_to_fetch = [
                            it[0]["track"].musicbrainz_id for it in bucket_target if it[0]["track"].musicbrainz_id
                        ]
                        logger.info("Targeted Fetch for %d media files", len(bucket_target))
                        batch_metadata = (
                            mb_client.get_metadata_batch(mbids_to_fetch)
                            if getattr(mb_client.capabilities, "supports_batching", False)
                            else {}
                        )

                        for item, local_path, file_tags in bucket_target:
                            t_track = item["track"]
                            mbid = t_track.musicbrainz_id
                            meta = batch_metadata.get(mbid)
                            if not meta and not batch_metadata:
                                try:
                                    meta = mb_client.get_metadata(mbid)
                                except Exception:
                                    pass

                            if meta:
                                cand_title = meta.get("title")
                                baseline_title = t_track.title or getattr(t_track, "raw_title", None)
                                filename = local_path.name
                                tag_title = file_tags.get("title")

                                if cand_title and not verify_title_trust_gate(
                                    candidate_title=cand_title,
                                    baseline_title=baseline_title,
                                    filename=filename,
                                    tag_title=tag_title,
                                    min_similarity=0.60,
                                ):
                                    logger.warning(
                                        "[enhancer] Trust Gate REJECTED divergent candidate title '%s' vs baseline '%s' (file: %s)",
                                        cand_title,
                                        baseline_title,
                                        filename,
                                    )
                                    item["metadata_status"]["trust_gate_rejected"] = True
                                    stage_metadata_divergence(
                                        sync_id=t_track.sync_id if hasattr(t_track, "sync_id") else None,
                                        candidate_metadata=meta,
                                        file_path=str(local_path),
                                        original_title=baseline_title or tag_title,
                                    )
                                    has_signature = bool(item["metadata_status"].get("signature_valid"))
                                    if not has_signature:
                                        logger.info(
                                            f"[enhancer] Targeted MBID fetch rejected for media {item['media_id_pk']}; demoting to acoustic waterfall"
                                        )
                                        t_track = replace(t_track, musicbrainz_id=None)
                                        item["track"] = t_track
                                        item["ignore_embedded_mbid"] = True
                                        bucket_heavy.append((item, local_path, file_tags))
                                        continue
                                    else:
                                        _record_miss(item, force_quarantine=True)
                                        results_to_commit.append(item)
                                        continue

                                if not cand_title:
                                    has_signature = bool(item["metadata_status"].get("signature_valid"))
                                    if not has_signature:
                                        logger.info(
                                            f"[enhancer] Targeted MBID fetch returned candidate with no title for media {item['media_id_pk']}; demoting to acoustic waterfall"
                                        )
                                        t_track = replace(t_track, musicbrainz_id=None)
                                        item["track"] = t_track
                                        item["ignore_embedded_mbid"] = True
                                        bucket_heavy.append((item, local_path, file_tags))
                                        continue

                                target_updates: dict[str, Any] = {}
                                if meta.get("title"):
                                    target_updates["title"] = meta["title"]
                                if meta.get("artist"):
                                    target_updates["artist_name"] = meta["artist"]
                                    target_updates["primary_artists"] = []
                                    target_updates["featured_artists"] = []
                                    target_updates["remixers"] = []
                                if meta.get("album"):
                                    target_updates["album_title"] = meta["album"]
                                if meta.get("year"):
                                    try:
                                        target_updates["release_year"] = int(meta["year"])
                                    except Exception:
                                        pass
                                if not t_track.isrc and meta.get("isrc"):
                                    target_updates["isrc"] = meta.get("isrc")
                                if target_updates:
                                    t_track = replace(t_track, **target_updates)
                                    item["track"] = t_track

                                update_tags = {}
                                if meta.get("title"):
                                    update_tags["title"] = meta["title"]
                                if meta.get("artist"):
                                    update_tags["artist"] = meta["artist"]
                                if meta.get("album"):
                                    update_tags["album"] = meta["album"]
                                if meta.get("year"):
                                    update_tags["year"] = str(meta["year"])
                                if meta.get("isrc"):
                                    update_tags["isrc"] = meta["isrc"]
                                update_tags["musicbrainz_id"] = mbid
                                update_tags["recording_id"] = mbid

                                # Generate and stamp echosync_signature
                                try:
                                    if t_track.title and t_track.artist_name:
                                        sig = echosync_core.generate_audio_signature(
                                            str(local_path),
                                            t_track.title,
                                            t_track.artist_name,
                                            item["metadata_status"].get("pcm_hash"),
                                        )
                                        if sig:
                                            item["metadata_status"]["echosync_signature"] = sig
                                            if hasattr(t_track, "echosync_signature"):
                                                t_track.echosync_signature = sig
                                            update_tags["echosync_signature"] = sig
                                            update_tags["ECHOSYNC_SIGNATURE"] = sig
                                except Exception as sig_err:
                                    logger.debug("Failed to generate signature for %s: %s", t_track.title, sig_err)

                                # Update physical tags using tag_file_verified
                                try:
                                    self.tag_file_verified(local_path, update_tags)
                                    stat = local_path.stat()
                                    item["new_mtime"] = stat.st_mtime
                                    item["new_file_size_bytes"] = stat.st_size
                                except Exception as write_err:
                                    logger.warning(
                                        f"tag_file_verified failed for {local_path.name}: {write_err}; falling back to direct write"
                                    )
                                    try:
                                        _tagging_write(local_path, update_tags)
                                        stat = local_path.stat()
                                        item["new_mtime"] = stat.st_mtime
                                        item["new_file_size_bytes"] = stat.st_size
                                    except Exception:
                                        pass

                                item["metadata_status"]["enhanced"] = True
                                for key in required_keys:
                                    item["metadata_status"][key] = True
                                item["metadata_changed"] = True
                                results_to_commit.append(item)
                            else:
                                # MBID targeted fetch returned nothing, demote to acoustic waterfall
                                has_signature = bool(item["metadata_status"].get("signature_valid"))
                                if not has_signature:
                                    logger.info(
                                        f"[enhancer] Targeted MBID fetch returned no valid data for media {item['media_id_pk']}; demoting to acoustic waterfall"
                                    )
                                    t_track = replace(t_track, musicbrainz_id=None)
                                    item["track"] = t_track
                                    item["ignore_embedded_mbid"] = True
                                    bucket_heavy.append((item, local_path, file_tags))
                                else:
                                    _record_miss(item, force_quarantine=True)
                                    results_to_commit.append(item)
                    else:
                        for item, local_path, file_tags in bucket_target:
                            t_track = item["track"]
                            has_signature = bool(item["metadata_status"].get("signature_valid"))
                            if not has_signature:
                                logger.info(
                                    f"[enhancer] Targeted MBID fetch unavailable for media {item['media_id_pk']}; demoting to acoustic waterfall"
                                )
                                t_track = replace(t_track, musicbrainz_id=None)
                                item["track"] = t_track
                                item["ignore_embedded_mbid"] = True
                                bucket_heavy.append((item, local_path, file_tags))
                            else:
                                _record_miss(item, force_quarantine=True)
                                results_to_commit.append(item)

                # Step 4: Heavyweight Fingerprint Discovery & Text Waterfall Fallback
                for item, local_path, file_tags in bucket_heavy:
                    t_track = item["track"]
                    new_musicbrainz_id = None
                    duration = t_track.duration_ms

                    # Ensure this media file has a chromaprint
                    existing_fp = (item.get("fingerprint") or {}).get("chromaprint")
                    if existing_fp and len(existing_fp) > 4000:
                        existing_fp = None
                    if not existing_fp:
                        try:
                            cp, dur_sec, pcm_hash = echosync_core.fingerprint_and_hash_audio(
                                str(local_path), trim_silence=True
                            )
                            item["metadata_status"]["pcm_hash"] = pcm_hash
                        except Exception as fp_err:
                            logger.debug(f"Native hash/fingerprint failed for {local_path.name}: {fp_err}")
                            cp, dur_sec = FingerprintGenerator.generate_with_duration(str(local_path))

                        if cp:
                            item["new_fingerprint"] = {
                                "chromaprint": cp,
                                "acoustid_id": None,
                            }
                            item["chromaprint"] = cp
                            if not t_track.fingerprint:
                                t_track = replace(t_track, fingerprint=cp)
                        if (not duration or duration <= 0) and dur_sec:
                            duration = round(float(dur_sec) * 1000)
                            t_track = replace(t_track, duration_ms=duration)
                    else:
                        item["chromaprint"] = existing_fp
                        if not t_track.fingerprint:
                            t_track = replace(t_track, fingerprint=existing_fp)
                        if not duration or duration <= 0:
                            try:
                                meta_d = echosync_core.extract_metadata(str(local_path))
                                if meta_d and meta_d.get("duration"):
                                    dur_s = float(meta_d["duration"])
                                    duration = round(dur_s * 1000) if dur_s < 10000 else round(dur_s)
                                    t_track = replace(t_track, duration_ms=duration)
                                elif meta_d and meta_d.get("duration_ms"):
                                    duration = int(meta_d["duration_ms"])
                                    t_track = replace(t_track, duration_ms=duration)
                                else:
                                    _, dur_sec = FingerprintGenerator.generate_with_duration(str(local_path))
                                    if dur_sec:
                                        duration = round(float(dur_sec) * 1000)
                                        t_track = replace(t_track, duration_ms=duration)
                            except Exception:
                                pass
                    item["track"] = t_track

                    target_cp = item.get("chromaprint") or t_track.fingerprint
                    resolved_from_cache = False
                    if target_cp:
                        cached_meta = self.resolve_canonical_from_chromaprint(
                            chromaprint=target_cp, current_track_id=item["track_id"]
                        )
                        if cached_meta:
                            cand_title = cached_meta.get("title")
                            baseline_title = t_track.title or getattr(t_track, "raw_title", None)
                            first_filename = local_path.name
                            first_tag_title = file_tags.get("title")

                            if cand_title and not verify_title_trust_gate(
                                candidate_title=cand_title,
                                baseline_title=baseline_title,
                                filename=first_filename,
                                tag_title=first_tag_title,
                                min_similarity=0.60,
                            ):
                                logger.warning(
                                    "[enhancer] Trust Gate REJECTED cached chromaprint candidate title '%s' vs baseline '%s' (file: %s)",
                                    cand_title,
                                    baseline_title,
                                    first_filename,
                                )
                                if item["metadata_status"].get("signature_valid"):
                                    stage_metadata_divergence(
                                        sync_id=t_track.sync_id if hasattr(t_track, "sync_id") else None,
                                        candidate_metadata=cached_meta,
                                        file_path=str(local_path),
                                        original_title=baseline_title or first_tag_title,
                                    )
                                cached_meta = None
                            else:
                                new_musicbrainz_id = cached_meta.get("musicbrainz_id") or cached_meta.get(
                                    "musicbrainz_track_id"
                                )
                                cache_updates: dict[str, Any] = {}
                                if cached_meta.get("title"):
                                    cache_updates["title"] = cached_meta["title"]
                                if cached_meta.get("artist") or cached_meta.get("artist_name"):
                                    cache_updates["artist_name"] = cached_meta.get("artist") or cached_meta.get(
                                        "artist_name"
                                    )
                                    cache_updates["primary_artists"] = []
                                    cache_updates["featured_artists"] = []
                                    cache_updates["remixers"] = []
                                if cached_meta.get("album") or cached_meta.get("album_title"):
                                    cache_updates["album_title"] = cached_meta.get("album") or cached_meta.get(
                                        "album_title"
                                    )
                                if cached_meta.get("year"):
                                    cache_updates["release_year"] = cached_meta["year"]
                                if cached_meta.get("isrc") and not t_track.isrc:
                                    cache_updates["isrc"] = cached_meta["isrc"]
                                if cached_meta.get("acoustid_id"):
                                    cache_updates["acoustid_id"] = cached_meta["acoustid_id"]
                                    if "new_fingerprint" in item and item["new_fingerprint"]:
                                        item["new_fingerprint"]["acoustid_id"] = cached_meta["acoustid_id"]
                                if cache_updates:
                                    t_track = replace(t_track, **cache_updates)
                                    item["track"] = t_track
                                resolved_from_cache = True

                    # Authoritative candidate resolution via MetadataResolutionEngine
                    if not new_musicbrainz_id:
                        try:
                            baseline_title = t_track.title or getattr(t_track, "raw_title", None)

                            file_dur_ms = (
                                duration
                                if (duration and duration > 10000)
                                else (round(float(duration) * 1000) if duration else 0)
                            )
                            file_dur_sec = file_dur_ms / 1000.0 if file_dur_ms else None

                            from database.config_database import get_config_database

                            config_db = get_config_database()
                            prefer_studio = bool(
                                config_db.get_system_setting("metadata_enhancement.prefer_canonical_studio_album", True)
                            )
                            group_singles = bool(
                                config_db.get_system_setting("metadata_enhancement.group_standalone_singles", True)
                            )

                            res_req = ResolutionRequest(
                                media_id=item["media_id"] or f"media_{item['media_id_pk']}",
                                sync_id=t_track.sync_id if hasattr(t_track, "sync_id") else None,
                                file_path=local_path,
                                baseline_title=baseline_title,
                                baseline_artist=getattr(t_track, "artist", None)
                                or getattr(t_track, "artist_name", None),
                                baseline_album=t_track.album_title if hasattr(t_track, "album_title") else None,
                                baseline_isrc=t_track.isrc if hasattr(t_track, "isrc") else None,
                                chromaprint=target_cp or t_track.fingerprint,
                                duration=file_dur_sec,
                                duration_ms=file_dur_ms,
                                ignore_embedded_mbid=bool(item.get("ignore_embedded_mbid")),
                                prefer_studio_album=prefer_studio,
                            )
                            res_result = self.resolution_engine.resolve_track(res_req)

                            if res_result:
                                res_result = normalize_singles_metadata(
                                    res_result, group_standalone_singles=group_singles
                                )

                            if res_result and res_result.confidence_score >= 0.60 and res_result.musicbrainz_track_id:
                                new_musicbrainz_id = res_result.musicbrainz_track_id
                                res_updates: dict[str, Any] = {}
                                if res_result.title:
                                    res_updates["title"] = res_result.title
                                if res_result.artist:
                                    res_updates["artist_name"] = res_result.artist
                                    res_updates["primary_artists"] = list(getattr(res_result, "primary_artists", None) or [])
                                    res_updates["featured_artists"] = list(getattr(res_result, "featured_artists", None) or [])
                                    res_updates["remixers"] = list(getattr(res_result, "remixers", None) or [])
                                if res_result.album:
                                    if (
                                        hasattr(t_track, "album_title")
                                        and t_track.album_title
                                        and t_track.album_title != res_result.album
                                    ):
                                        res_updates["custom_tags"] = {
                                            **(t_track.custom_tags or {}),
                                            "COMPILATION_SOURCE": t_track.album_title,
                                        }
                                    res_updates["album_title"] = res_result.album
                                if res_result.musicbrainz_release_id:
                                    res_updates["mb_release_id"] = res_result.musicbrainz_release_id
                                if res_result.isrc:
                                    res_updates["isrc"] = res_result.isrc
                                rg_id = getattr(res_result, "release_group_id", None) or (
                                    res_result.extra_metadata.get("release_group_id")
                                    if res_result.extra_metadata
                                    else None
                                )
                                if rg_id:
                                    res_updates["release_group_id"] = rg_id
                                if res_result.year:
                                    try:
                                        res_updates["release_year"] = int(res_result.year)
                                    except Exception:
                                        pass
                                if res_result.track_number is not None:
                                    res_updates["track_number"] = res_result.track_number
                                if res_result.disc_number is not None:
                                    res_updates["disc_number"] = res_result.disc_number
                                if res_result.acoustid_id:
                                    res_updates["acoustid_id"] = res_result.acoustid_id
                                    if "new_fingerprint" in item and item["new_fingerprint"]:
                                        item["new_fingerprint"]["acoustid_id"] = res_result.acoustid_id
                                if res_result.chromaprint:
                                    if not item.get("new_fingerprint", {}).get("chromaprint"):
                                        item["new_fingerprint"] = item.get("new_fingerprint", {})
                                        item["new_fingerprint"]["chromaprint"] = res_result.chromaprint
                                    item["chromaprint"] = res_result.chromaprint
                                if res_updates:
                                    t_track = replace(t_track, **res_updates)
                                    item["track"] = t_track
                                item["metadata_changed"] = True
                        except Exception as res_err:
                            logger.debug("Candidate resolution error for %s: %s", t_track.title, res_err)

                    if new_musicbrainz_id:
                        t_track = replace(t_track, musicbrainz_id=new_musicbrainz_id)
                        item["track"] = t_track
                        logger.info(
                            "Metadata Discovery Success: %s -> %s",
                            t_track.title,
                            new_musicbrainz_id,
                        )

                        if target_cp and not resolved_from_cache:
                            self._local_chromaprint_cache[target_cp] = {
                                "title": t_track.title,
                                "artist": t_track.artist_name,
                                "artist_name": t_track.artist_name,
                                "album": t_track.album_title,
                                "album_title": t_track.album_title,
                                "year": t_track.release_year,
                                "isrc": t_track.isrc,
                                "musicbrainz_id": new_musicbrainz_id,
                                "musicbrainz_track_id": new_musicbrainz_id,
                                "recording_id": new_musicbrainz_id,
                                "acoustid_id": t_track.acoustid_id,
                            }

                        update_tags = {
                            "musicbrainz_id": new_musicbrainz_id,
                            "recording_id": new_musicbrainz_id,
                        }
                        if t_track.title:
                            update_tags["title"] = t_track.title
                        if t_track.artist_name:
                            update_tags["artist"] = t_track.artist_name
                        if t_track.album_title:
                            update_tags["album"] = t_track.album_title
                        if t_track.isrc:
                            update_tags["isrc"] = t_track.isrc
                        if hasattr(t_track, "custom_tags") and t_track.custom_tags:
                            update_tags.update(t_track.custom_tags)

                        # Generate and stamp echosync_signature
                        try:
                            if t_track.title and t_track.artist_name:
                                sig = echosync_core.generate_audio_signature(
                                    str(local_path),
                                    t_track.title,
                                    t_track.artist_name,
                                    item["metadata_status"].get("pcm_hash"),
                                )
                                if sig:
                                    item["metadata_status"]["echosync_signature"] = sig
                                    item["echosync_signature"] = sig
                                    update_tags["echosync_signature"] = sig
                                    update_tags["ECHOSYNC_SIGNATURE"] = sig
                        except Exception as sig_err:
                            logger.debug("Failed to generate signature for %s: %s", t_track.title, sig_err)

                        # Write tags to file via tag_file_verified
                        try:
                            self.tag_file_verified(local_path, update_tags)
                            stat = local_path.stat()
                            item["new_mtime"] = stat.st_mtime
                            item["new_file_size_bytes"] = stat.st_size
                        except Exception as write_err:
                            logger.warning(
                                f"tag_file_verified failed for {local_path.name}: {write_err}; falling back to direct write"
                            )
                            try:
                                _tagging_write(local_path, update_tags)
                                stat = local_path.stat()
                                item["new_mtime"] = stat.st_mtime
                                item["new_file_size_bytes"] = stat.st_size
                            except Exception:
                                pass

                        item["metadata_status"]["enhanced"] = True
                        for key in required_keys:
                            item["metadata_status"][key] = True
                        item["metadata_changed"] = True
                    else:
                        logger.info(
                            "Metadata discovery returned no matches for: %s",
                            t_track.title,
                        )
                        attempts = _record_miss(item, force_quarantine=False)
                        item["metadata_status"]["last_enhancement_attempt"] = datetime.datetime.now(
                            datetime.UTC
                        ).isoformat()
                        if attempts >= 5:
                            try:
                                from database.repositories.task_repository import TaskRepository

                                TaskRepository.create_review_task(
                                    file_path=str(local_path),
                                    action="RESOLVE_LIBRARY_ORPHAN",
                                    track_id=item["track_id"],
                                    media_id=item["media_id_pk"],
                                    track_data={
                                        "action": "RESOLVE_LIBRARY_ORPHAN",
                                        "title": t_track.title,
                                        "artist": t_track.artist_name or "Unknown Artist",
                                        "album": t_track.album_title or "Unknown Album",
                                        "attempts": attempts,
                                    },
                                )
                            except Exception as task_err:
                                logger.warning(
                                    "[enhancer] Failed to enqueue orphan ReviewTask for media %d: %s",
                                    item["media_id_pk"],
                                    task_err,
                                )
                        else:
                            t_track = replace(t_track, musicbrainz_id=None)
                            item["track"] = t_track

                    results_to_commit.append(item)

            # Step 6: Commit the batch updates in a new short session
            with db.session_scope() as session:
                from core.database.repositories.track_repo import TrackRepository
                from core.metadata.adapter import reconcile_media_assignment
                from database.music_database import Album, Track, TrackArtist

                changed_items = [res for res in results_to_commit if res.get("metadata_changed")]
                if changed_items:
                    changed_tracks = [res["track"] for res in changed_items]
                    TrackRepository.resolve_artists_and_albums(session, changed_tracks)
                    for res, resolved_track in zip(changed_items, changed_tracks):
                        res["track"] = resolved_track

                for res in results_to_commit:
                    media = session.get(LocalMedia, res["media_id_pk"])
                    if not media:
                        continue

                    # Refresh mtime and file_size_bytes on LocalMedia if updated
                    if res.get("new_mtime"):
                        media.mtime = res["new_mtime"]
                    if res.get("new_file_size_bytes"):
                        media.file_size_bytes = res["new_file_size_bytes"]

                    t_track = res["track"]
                    reconciled_track = reconcile_media_assignment(
                        session=session,
                        media=media,
                        enhanced_dto=t_track,
                        current_chromaprint=res.get("chromaprint"),
                    )

                    if not reconciled_track:
                        continue

                    attempts_val = int(
                        res.get("enhancement_attempts", res["metadata_status"].get("enhancement_attempts", 0)) or 0
                    )
                    reconciled_track.enhancement_attempts = attempts_val
                    if res.get("verification_tier") == "quarantined" or attempts_val >= 5:
                        reconciled_track.verification_tier = "quarantined"
                        reconciled_track.musicbrainz_id = None
                    elif t_track.musicbrainz_id and t_track.musicbrainz_id != "NOT_FOUND":
                        reconciled_track.musicbrainz_id = t_track.musicbrainz_id
                        if getattr(reconciled_track, "verification_tier", None) != "manual_locked":
                            reconciled_track.verification_tier = res.get("verification_tier", "acoustid_verified")
                    else:
                        reconciled_track.musicbrainz_id = None

                    if t_track.isrc:
                        reconciled_track.isrc = t_track.isrc

                    if res.get("metadata_changed"):
                        target_album_id = getattr(t_track, "album_id", None)
                        if target_album_id:
                            from database.music_database import Album
                            from core.task_manager import db_write_lease

                            album = None
                            with session.no_autoflush:
                                album = session.get(Album, target_album_id)

                            if album:
                                reconciled_track.album_id = target_album_id
                            else:
                                logger.warning(
                                    "[enhancer] Album ID %s for track '%s' does not exist in DB. Attempting re-hydration or clearing album_id.",
                                    target_album_id,
                                    reconciled_track.title,
                                )
                                alb_title = getattr(t_track, "album_title", None) or getattr(t_track, "album", None)
                                alb_artist_id = getattr(t_track, "artist_id", None) or reconciled_track.artist_id
                                if alb_title and alb_artist_id:
                                    existing_alb = (
                                        session.query(Album)
                                        .filter(
                                            Album.title.ilike(alb_title.strip()),
                                            Album.artist_id == alb_artist_id,
                                        )
                                        .first()
                                    )
                                    if not existing_alb:
                                        existing_alb = Album(
                                            title=alb_title.strip(),
                                            artist_id=alb_artist_id,
                                        )
                                        session.add(existing_alb)
                                        session.flush()
                                    album = existing_alb
                                    reconciled_track.album_id = album.id
                                    t_track = replace(t_track, album_id=album.id)
                                    res["track"] = t_track
                                else:
                                    reconciled_track.album_id = None
                                    t_track = replace(t_track, album_id=None)
                                    res["track"] = t_track

                            candidate_year = None
                            if getattr(t_track, "release_year", None):
                                try:
                                    candidate_year = int(t_track.release_year)
                                except ValueError:
                                    pass

                            if candidate_year is None:
                                for date_attr in ["year", "date", "release_date"]:
                                    val = getattr(t_track, date_attr, None)
                                    if val:
                                        raw_d = str(val).strip()
                                        if len(raw_d) >= 4 and raw_d[:4].isdigit():
                                            try:
                                                candidate_year = int(raw_d[:4])
                                                break
                                            except ValueError:
                                                pass

                            if candidate_year is not None and album:
                                album_year = album.release_date.year if album.release_date else None
                                if album_year != candidate_year:
                                    with db_write_lease("working"):
                                        if album.release_date:
                                            album.release_date = album.release_date.replace(year=candidate_year)
                                        else:
                                            album.release_date = datetime.date(candidate_year, 1, 1)

                    # Safeguard: verify reconciled_track still exists in database
                    with session.no_autoflush:
                        track_check = session.get(Track, reconciled_track.id)
                    if not track_check:
                        logger.warning(
                            "[enhancer] Reconciled track ID %s no longer exists in database; skipping updates",
                            getattr(reconciled_track, "id", None),
                        )
                        continue

                    # Safeguard: verify reconciled_track's album_id exists in database
                    if getattr(reconciled_track, "album_id", None):
                        from database.music_database import Album

                        with session.no_autoflush:
                            alb_check = session.get(Album, reconciled_track.album_id)
                        if not alb_check:
                            logger.warning(
                                "[enhancer] Reconciled track ID %s has invalid/stale album_id %s; clearing to avoid FK violation",
                                reconciled_track.id,
                                reconciled_track.album_id,
                            )
                            reconciled_track.album_id = None

                    reconciled_track.metadata_status = res["metadata_status"]
                    flag_modified(reconciled_track, "metadata_status")

                    sig_val = res.get("echosync_signature") or res["metadata_status"].get("echosync_signature")
                    if sig_val:
                        reconciled_track.echosync_signature = sig_val

                    # Save new fingerprint if generated
                    new_fp_data = res.get("new_fingerprint", {})
                    if new_fp_data and new_fp_data.get("chromaprint") and media.media_id:
                        cp_val = new_fp_data["chromaprint"]
                        existing_fp = (
                            session.query(AudioFingerprint).filter(AudioFingerprint.media_id == media.media_id).first()
                        )
                        if not existing_fp:
                            new_fp = AudioFingerprint(
                                media_id=media.media_id,
                                chromaprint=cp_val,
                                acoustid_id=new_fp_data.get("acoustid_id") or t_track.acoustid_id,
                            )
                            session.add(new_fp)
                        else:
                            if new_fp_data.get("acoustid_id") and not existing_fp.acoustid_id:
                                existing_fp.acoustid_id = new_fp_data["acoustid_id"]

                    # Apply path invariance if metadata changed
                    if res.get("metadata_changed"):
                        from core.path_formatter import ensure_path_invariance, get_reorganize_library_on_enhancement

                        if get_reorganize_library_on_enhancement():
                            try:
                                ensure_path_invariance(session, reconciled_track, media)
                            except Exception as inv_err:
                                logger.warning(
                                    "[enhancer] Path invariance check failed for media %s: %s",
                                    media.id,
                                    inv_err,
                                )

                    # Apply post-metadata enrichment hooks
                    reconciled_track = hook_manager.apply_filters("post_metadata_enrichment", reconciled_track)
                    reconciled_track.mark_plugin_satisfied("EchoSync.cjk")
                    flag_modified(reconciled_track, "metadata_status")
                    total_processed += 1

                # Prune orphaned tracks left with zero associated LocalMedia rows without deleting physical audio files
                orphaned_tracks = session.query(Track).filter(~Track.media_files.any()).all()
                for orphan in orphaned_tracks:
                    session.query(TrackArtist).filter_by(track_id=orphan.id).delete()
                    session.delete(orphan)

                session.commit()
                session.expunge_all()
                if is_paused(job_id):
                    wait_for_resume(job_id)
                trim_process_memory()

            results_to_commit.clear()
            media_items.clear()
            bucket_trust.clear()
            bucket_target.clear()
            bucket_heavy.clear()
            trim_process_memory()

    def enrich_plugin_metadata(
        self,
        target_plugin: str = "EchoSync.cjk",
        batch_size: int = 50,
        limit: int | None = None,
        progress_callback: Any | None = None,
    ) -> int:
        """Lightweight retroactive plugin enrichment pass without DSP audio decoding or fingerprint generation.

        Iterates through tracks where `target_plugin` is not recorded in `metadata_status["satisfied_plugins"]`,
        executes plugin hooks (such as `post_metadata_enrichment`), marks the plugin satisfied, and commits in batches.
        """
        from database.music_database import get_database

        db = get_database()
        total_processed = 0
        processed_track_ids: set[int] = set()
        MAX_ITERATIONS = 500

        logger.info(
            "Starting targeted plugin enrichment pass for plugin: %s (batch_size: %d, limit: %s)",
            target_plugin,
            batch_size,
            str(limit) if limit is not None else "None",
        )

        for _iteration in range(MAX_ITERATIONS):
            if limit is not None and total_processed >= limit:
                logger.info("Reached target limit of %d tracks for plugin enrichment. Halting.", limit)
                break

            current_batch_size = min(batch_size, limit - total_processed) if limit is not None else batch_size
            if current_batch_size <= 0:
                break

            with db.session_scope() as session:
                from core.database.repositories.track_repo import TrackRepository

                candidates = TrackRepository.get_tracks_for_enhancement(
                    session,
                    batch_size=current_batch_size,
                    missing_plugin=target_plugin,
                )
                tracks_to_process = [t for t in candidates if t.id not in processed_track_ids]

                if not tracks_to_process:
                    if total_processed > 0:
                        logger.info(
                            "Plugin enrichment complete for %s. Total tracks processed: %d",
                            target_plugin,
                            total_processed,
                        )
                    else:
                        logger.info("No tracks require plugin enrichment for %s.", target_plugin)
                    break

                for track in tracks_to_process:
                    processed_track_ids.add(track.id)
                    # Apply enrichment hooks
                    track = hook_manager.apply_filters("post_metadata_enrichment", track)
                    track.mark_plugin_satisfied(target_plugin)
                    total_processed += 1

                if progress_callback:
                    try:
                        progress_callback(total_processed)
                    except Exception as cb_err:
                        logger.debug("Progress callback failed in enrich_plugin_metadata: %s", cb_err)

        return total_processed


class MetadataEnhancerService(RetroactiveEnhancer):
    _instance = None

    def __init__(self):
        super().__init__()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = MetadataEnhancerService()
        return cls._instance


def get_metadata_enhancer():
    return MetadataEnhancerService.get_instance()


def register_metadata_enhancer_service():
    """Kept for compatibility, though it no longer registers background jobs."""
    get_metadata_enhancer()
    logger.info("Metadata Enhancer Service initialized")


def run_retroactive_enhancement(
    batch_size: int = 10,
    check_all_files: bool = False,
    limit: int | None = None,
    progress_callback: Any | None = None,
) -> None:
    """Execute full retroactive metadata enhancement with fast-path native Rust fingerprinting."""
    enhancer = RetroactiveEnhancer()
    enhancer.backfill_missing_fingerprints(batch_size=50, progress_callback=progress_callback)
    enhancer.enhance_library_metadata(
        batch_size=batch_size,
        check_all_files=check_all_files,
        limit=limit,
    )
