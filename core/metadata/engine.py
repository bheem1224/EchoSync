"""Authoritative Metadata Resolution Engine for EchoSync.

Unifies the 5-stage resolution waterfall:
1. Physical DSP (probe channel count > 2 to skip Chromaprint; extract duration + chromaprint)
2. Local Chromaprint Cache (short-circuit via music_library.db peer tracks with title trust gate)
3. AcoustID Resolution with Picard Disambiguation (filter/penalize remixes, boost studio albums, enforce dynamic duration window)
4. ISRC Resolution (provider-agnostic ISRC lookup if Stage 3 misses)
5. Scoped Text Waterfall (sanitized title prefix, strict recording: + artist: search, block artist-only discography leaks)
"""

from __future__ import annotations

import difflib
import math
import re
from pathlib import Path
from typing import Any

from core.models import EchosyncTrack
from core.matching_engine.fingerprinting import FingerprintGenerator
from core.matching_engine.matching_engine import WeightedMatchingEngine
from core.matching_engine.scoring_profile import PROFILE_EXACT_SYNC
from core.matching_engine.text_utils import normalize_title
from core.matching_engine.track_parser import sanitize_soundtrack_title
from core.matching_engine.trust_gate import (
    clean_title_from_filename,
    is_cross_script,
    is_generic_title,
    sanitize_title_from_filename,
    should_bypass_filename_trust_gate,
    verify_title_trust_gate,
)
from core.metadata.schemas import (
    AliasResolutionContext,
    EntityAliasProposal,
    ResolutionRequest,
)
from core.tiered_logger import get_logger

logger = get_logger("core.metadata.engine")

from core.metadata.plugins import get_acoustid_plugin, get_musicbrainz_plugin
from core.metadata.isrc_registry import calculate_isrc_penalty_or_bonus
from core.metadata.scoring import (
    calculate_acoustid_duration_weight,
    calculate_popularity_bonus,
    calculate_text_duration_weight,
    score_acoustid_candidate,
)
from core.metadata.cache import ChromaprintCache
from core.metadata.dsp import extract_physical_tags, probe_physical_audio


def _add_diagnostic(
    request: Any,
    stage: str,
    status: str,
    message: str,
    details: dict[str, Any] | None = None,
    candidates: list[dict[str, Any]] | None = None,
) -> None:
    if request is None:
        return
    if not hasattr(request, "_diagnostics") or request._diagnostics is None:
        request._diagnostics = []
    entry: dict[str, Any] = {
        "stage": stage,
        "status": status,
        "message": message,
        "details": details or {},
    }
    if candidates is not None:
        entry["candidates"] = candidates
    request._diagnostics.append(entry)


_UNSET = object()


def _create_resolved_track(
    media_id: str | None = None,
    sync_id: str | None = None,
    title: str = "",
    artist: str = "",
    album: str | None = None,
    year: int | None = None,
    track_number: int | None = None,
    disc_number: int | None = None,
    musicbrainz_track_id: str | None = None,
    musicbrainz_release_id: str | None = None,
    acoustid_id: str | None = None,
    chromaprint: str | None = None,
    duration_ms: int = 0,
    isrc: str | None = None,
    confidence_score: float = 0.0,
    resolution_method: str | None = None,
    extra_metadata: dict[str, Any] | None = None,
    file_path: str | Path | None = None,
    diagnostics: list[dict[str, Any]] | None = None,
    request: Any = None,
    edition: Any = _UNSET,
) -> EchosyncTrack:
    from core.models import EchosyncMedia, classify_version_type
    from core.matching_engine.track_parser import (
        decompose_artists,
        extract_version_descriptors,
        normalize_track_dto,
        sanitize_soundtrack_title,
    )

    clean_title, extracted_film = sanitize_soundtrack_title(title or "", album=album)
    title = clean_title
    final_album = album or ""
    # If album is missing or identical to track title, use extracted film provenance
    if extracted_film and (not final_album or final_album.strip().lower() == clean_title.strip().lower()):
        final_album = f"{extracted_film} (Soundtrack)"

    clean_t, ext_ver, ext_ed = extract_version_descriptors(title)
    clean_alb, alb_ver, alb_ed = extract_version_descriptors(final_album or "") if final_album else (None, None, None)
    if edition is _UNSET:
        edition = ext_ed or alb_ed
    version = ext_ver or alb_ver
    final_album = clean_alb if clean_alb else (final_album or "")

    roles = decompose_artists(artist or "")
    primary = roles.get("primary", [artist]) if artist else []
    featured = roles.get("featured", [])
    remixers = roles.get("remixer", [])

    final_diagnostics = (
        diagnostics
        if diagnostics is not None
        else (
            list(request._diagnostics)
            if (request and hasattr(request, "_diagnostics") and request._diagnostics)
            else []
        )
    )

    resolved_duration_ms = duration_ms if duration_ms and duration_ms > 0 else None
    track = EchosyncTrack(
        raw_title=title or "",
        title=clean_t or title or "",
        display_title=title or "",
        artist_name=artist or "",
        album_title=final_album,
        edition=edition,
        version=version,
        version_type=classify_version_type(version, edition),
        sync_id=sync_id,
        duration_ms=resolved_duration_ms,
        track_number=track_number,
        disc_number=disc_number,
        release_year=year,
        primary_artists=primary,
        featured_artists=featured,
        remixers=remixers,
        musicbrainz_id=musicbrainz_track_id,
        mb_release_id=musicbrainz_release_id,
        acoustid_id=acoustid_id,
        fingerprint=chromaprint,
        isrc=isrc,
        confidence_score=confidence_score,
        resolution_method=resolution_method,
        extra_metadata=extra_metadata or {},
        diagnostics=final_diagnostics,
        media=[
            EchosyncMedia(
                media_id=media_id,
                file_path=str(file_path) if file_path else None,
                duration_ms=resolved_duration_ms,
            )
        ]
        if (media_id or file_path)
        else [],
    )
    return normalize_track_dto(track)


def _extract_release_details(
    meta: Any,
    recording_id: str | None = None,
    fallback_year: int | None = None,
    fallback_track: int | None = None,
    fallback_disc: int | None = None,
) -> tuple[int | None, int | None, int | None]:
    """Extract (year, track_number, disc_number) from canonical release metadata."""
    if not meta:
        return fallback_year, fallback_track, fallback_disc

    if not isinstance(meta, dict):
        year = getattr(meta, "year", None) or getattr(meta, "release_year", None) or fallback_year
        track_num = getattr(meta, "track_number", None) or fallback_track
        disc_num = getattr(meta, "disc_number", None) or fallback_disc
        return year, track_num, disc_num

    # 1. Year Extraction
    extracted_year: int | None = None
    raw_year = (
        meta.get("year")
        or meta.get("canonical_year")
        or meta.get("date")
        or meta.get("first-release-date")
        or meta.get("first_release_date")
        or meta.get("release_date")
    )
    if raw_year:
        try:
            m = re.search(r"\b(19\d\d|20\d\d)\b", str(raw_year))
            if m:
                extracted_year = int(m.group(1))
            else:
                extracted_year = int(str(raw_year)[:4])
        except (ValueError, TypeError):
            extracted_year = None

    if extracted_year is None:
        extracted_year = fallback_year

    # 2. Track & Disc Number Extraction
    extracted_track: int | None = None
    extracted_disc: int | None = None

    raw_track = meta.get("track_number") or meta.get("track")
    if raw_track is not None:
        try:
            extracted_track = int(str(raw_track).split("/")[0].strip())
        except (ValueError, TypeError):
            extracted_track = None

    raw_disc = meta.get("disc_number") or meta.get("disc")
    if raw_disc is not None:
        try:
            extracted_disc = int(str(raw_disc).split("/")[0].strip())
        except (ValueError, TypeError):
            extracted_disc = None

    # If track or disc is missing, inspect nested releases and media
    if extracted_track is None or extracted_disc is None:
        rec_id = recording_id or meta.get("recording_id") or meta.get("id") or meta.get("musicbrainz_track_id")
        releases = meta.get("releases") or []
        target_rel_id = meta.get("release_id") or meta.get("musicbrainz_release_id")

        target_releases = [r for r in releases if isinstance(r, dict) and r.get("id") == target_rel_id]
        candidate_releases = target_releases if target_releases else [r for r in releases if isinstance(r, dict)]

        for rel in candidate_releases:
            if extracted_year is None and rel.get("date"):
                m = re.search(r"\b(19\d\d|20\d\d)\b", str(rel.get("date")))
                if m:
                    extracted_year = int(m.group(1))

            media = rel.get("media") or []
            for medium in media:
                if not isinstance(medium, dict):
                    continue
                med_pos = medium.get("position") or 1
                try:
                    disc_val = int(med_pos)
                except (ValueError, TypeError):
                    disc_val = 1

                for track in medium.get("tracks") or []:
                    if not isinstance(track, dict):
                        continue
                    t_rec = track.get("recording") or {}
                    t_rec_id = t_rec.get("id") if isinstance(t_rec, dict) else None
                    if rec_id and t_rec_id == rec_id:
                        raw_pos = track.get("number") or track.get("position")
                        try:
                            extracted_track = int(str(raw_pos).split("/")[0].strip())
                        except (ValueError, TypeError):
                            pass
                        extracted_disc = disc_val
                        break
                if extracted_track is not None:
                    break
            if extracted_track is not None:
                break

    final_track = extracted_track if extracted_track is not None else fallback_track
    final_disc = extracted_disc if extracted_disc is not None else fallback_disc

    return extracted_year, final_track, final_disc


def extract_filename_title(file_path: str) -> str:
    """Derive a clean title string from a file path by stripping extension, leading
    disc/track-number prefixes, and trailing copy markers.

    Examples:
        "01 - There's Nothing Holdin' Me Back.flac" -> "There's Nothing Holdin' Me Back"
        "02_Closer.mp3"                              -> "Closer"
        "cd1-03 Yellow.flac"                         -> "Yellow"
        "Track 07 - Hello.mp3"                       -> "Hello"
        "17 - So Long (21).flac"                     -> "So Long"
        "05 - Song [1].mp3"                          -> "Song"
    """
    import os as _os

    filename = _os.path.basename(file_path)
    base = _os.path.splitext(filename)[0]

    # 1. Structured TrackParser extraction
    try:
        from core.matching_engine.track_parser import TrackParser

        parsed = TrackParser.parse_filename(filename)
        if parsed and parsed.title and not is_generic_title(parsed.title):
            cleaned = re.sub(r"\s*[\(\[]\d+[\)\]]$", "", parsed.title).strip()
            if cleaned:
                return cleaned
    except Exception:
        pass

    # 2. Strip leading disc/track number tokens: "01 - ", "02.", "cd1-03 ", "[07] ", "1_", etc.
    cleaned = re.sub(
        r"^(\d+[\-_]\d+|\d+|\[\d+\]|cd\d+[\-_]?\d*)[\s.\-_]+",
        "",
        base,
        flags=re.IGNORECASE,
    ).strip()

    # 3. Strip trailing copy markers e.g. " (21)", " [1]"
    cleaned = re.sub(r"\s*[\(\[]\d+[\)\]]$", "", cleaned).strip()


def compute_dynamic_duration_threshold(sim_score: float) -> float:
    """Compute dynamic duration threshold based on waveform similarity score.

    - Waveform similarity <= 80% => threshold = 2.0s.
    - Waveform similarity >= 95% => threshold = 5.0s.
    - Linearly interpolate between 2.0s and 5.0s for similarities between 80% and 95%.
    """
    # Normalize to 0.0 - 1.0
    norm_sim = sim_score / 100.0 if sim_score > 1.0 else sim_score
    if norm_sim <= 0.80:
        return 2.0
    if norm_sim >= 0.95:
        return 5.0
    # Lerp between 0.80 and 0.95
    progress = (norm_sim - 0.80) / 0.15
    return 2.0 + (progress * 3.0)


def compute_dynamic_duration_bounds(sim_score: float) -> tuple[float, float]:
    """Compute both base neutral window (T_base) and maximum limit (T_limit)
    scaled by acoustic similarity.
    """
    s_norm = sim_score / 100.0 if sim_score > 1.0 else sim_score
    if s_norm <= 0.80:
        return 2.0, 2.0
    if s_norm >= 0.95:
        return 3.5, 5.0

    # Linear interpolation between 0.80 and 0.95
    progress = (s_norm - 0.80) / 0.15
    base_sec = 2.0 + (progress * 1.5)   # 2.0s -> 3.5s
    limit_sec = 2.0 + (progress * 3.0)  # 2.0s -> 5.0s
    return round(base_sec, 3), round(limit_sec, 3)


_calculate_dynamic_duration_threshold = compute_dynamic_duration_threshold


class MetadataResolutionEngine:
    """Authoritative metadata resolution engine ensuring uniform behavior across

    Auto-Importer, Retroactive Enhancer, and Manual Review.
    """

    def __init__(
        self,
        acoustid_provider: Any | None = None,
        metadata_provider: Any | None = None,
        spotify_provider: Any | None = None,
        hook_manager: Any | None = None,
    ) -> None:
        self._acoustid_provider = acoustid_provider
        self._metadata_provider = metadata_provider
        self._spotify_provider = spotify_provider
        self._hook_manager = hook_manager
        self.cache = ChromaprintCache()
        self.matcher = WeightedMatchingEngine(PROFILE_EXACT_SYNC)

    @property
    def _chromaprint_cache(self) -> dict[str, Any]:
        return self.cache._cache

    def invalidate_cache(self, chromaprint: str | None = None) -> None:
        """Invalidate in-memory chromaprint cache entry or entire cache."""
        self.cache.invalidate(chromaprint)

    @property
    def hook_manager(self) -> Any:
        if self._hook_manager is not None:
            return self._hook_manager
        from core.hook_manager import hook_manager

        return hook_manager

    def _get_acoustid_plugin(self) -> Any | None:
        return get_acoustid_plugin(self._acoustid_provider)

    def _get_mb_plugin(self) -> Any | None:
        return get_musicbrainz_plugin(self._metadata_provider)

    def score_candidate(
        self,
        candidate: dict[str, Any],
        baseline_title: str,
        file_duration_ms: int,
        baseline_artist: str | None = None,
        baseline_album: str | None = None,
        filename: str | None = None,
        prefer_studio_album: bool = True,
        sim_score: float | None = None,
    ) -> float:
        """Score AcoustID recording candidate by duration proximity, variant disambiguation penalties,
        and canonical studio release weighting using WeightedMatchingEngine(PROFILE_EXACT_SYNC).
        """
        cand_score = sim_score if sim_score is not None else candidate.get("score")
        return score_acoustid_candidate(
            matcher=self.matcher,
            candidate=candidate,
            baseline_title=baseline_title,
            file_duration_ms=file_duration_ms,
            baseline_artist=baseline_artist,
            baseline_album=baseline_album,
            filename=filename,
            prefer_studio_album=prefer_studio_album,
            sim_score=cand_score,
        )

    def resolve_track(
        self,
        request: ResolutionRequest | EchosyncTrack,
        enabled_stages: list[str] | None = None,
    ) -> EchosyncTrack:
        """Resolve track metadata through the authoritative 6-stage resolution waterfall.

        Accepts either an EchosyncTrack (baseline domain model) or a ResolutionRequest.
        Returns a finalized, fully hydrated EchosyncTrack domain model.
        """
        if isinstance(request, EchosyncTrack):
            file_p = Path(request.file_path) if request.file_path else Path("")
            req = ResolutionRequest(
                media_id=request.media_id or (f"media_{file_p.stem}" if file_p else "media_default"),
                file_path=file_p,
                sync_id=request.sync_id,
                baseline_title=request.raw_title or request.title,
                baseline_artist=request.artist_name or (request.artist if hasattr(request, "artist") else ""),
                baseline_album=request.album_title or (request.album if hasattr(request, "album") else ""),
                baseline_isrc=request.isrc,
                chromaprint=request.fingerprint,
                duration=float(request.duration_ms / 1000.0) if request.duration_ms else None,
                duration_ms=request.duration_ms,
                track=request,
            )
        else:
            req = request
        """Resolve track metadata through the authoritative 6-stage resolution waterfall.

        When ``enabled_stages`` is provided, only the listed stages are executed
        (e.g. ``["acoustid"]``, ``["isrc"]``, ``["text_waterfall"]``) using the exact
        same stage implementations and trust/veto gates as the full pipeline.
        """
        stage_filter: set[str] | None = None
        if enabled_stages:
            alias = {"musicbrainz": "text_waterfall", "mb": "text_waterfall"}
            stage_filter = {
                alias.get(str(s).strip().lower(), str(s).strip().lower())
                for s in enabled_stages
                if str(s).strip()
            } or None

        # ── Authoritative Waterfall (Full or Stage-Filtered) ───────────────────
        result = self._execute_waterfall(req, enabled_stages=stage_filter)

        # ── Stage 6: Entity Alias Resolution ──────────────────────────────────
        if stage_filter is None or (result and result.sync_id):
            from dataclasses import replace as _replace

            result = _replace(result, alias_proposals=self._resolve_aliases(req, result))
        return result

    # Alias for uniform resolution engine invocations
    resolve_track_metadata = resolve_track

    def _resolve_aliases(self, request: ResolutionRequest, result: EchosyncTrack) -> list[EntityAliasProposal]:
        """Stage 6: Query active language packs and plugins for entity alias proposals."""
        from dataclasses import replace

        if not result.sync_id and request.sync_id:
            result = replace(result, sync_id=request.sync_id)

        if not result.sync_id:
            return []

        artist_mbids: list[str] = []
        if getattr(result, "musicbrainz_artist_id", None):
            artist_mbids.append(result.musicbrainz_artist_id)
        if result.extra_metadata and "artist_mbid" in result.extra_metadata:
            mb = result.extra_metadata["artist_mbid"]
            if mb and mb not in artist_mbids:
                artist_mbids.append(mb)

        context = AliasResolutionContext(
            sync_id=result.sync_id,
            media_id=result.media_id,
            title=result.title,
            artist=result.artist,
            album=result.album,
            musicbrainz_track_id=result.musicbrainz_track_id,
            artist_mbids=artist_mbids,
            track_artist_ids=getattr(result, "track_artist_ids", []) or [],
        )

        try:
            hook_results = self.hook_manager.execute_hook("resolve_entity_aliases", context)
            valid_proposals: list[EntityAliasProposal] = []
            for prop in hook_results:
                try:
                    if isinstance(prop, EntityAliasProposal):
                        valid_proposals.append(prop)
                    elif isinstance(prop, dict):
                        valid_proposals.append(EntityAliasProposal(**prop))
                    else:
                        logger.warning(
                            "[metadata_engine] Dropping invalid alias proposal type: %s",
                            type(prop),
                        )
                except Exception as item_err:
                    logger.warning(
                        "[metadata_engine] Dropping malformed alias proposal: %s (%s)",
                        prop,
                        item_err,
                    )
            return valid_proposals
        except Exception as e:
            logger.warning(f"[metadata_engine] Error resolving entity aliases for sync_id={result.sync_id}: {e}")
            return []

    def _execute_waterfall(
        self, request: ResolutionRequest, enabled_stages: set[str] | None = None
    ) -> EchosyncTrack:
        from dataclasses import replace

        if not hasattr(request, "_diagnostics") or request._diagnostics is None:
            request._diagnostics = []
        result = self._execute_waterfall_inner(request, enabled_stages=enabled_stages)
        is_forced = bool(
            getattr(request, "force_mode", False)
            or getattr(request, "force_recheck", False)
            or getattr(request, "dry_run", False)
            or getattr(request, "ignore_embedded_mbid", False)
        )
        updates: dict[str, Any] = {}
        if (
            not is_forced
            and hasattr(request, "_signature_locked_title")
            and hasattr(request, "_signature_locked_artist")
        ):
            updates["raw_title"] = request._signature_locked_title
            updates["title"] = request._signature_locked_title
            updates["artist_name"] = request._signature_locked_artist
            if result.resolution_method and not str(result.resolution_method).startswith("signature_verified"):
                updates["resolution_method"] = f"signature_verified_merged_with_{result.resolution_method}"
            updates["confidence_score"] = 1.0
        if (
            (not result.diagnostics or len(result.diagnostics) == 0)
            and hasattr(request, "_diagnostics")
            and request._diagnostics
        ):
            updates["diagnostics"] = list(request._diagnostics)
        cached_audio_analysis = getattr(request, "_audio_analysis", None)
        if cached_audio_analysis is not None:
            existing_extra = dict(getattr(result, "extra_metadata", None) or {})
            if "audio_analysis" not in existing_extra:
                existing_extra["audio_analysis"] = cached_audio_analysis
                updates["extra_metadata"] = existing_extra
        if updates:
            result = replace(result, **updates)
        return result

    def _execute_waterfall_inner(
        self, request: ResolutionRequest, enabled_stages: set[str] | None = None
    ) -> EchosyncTrack:
        """Execute stages 1-5 of the resolution waterfall (or only ``enabled_stages``)."""
        file_path = Path(request.file_path)

        # ── Stage 1: Physical Inspection ──────────────────────────────────────
        raw_tags = extract_physical_tags(file_path)

        if not file_path.exists() and not raw_tags and not request.baseline_title and not request.baseline_isrc:
            logger.warning(
                "[resolution_engine] File not found on disk and no metadata: %s",
                request.file_path,
            )
            _add_diagnostic(
                request,
                "Stage 1: Physical Inspection",
                "miss",
                f"File not found on disk ({request.file_path}) and no baseline metadata provided.",
                {"file_path": str(request.file_path)},
            )
            return _create_resolved_track(
                media_id=request.media_id,
                sync_id=request.sync_id,
                title=request.baseline_title or file_path.stem,
                artist=request.baseline_artist or "Unknown Artist",
                album=request.baseline_album,
                confidence_score=0.0,
                resolution_method="text_waterfall",
                request=request,
            )

        # Determine channel count: probe header tags or assume stereo
        channels = 2
        try:
            raw_ch = raw_tags.get("channels")
            if raw_ch is not None:
                channels = int(raw_ch)
        except (ValueError, TypeError):
            channels = 2

        # Extract duration from physical header if present
        duration_ms = 0
        raw_dur = raw_tags.get("duration_ms")
        if raw_dur is not None:
            try:
                duration_ms = int(raw_dur)
            except (ValueError, TypeError):
                duration_ms = 0
        elif raw_tags.get("duration") is not None:
            try:
                d_sec = float(raw_tags["duration"])
                duration_ms = round(d_sec * 1000) if d_sec < 10000 else round(d_sec)
            except (ValueError, TypeError):
                duration_ms = 0

        if request.duration_ms and duration_ms <= 0:
            duration_ms = request.duration_ms
        elif request.duration and duration_ms <= 0:
            d_val = float(request.duration)
            duration_ms = round(d_val * 1000) if d_val < 10000 else round(d_val)

        baseline_track = probe_physical_audio(
            file_path=file_path,
            channels=channels,
            duration_ms=duration_ms,
            existing_chromaprint=request.chromaprint,
            log_prefix="[resolution_engine]",
        )
        chromaprint = baseline_track.fingerprint
        duration_ms = baseline_track.duration_ms or duration_ms
        if chromaprint:
            request.chromaprint = chromaprint
        baseline_extra = getattr(baseline_track, "extra_metadata", None) or {}
        if isinstance(baseline_extra, dict) and "audio_analysis" in baseline_extra:
            request._audio_analysis = baseline_extra["audio_analysis"]

        _add_diagnostic(
            request,
            "Stage 1: Physical Inspection",
            "executed",
            f"Physical audio inspection complete for {file_path.name}. Channels: {channels}, Duration: {duration_ms}ms, Chromaprint: {'present' if chromaprint else 'missing'}.",
            {
                "file_path": str(file_path),
                "channels": channels,
                "duration_ms": duration_ms,
                "chromaprint_present": bool(chromaprint),
            },
        )

        tag_title = raw_tags.get("title")
        tag_artist = raw_tags.get("artist") or raw_tags.get("artist_name")
        tag_album = raw_tags.get("album") or raw_tags.get("album_title")
        tag_isrc = raw_tags.get("isrc") or request.baseline_isrc
        tag_track_num = raw_tags.get("track_number") or raw_tags.get("tracknumber")
        tag_disc_num = raw_tags.get("disc_number") or raw_tags.get("discnumber")
        tag_year = raw_tags.get("year") or raw_tags.get("date")

        parsed_track_num: int | None = None
        if tag_track_num:
            try:
                parsed_track_num = int(str(tag_track_num).split("/")[0].strip())
            except (ValueError, TypeError):
                parsed_track_num = None

        parsed_disc_num: int | None = None
        if tag_disc_num:
            try:
                parsed_disc_num = int(str(tag_disc_num).split("/")[0].strip())
            except (ValueError, TypeError):
                parsed_disc_num = None

        parsed_year: int | None = None
        if tag_year:
            try:
                parsed_year = int(str(tag_year)[:4])
            except (ValueError, TypeError):
                parsed_year = None

        # Determine effective baseline text
        baseline_title = (
            request.baseline_title
            or (str(tag_title).strip() if tag_title else None)
            or sanitize_title_from_filename(file_path.name)
        )
        baseline_artist = request.baseline_artist or (str(tag_artist).strip() if tag_artist else None) or ""
        baseline_album = request.baseline_album or (str(tag_album).strip() if tag_album else None) or ""

        # Extract clean title directly from physical filename
        sanitized_file_title = clean_title_from_filename(file_path.name)
        filename_is_identifiable = bool(sanitized_file_title and not is_generic_title(sanitized_file_title))

        # Check if physical filename stem contradicts the effective baseline_title (request or embedded tag)
        filename_contradicts_baseline = False
        effective_check_title = request.baseline_title or (str(tag_title).strip() if tag_title else None)
        if (
            filename_is_identifiable
            and effective_check_title
            and not is_cross_script(effective_check_title, sanitized_file_title)
        ):
            base_file_sim = difflib.SequenceMatcher(
                None,
                effective_check_title.lower().strip(),
                sanitized_file_title.lower().strip(),
            ).ratio()
            if base_file_sim < 0.60:
                filename_contradicts_baseline = True

        def _is_corrupted_or_placeholder_identity(t_val: str | None, a_val: str | None) -> bool:
            t_s = str(t_val or "").strip()
            a_s = str(a_val or "").strip()
            if not t_s or not a_s:
                return True
            # Reject mojibake / question-mark-only strings (e.g. "???", "????????")
            if not re.sub(r"[?\ufffd\s._-]+", "", t_s) or not re.sub(r"[?\ufffd\s._-]+", "", a_s):
                return True
            a_low = a_s.lower()
            if a_low.startswith("unknown") or a_low in ("various artists", "va", "n/a", "none"):
                return True
            t_low = t_s.lower()
            if t_low.startswith("unknown") or is_generic_title(t_s):
                return True
            return False

        # ── Stage 0: Zero-Trust Signature Gate (ECHOSYNC_SIGNATURE) ───────────
        signature_valid: bool = False
        sig_tag = raw_tags.get("echosync_signature") or raw_tags.get("ECHOSYNC_SIGNATURE")

        force_mode = bool(
            getattr(request, "force_mode", False)
            or getattr(request, "force_recheck", False)
            or getattr(request, "dry_run", False)
            or getattr(request, "ignore_embedded_mbid", False)
            or enabled_stages is not None
        )

        if force_mode:
            logger.info("[resolution_engine] Force mode active; bypassing Stage 0 signature short-circuit.")
            _add_diagnostic(
                request,
                "Stage 0: Signature Gate",
                "bypassed",
                "Force mode active; bypassing Stage 0 signature short-circuit.",
                {"force_mode": True, "signature_present": bool(sig_tag)},
            )
        elif sig_tag and _is_corrupted_or_placeholder_identity(baseline_title, baseline_artist):
            logger.warning(
                "[resolution_engine] Stage 0 REJECTED on %s: signature covers placeholder or corrupted metadata ('%s' - '%s'). Voiding signature.",
                file_path.name,
                baseline_artist,
                baseline_title,
            )
            request.signature_failed = True
            request.untrusted_tags = True
            _add_diagnostic(
                request,
                "Stage 0: Signature Gate",
                "failed",
                f"Signature covers placeholder/corrupted metadata ('{baseline_artist}' - '{baseline_title}'); voiding.",
                {"signature": str(sig_tag), "valid": False},
            )
        elif sig_tag and filename_contradicts_baseline and not request.baseline_title:
            logger.warning(
                "[resolution_engine] Stage 0 REJECTED on %s: signed tag title '%s' contradicts physical filename '%s'. Voiding signature.",
                file_path.name,
                baseline_title,
                sanitized_file_title,
            )
            request.signature_failed = True
            request.untrusted_tags = True
            _add_diagnostic(
                request,
                "Stage 0: Signature Gate",
                "failed",
                f"Signed tag title '{baseline_title}' contradicts filename '{sanitized_file_title}'; voiding.",
                {"signature": str(sig_tag), "valid": False},
            )
        elif sig_tag and baseline_title and baseline_artist:
            try:
                import echosync_core

                if hasattr(echosync_core, "verify_audio_signature"):
                    signature_valid = bool(
                        echosync_core.verify_audio_signature(
                            str(file_path), str(baseline_title), str(baseline_artist), str(sig_tag).strip()
                        )
                    )
                    if signature_valid:
                        logger.info(
                            "[resolution_engine] Stage 0 HIT (Verified ECHOSYNC_SIGNATURE): %s. Locking Title/Artist for partial merge.",
                            file_path.name,
                        )
                        # Lock the title and artist for partial merge at the end
                        request._signature_locked_title = baseline_title
                        request._signature_locked_artist = baseline_artist
                        _add_diagnostic(
                            request,
                            "Stage 0: Signature Gate",
                            "hit",
                            f"Verified ECHOSYNC_SIGNATURE on {file_path.name}. Title and Artist locked for merge.",
                            {"signature": str(sig_tag), "valid": True},
                        )
                    else:
                        logger.warning(
                            "[resolution_engine] Stage 0 FAILED: ECHOSYNC_SIGNATURE mismatch/tampering detected on %s",
                            file_path.name,
                        )
                        if request:
                            request.signature_failed = True
                            request.untrusted_tags = True
                        _add_diagnostic(
                            request,
                            "Stage 0: Signature Gate",
                            "failed",
                            f"Signature verification failed on {file_path.name}: mismatch or tampering detected.",
                            {"signature": str(sig_tag), "valid": False},
                        )
            except Exception as sig_err:
                logger.debug(
                    "[resolution_engine] Stage 0 signature verification error: %s",
                    sig_err,
                )
                signature_valid = False
                _add_diagnostic(
                    request,
                    "Stage 0: Signature Gate",
                    "error",
                    f"Signature verification error: {sig_err}",
                    {"error": str(sig_err)},
                )
        elif not sig_tag:
            _add_diagnostic(
                request,
                "Stage 0: Signature Gate",
                "miss",
                "No ECHOSYNC_SIGNATURE tag found in physical file.",
                {"has_signature": False},
            )

        # If forced, we explicitly mark signature_valid as False so we don't bypass trust gates
        if force_mode:
            signature_valid = False

        # ── Stage 1.5: Authoritative User Override Cache (working.db) ────────
        if chromaprint and not force_mode and not request.ignore_cache and enabled_stages is None:
            try:
                from database.working_database import get_working_database

                dur_sec = int(round(duration_ms / 1000.0)) if duration_ms and duration_ms > 0 else None
                override = get_working_database().find_user_override(chromaprint, dur_sec)
                if override:
                    logger.info(
                        "[resolution_engine] Stage 1.5 HIT (user_overrides_cache): '%s' - '%s'",
                        override.get("artist"),
                        override.get("title"),
                    )
                    _add_diagnostic(
                        request,
                        "Stage 1.5: User Override Cache",
                        "hit",
                        f"Matched authoritative user override: {override.get('artist')} - {override.get('title')}",
                        {"source": override.get("source", "manual_review")},
                    )
                    return _create_resolved_track(
                        media_id=request.media_id,
                        sync_id=request.sync_id,
                        title=override["title"],
                        artist=override["artist"],
                        album=override.get("album"),
                        edition=override.get("edition"),
                        musicbrainz_track_id=override.get("musicbrainz_id"),
                        musicbrainz_release_id=override.get("mb_release_id"),
                        isrc=override.get("isrc"),
                        chromaprint=chromaprint,
                        duration_ms=duration_ms,
                        confidence_score=1.0,
                        resolution_method="user_override",
                        request=request,
                    )
            except Exception as ov_err:
                logger.debug("[resolution_engine] User override lookup skipped: %s", ov_err)

        # ── Fast-Path: Embedded MusicBrainz ID in Tags ─────────────────────────
        embedded_mbid = (
            raw_tags.get("musicbrainz_id")
            or raw_tags.get("mbid")
            or raw_tags.get("recording_id")
            or raw_tags.get("musicbrainz_trackid")
        )

        # ── Inconsistency Detection: Embedded ISRC vs Embedded Tags ──────────
        if tag_isrc and not signature_valid and not getattr(request, "untrusted_tags", False):
            try:
                from services.isrc_lookup_service import dispatch_isrc_lookup

                isrc_track = dispatch_isrc_lookup(str(tag_isrc).strip())
                if isrc_track and isrc_track.artist_name:
                    c_artist = isrc_track.artist_name
                    embedded_artist = tag_artist or baseline_artist
                    if c_artist and embedded_artist:
                        emb_art_str = str(embedded_artist).lower().strip()
                        c_art_str = str(c_artist).lower().strip()
                        fuzzy_ratio = difflib.SequenceMatcher(None, emb_art_str, c_art_str).ratio()
                        is_alias_or_substr = (c_art_str in emb_art_str) or (emb_art_str in c_art_str)
                        if fuzzy_ratio < 0.60 and not is_alias_or_substr:
                            logger.warning(
                                "[resolution_engine] Embedded metadata contradiction detected: tag artist '%s' contradicts MBID artist '%s'. Demoting tags to untrusted legacy state.",
                                embedded_artist,
                                c_artist,
                            )
                            if request:
                                request.untrusted_tags = True
                                request.is_untrusted_legacy_tags = True
                            signature_valid = False
            except Exception as e_isrc:
                logger.debug("[resolution_engine] Embedded ISRC pre-check failed: %s", e_isrc)

        if signature_valid and embedded_mbid and not force_mode and not getattr(request, "untrusted_tags", False):
            logger.info(
                "[resolution_engine] Stage 0 HIT (Verified ECHOSYNC_SIGNATURE with embedded MBID): %s → %s",
                file_path.name,
                embedded_mbid,
            )
            _add_diagnostic(
                request,
                "Fast-Path: Embedded MBID",
                "hit",
                f"Verified signature with embedded MBID: {file_path.name} -> {embedded_mbid}",
                {"mbid": str(embedded_mbid)},
            )
            return _create_resolved_track(
                media_id=request.media_id,
                sync_id=request.sync_id,
                title=baseline_title,
                artist=baseline_artist,
                album=baseline_album,
                year=parsed_year,
                track_number=parsed_track_num,
                disc_number=parsed_disc_num,
                musicbrainz_track_id=str(embedded_mbid).strip(),
                musicbrainz_release_id=raw_tags.get("musicbrainz_release_id") or raw_tags.get("release_mbid"),
                acoustid_id=raw_tags.get("acoustid_id"),
                chromaprint=chromaprint,
                duration_ms=duration_ms,
                isrc=tag_isrc,
                confidence_score=1.0,
                resolution_method="signature_verified",
                file_path=file_path,
                request=request,
            )

        has_identifiable_tags = bool(
            (tag_title and not is_generic_title(str(tag_title)))
            and (tag_artist and not str(tag_artist).lower().strip().startswith("unknown"))
        )
        deferred_embedded_mbid: str | None = None
        if enabled_stages is None and embedded_mbid and not request.ignore_embedded_mbid:
            if not signature_valid:
                logger.debug(
                    "[resolution_engine] Stage 0 unverified; demoting embedded MBID '%s' and routing directly to AcoustID",
                    embedded_mbid,
                )
                deferred_embedded_mbid = str(embedded_mbid).strip()
                if request:
                    request.stage_0_demoted = True
                    request.untrusted_tags = True
                _add_diagnostic(
                    request,
                    "Fast-Path: Embedded MBID",
                    "demoted",
                    f"Signature unverified; demoting embedded MBID '{embedded_mbid}' to AcoustID acoustic verification.",
                    {"mbid": str(embedded_mbid)},
                )
            elif not has_identifiable_tags:
                logger.info(
                    "[resolution_engine] Skipping embedded MBID %s (tags missing/unknown); dropping straight to Chromaprint/AcoustID",
                    embedded_mbid,
                )
                _add_diagnostic(
                    request,
                    "Fast-Path: Embedded MBID",
                    "skipped",
                    f"Tags missing/unknown; skipping embedded MBID '{embedded_mbid}' in favor of acoustic verification.",
                    {"mbid": str(embedded_mbid)},
                )
            else:
                mb_plugin = self._get_mb_plugin()
                if mb_plugin and hasattr(mb_plugin, "get_metadata"):
                    try:
                        meta = mb_plugin.get_metadata(str(embedded_mbid).strip())
                        if meta:
                            c_title = meta.get("title") if isinstance(meta, dict) else getattr(meta, "title", None)
                            baseline_check = request.baseline_title or baseline_title

                            contradicts_filename = False
                            if c_title and filename_contradicts_baseline:
                                sim = difflib.SequenceMatcher(
                                    None,
                                    str(c_title).lower().strip(),
                                    sanitized_file_title.lower().strip(),
                                ).ratio()
                                if sim < 0.60:
                                    contradicts_filename = True
                                    logger.warning(
                                        f"[resolution_engine] Candidate '{c_title}' contradicts physical filename "
                                        f"'{sanitized_file_title}' (similarity={sim:.2f}). Rejecting embedded hit."
                                    )

                            if (
                                not c_title
                                or (not signature_valid and contradicts_filename)
                                or (
                                    not signature_valid
                                    and not verify_title_trust_gate(
                                        candidate_title=c_title,
                                        baseline_title=baseline_check,
                                        filename=file_path.name,
                                        tag_title=tag_title,
                                        min_similarity=0.60,
                                    )
                                )
                            ):
                                logger.warning(
                                    f"[resolution_engine] Embedded MBID {embedded_mbid} rejected by Trust Gate "
                                    f"(Candidate: '{c_title or ''}' vs Baseline: '{request.baseline_title}'). "
                                    "Falling through to AcoustID."
                                )
                                _add_diagnostic(
                                    request,
                                    "Fast-Path: Embedded MBID",
                                    "rejected",
                                    f"Embedded MBID {embedded_mbid} candidate '{c_title or ''}' rejected by Trust Gate against baseline '{baseline_check}'.",
                                    {"mbid": str(embedded_mbid), "candidate_title": c_title},
                                )
                            else:
                                c_artist = (
                                    (meta.get("artist") or meta.get("artist_name"))
                                    if isinstance(meta, dict)
                                    else (getattr(meta, "artist_name", None) or getattr(meta, "artist", None))
                                )
                                c_album = (
                                    (meta.get("album") or meta.get("album_title"))
                                    if isinstance(meta, dict)
                                    else (getattr(meta, "album_title", None) or getattr(meta, "album", None))
                                )
                                c_rel_id = (
                                    meta.get("release_id")
                                    if isinstance(meta, dict)
                                    else getattr(meta, "mb_release_id", None)
                                )
                                c_year, c_track, c_disc = _extract_release_details(
                                    meta,
                                    recording_id=str(embedded_mbid).strip(),
                                    fallback_year=parsed_year,
                                    fallback_track=parsed_track_num,
                                    fallback_disc=parsed_disc_num,
                                )
                                logger.info(
                                    "[resolution_engine] Embedded MBID fast-path verified: %s → %s",
                                    file_path.name,
                                    embedded_mbid,
                                )
                                _add_diagnostic(
                                    request,
                                    "Fast-Path: Embedded MBID",
                                    "hit",
                                    f"Embedded MBID fast-path verified: {file_path.name} -> {embedded_mbid} ('{c_title}')",
                                    {"mbid": str(embedded_mbid), "title": c_title},
                                )
                                return _create_resolved_track(
                                    media_id=request.media_id,
                                    sync_id=request.sync_id,
                                    title=c_title or baseline_title,
                                    artist=c_artist or baseline_artist,
                                    album=c_album or baseline_album,
                                    year=c_year,
                                    track_number=c_track,
                                    disc_number=c_disc,
                                    musicbrainz_track_id=str(embedded_mbid).strip(),
                                    musicbrainz_release_id=c_rel_id,
                                    acoustid_id=raw_tags.get("acoustid_id"),
                                    chromaprint=chromaprint,
                                    duration_ms=duration_ms,
                                    isrc=tag_isrc,
                                    confidence_score=0.99,
                                    resolution_method="embedded_mbid",
                                    request=request,
                                )
                        else:
                            logger.info(
                                "[resolution_engine] Embedded MBID %s returned no metadata; falling through to AcoustID.",
                                embedded_mbid,
                            )
                            _add_diagnostic(
                                request,
                                "Fast-Path: Embedded MBID",
                                "miss",
                                f"Embedded MBID {embedded_mbid} returned no metadata from provider.",
                                {"mbid": str(embedded_mbid)},
                            )
                    except Exception as e_mb:
                        logger.debug(
                            "[resolution_engine] Embedded MBID lookup failed: %s; falling through to AcoustID.",
                            e_mb,
                        )
                        _add_diagnostic(
                            request,
                            "Fast-Path: Embedded MBID",
                            "error",
                            f"Embedded MBID lookup error: {e_mb}",
                            {"mbid": str(embedded_mbid), "error": str(e_mb)},
                        )
        elif not embedded_mbid:
            _add_diagnostic(
                request,
                "Fast-Path: Embedded MBID",
                "miss",
                "No embedded MusicBrainz recording ID in file tags.",
                {},
            )

        # ── Stage 2: Local Chromaprint Cache ──────────────────────────────────
        if enabled_stages is None and chromaprint and not request.ignore_cache and not force_mode:
            cached_meta = self._check_local_chromaprint_cache(
                chromaprint, sync_id=request.sync_id, duration_ms=duration_ms
            )
            if cached_meta:
                cand_title = cached_meta.get("title")

                contradicts_filename = False
                if cand_title and filename_contradicts_baseline:
                    sim = difflib.SequenceMatcher(
                        None,
                        str(cand_title).lower().strip(),
                        sanitized_file_title.lower().strip(),
                    ).ratio()
                    if sim < 0.60:
                        contradicts_filename = True
                        logger.warning(
                            f"[resolution_engine] Candidate '{cand_title}' contradicts physical filename "
                            f"'{sanitized_file_title}' (similarity={sim:.2f}). Rejecting cached hit and invalidating cache."
                        )
                        self.invalidate_cache(chromaprint)
                        _add_diagnostic(
                            request,
                            "Stage 2: Local Cache",
                            "rejected",
                            f"Cached candidate '{cand_title}' contradicts physical filename '{sanitized_file_title}' (similarity={sim:.2f}). Cache invalidated.",
                            {"cand_title": cand_title, "similarity": sim},
                        )

                if cand_title and (
                    signature_valid
                    or (
                        not contradicts_filename
                        and verify_title_trust_gate(
                            candidate_title=cand_title,
                            baseline_title=request.baseline_title or baseline_title,
                            filename=file_path.name,
                            tag_title=tag_title,
                            min_similarity=0.60,
                        )
                    )
                ):
                    logger.info(
                        "[resolution_engine] Stage 2 HIT (local chromaprint cache): %s → MBID %s",
                        file_path.name,
                        cached_meta.get("musicbrainz_id"),
                    )
                    _add_diagnostic(
                        request,
                        "Stage 2: Local Cache",
                        "hit",
                        f"Stage 2 HIT (local cache): {file_path.name} -> MBID {cached_meta.get('musicbrainz_id')} ('{cached_meta.get('title')}')",
                        {"mbid": cached_meta.get("musicbrainz_id"), "title": cached_meta.get("title")},
                    )
                    c_year, c_track, c_disc = _extract_release_details(
                        cached_meta,
                        recording_id=cached_meta.get("musicbrainz_id") or cached_meta.get("musicbrainz_track_id"),
                        fallback_year=parsed_year,
                        fallback_track=parsed_track_num,
                        fallback_disc=parsed_disc_num,
                    )
                    return _create_resolved_track(
                        media_id=request.media_id,
                        sync_id=request.sync_id,
                        title=cached_meta.get("title") or baseline_title,
                        artist=cached_meta.get("artist") or baseline_artist,
                        album=cached_meta.get("album") or baseline_album,
                        year=c_year,
                        track_number=c_track,
                        disc_number=c_disc,
                        musicbrainz_track_id=cached_meta.get("musicbrainz_id")
                        or cached_meta.get("musicbrainz_track_id"),
                        musicbrainz_release_id=cached_meta.get("release_mbid")
                        or cached_meta.get("musicbrainz_release_id"),
                        acoustid_id=cached_meta.get("acoustid_id"),
                        chromaprint=chromaprint,
                        duration_ms=cached_meta.get("duration_ms") or duration_ms,
                        isrc=cached_meta.get("isrc") or tag_isrc,
                        confidence_score=0.95,
                        resolution_method="local_cache",
                        request=request,
                    )
            else:
                _add_diagnostic(
                    request,
                    "Stage 2: Local Cache",
                    "miss",
                    "Chromaprint not found in local cache.",
                    {},
                )
        else:
            _add_diagnostic(
                request,
                "Stage 2: Local Cache",
                "skipped",
                "Local cache bypassed or chromaprint unavailable.",
                {},
            )

        # ── Stage 3: AcoustID Resolution with Picard Disambiguation ───────────
        if (enabled_stages is None or "acoustid" in enabled_stages) and chromaprint and duration_ms > 0:
            acoustid_res = self._resolve_acoustid(
                chromaprint=chromaprint,
                file_duration_ms=duration_ms,
                baseline_title=baseline_title,
                filename=file_path.name,
                tag_title=tag_title,
                baseline_artist=baseline_artist,
                baseline_album=baseline_album,
                request=request,
                has_signature=signature_valid,
                has_identifiable_tags=has_identifiable_tags,
                deferred_embedded_mbid=deferred_embedded_mbid,
            )
            if acoustid_res:
                # Rule B: Check for signed file divergence (valid cryptographic signatures only)
                if signature_valid:
                    cand_t = str(acoustid_res.get("title") or "").strip().lower()
                    base_t = str(baseline_title or "").strip().lower()
                    title_sim = difflib.SequenceMatcher(None, base_t, cand_t).ratio() if base_t and cand_t else 1.0
                    if title_sim < 0.85:
                        logger.warning(
                            "[resolution_engine] Signed file %s diverged from AcoustID candidate "
                            "('%s' vs '%s', sim=%.2f). Staging ReviewTask and preserving signed tags.",
                            file_path.name,
                            baseline_title,
                            acoustid_res.get("title"),
                            title_sim,
                        )
                        try:
                            from database.repositories.task_repository import TaskRepository

                            TaskRepository.create_review_task(
                                file_path=str(file_path),
                                action="RESOLVE_METADATA_CONFLICT",
                                track_id=request.media_id,
                                confidence_score=0.95,
                                track_data={
                                    "action": "RESOLVE_METADATA_CONFLICT",
                                    "reason": "SIGNED_METADATA_DIVERGENCE",
                                    "current_title": baseline_title,
                                    "current_artist": baseline_artist,
                                    "current_album": baseline_album,
                                    "proposed_title": acoustid_res.get("title"),
                                    "proposed_artist": acoustid_res.get("artist"),
                                    "proposed_album": acoustid_res.get("album"),
                                    "musicbrainz_track_id": acoustid_res.get("musicbrainz_track_id"),
                                    "acoustid_id": acoustid_res.get("acoustid_id"),
                                },
                            )
                        except Exception as e_task:
                            logger.warning(
                                "[resolution_engine] Failed to stage signed metadata divergence: %s",
                                e_task,
                            )

                        # We no longer return early here. We fall through to return the merged AcoustID result.
                        # The wrapper around _execute_waterfall_inner will enforce the locked title/artist.
                elif bool(sig_tag) and (
                    acoustid_res.get("candidate_score", 0.0) >= 0.92 or acoustid_res.get("acoustid_score", 0.0) >= 0.92
                ):
                    logger.info(
                        "[resolution_engine] Overriding invalid/corrupted signature with AcoustID ground truth (score=%s) on %s",
                        acoustid_res.get("candidate_score") or acoustid_res.get("acoustid_score", 0.0),
                        file_path.name,
                    )

            if acoustid_res:
                logger.info(
                    "[resolution_engine] Stage 3 HIT (AcoustID): %s → MBID %s (score: %.1f, veto=%s)",
                    file_path.name,
                    acoustid_res["musicbrainz_track_id"],
                    acoustid_res["candidate_score"],
                    acoustid_res.get("veto_applied", False),
                )
                cand_score = acoustid_res.get("candidate_score", 0.0)
                ac_score = acoustid_res.get("acoustid_score", 0.0)
                is_high_conf = cand_score >= 90.0 or ac_score >= 90.0
                mb_title = str(acoustid_res.get("title") or "")
                mb_disambig = str(acoustid_res.get("disambiguation") or "")
                has_remix_descriptor = bool(
                    re.search(
                        r"\b(?:remix|rmx|club mix|radio edit|dub|rework|bootleg|flip)\b",
                        f"{mb_title} {mb_disambig}",
                        re.IGNORECASE,
                    )
                )

                resolved_album = acoustid_res.get("album")
                forced_edition = _UNSET
                if is_high_conf and not has_remix_descriptor:
                    # Strip unverified baseline edition modifiers: do not let baseline_album or baseline_edition inject "Remix"
                    if not resolved_album and baseline_album:
                        resolved_album = re.sub(
                            r"(?i)\s*[\(\[](?:remix(?:es)?|rmx|club mix|radio edit)[\)\]]",
                            "",
                            baseline_album,
                        ).strip()
                    _, ext_film_cand = sanitize_soundtrack_title(
                        acoustid_res.get("title") or "",
                        album=resolved_album,
                    )
                    _, ext_film_base = sanitize_soundtrack_title(
                        baseline_title or "",
                        album=resolved_album,
                    )
                    extracted_film = ext_film_cand or ext_film_base
                    if not extracted_film:
                        # Check if release group or album carries a soundtrack/film title
                        rg = acoustid_res.get("release_group") or {}
                        is_soundtrack_rg = (
                            str(rg.get("primary_type", "")).lower() == "soundtrack"
                            or any(
                                str(r.get("release_group", {}).get("primary_type", "")).lower() == "soundtrack"
                                for r in acoustid_res.get("releases", [])
                                if isinstance(r, dict)
                            )
                        )
                        raw_album_name = str(acoustid_res.get("album") or rg.get("title") or resolved_album or "")
                        if is_soundtrack_rg or re.search(r"\b(?:soundtrack|ost|motion\s+picture|score|spider-verse)\b", raw_album_name, re.IGNORECASE):
                            clean_film = re.sub(
                                r"(?i)\s*[\(\[](?:original\s+)?(?:motion\s+picture\s+)?(?:soundtrack|score|ost).*?[\)\]]",
                                "",
                                raw_album_name,
                            ).strip()
                            clean_film = re.sub(
                                r"(?i)\b(?:original\s+)?(?:motion\s+picture\s+)?(?:soundtrack|score|ost)\b",
                                "",
                                clean_film,
                            ).strip()
                            clean_film = re.sub(r"\s*:\s*", " - ", clean_film).strip()
                            if clean_film:
                                extracted_film = clean_film
                    forced_edition = f"{extracted_film} Edition" if extracted_film else None
                else:
                    resolved_album = resolved_album or baseline_album

                return _create_resolved_track(
                    media_id=request.media_id,
                    sync_id=request.sync_id,
                    title=baseline_title if signature_valid else acoustid_res["title"],
                    artist=baseline_artist if signature_valid else acoustid_res["artist"],
                    album=resolved_album,
                    edition=forced_edition,
                    year=acoustid_res.get("year") if acoustid_res.get("year") is not None else parsed_year,
                    track_number=acoustid_res.get("track_number")
                    if acoustid_res.get("track_number") is not None
                    else parsed_track_num,
                    disc_number=acoustid_res.get("disc_number")
                    if acoustid_res.get("disc_number") is not None
                    else parsed_disc_num,
                    musicbrainz_track_id=acoustid_res["musicbrainz_track_id"],
                    musicbrainz_release_id=acoustid_res.get("musicbrainz_release_id"),
                    acoustid_id=acoustid_res.get("acoustid_id"),
                    chromaprint=chromaprint,
                    duration_ms=duration_ms,
                    isrc=acoustid_res.get("isrc") or tag_isrc,
                    confidence_score=1.0 if signature_valid else 0.95,
                    resolution_method="signature_verified" if signature_valid else "acoustid",
                    request=request,
                )

        if enabled_stages is not None and enabled_stages == {"acoustid"}:
            return _create_resolved_track(
                media_id=request.media_id,
                sync_id=request.sync_id,
                title="",
                artist="",
                chromaprint=chromaprint,
                duration_ms=duration_ms,
                confidence_score=0.0,
                resolution_method="acoustid",
                request=request,
            )

        # ── Stage 4: ISRC Resolution ──────────────────────────────────────────
        isrc_explicit = enabled_stages is not None and "isrc" in enabled_stages
        effective_isrc = (request.baseline_isrc or tag_isrc) if isrc_explicit else tag_isrc
        if (enabled_stages is None or isrc_explicit) and effective_isrc and (not force_mode or isrc_explicit):
            isrc_res = self._resolve_isrc(
                isrc=effective_isrc,
                baseline_title=baseline_title,
                filename=file_path.name,
                tag_title=tag_title,
                has_signature=signature_valid,
            )
            if isrc_res:
                logger.info(
                    "[resolution_engine] Stage 4 HIT (ISRC): %s → %s",
                    file_path.name,
                    effective_isrc,
                )
                _add_diagnostic(
                    request,
                    "Stage 4: ISRC",
                    "hit",
                    f"Stage 4 HIT (ISRC {effective_isrc}): {isrc_res.get('title')}",
                    {"isrc": effective_isrc, "title": isrc_res.get("title")},
                )
                resolved_isrc_track = _create_resolved_track(
                    media_id=request.media_id,
                    sync_id=request.sync_id,
                    title=isrc_res["title"],
                    artist=isrc_res["artist"],
                    album=isrc_res.get("album") or baseline_album,
                    year=isrc_res.get("year") or parsed_year,
                    track_number=isrc_res.get("track_number") or parsed_track_num,
                    disc_number=isrc_res.get("disc_number") or parsed_disc_num,
                    musicbrainz_track_id=isrc_res.get("musicbrainz_track_id"),
                    musicbrainz_release_id=isrc_res.get("musicbrainz_release_id"),
                    acoustid_id=None,
                    chromaprint=chromaprint,
                    duration_ms=isrc_res.get("duration_ms") or duration_ms,
                    isrc=effective_isrc,
                    confidence_score=0.92,
                    resolution_method="isrc",
                    request=request,
                )
                if isrc_res.get("source"):
                    from dataclasses import replace as _replace_isrc

                    resolved_isrc_track = _replace_isrc(
                        resolved_isrc_track,
                        identifiers={**(resolved_isrc_track.identifiers or {}), "source": isrc_res["source"]},
                    )
                return resolved_isrc_track
            else:
                _add_diagnostic(
                    request,
                    "Stage 4: ISRC",
                    "miss",
                    f"ISRC lookup for '{effective_isrc}' returned no matches or failed trust gate.",
                    {"isrc": effective_isrc},
                )
        else:
            _add_diagnostic(
                request,
                "Stage 4: ISRC",
                "skipped",
                "No ISRC found in physical tags or force mode enabled.",
                {},
            )

        if enabled_stages is not None and enabled_stages == {"isrc"}:
            return _create_resolved_track(
                media_id=request.media_id,
                sync_id=request.sync_id,
                title="",
                artist="",
                chromaprint=chromaprint,
                duration_ms=duration_ms,
                isrc=effective_isrc,
                confidence_score=0.0,
                resolution_method="isrc",
                request=request,
            )

        # ── Stage 5: Scoped Text Waterfall ────────────────────────────────────
        if enabled_stages is None or "text_waterfall" in enabled_stages:
            text_res = self._resolve_text_waterfall(
                baseline_title=baseline_title,
                baseline_artist=baseline_artist,
                baseline_album=baseline_album,
                file_duration_ms=duration_ms,
                filename=file_path.name,
                tag_title=tag_title,
                baseline_isrc=effective_isrc or request.baseline_isrc,
                has_signature=signature_valid,
                request=request,
            )
            if text_res:
                logger.info(
                    "[resolution_engine] Stage 5 HIT (Scoped Text Waterfall): %s → MBID %s (confidence: %.2f)",
                    file_path.name,
                    text_res.get("musicbrainz_track_id"),
                    text_res["confidence_score"],
                )
                return _create_resolved_track(
                    media_id=request.media_id,
                    sync_id=request.sync_id,
                    title=text_res["title"],
                    artist=text_res["artist"],
                    album=text_res.get("album") or baseline_album,
                    year=text_res.get("year") or parsed_year,
                    track_number=text_res.get("track_number") or parsed_track_num,
                    disc_number=text_res.get("disc_number") or parsed_disc_num,
                    musicbrainz_track_id=text_res.get("musicbrainz_track_id"),
                    musicbrainz_release_id=text_res.get("musicbrainz_release_id"),
                    acoustid_id=None,
                    chromaprint=chromaprint,
                    duration_ms=duration_ms,
                    isrc=text_res.get("isrc") or effective_isrc,
                    confidence_score=text_res["confidence_score"],
                    resolution_method="text_waterfall",
                    request=request,
                )

        if enabled_stages is not None:
            return _create_resolved_track(
                media_id=request.media_id,
                sync_id=request.sync_id,
                title="",
                artist="",
                chromaprint=chromaprint,
                duration_ms=duration_ms,
                confidence_score=0.0,
                resolution_method="text_waterfall",
                request=request,
            )

        # ── Secondary Fallback: Demoted Embedded MBID ─────────────────────────
        if deferred_embedded_mbid:
            logger.info(
                "[resolution_engine] Evaluating demoted embedded MBID '%s' as secondary fallback after acoustic/text miss: %s",
                deferred_embedded_mbid,
                file_path.name,
            )
            mb_plugin = self._get_mb_plugin()
            if mb_plugin and hasattr(mb_plugin, "get_metadata"):
                try:
                    meta = mb_plugin.get_metadata(str(deferred_embedded_mbid).strip())
                    if meta:
                        c_title = meta.get("title") if isinstance(meta, dict) else getattr(meta, "title", None)
                        baseline_check = request.baseline_title or baseline_title

                        contradicts_filename = False
                        if c_title and filename_contradicts_baseline:
                            sim = difflib.SequenceMatcher(
                                None,
                                str(c_title).lower().strip(),
                                sanitized_file_title.lower().strip(),
                            ).ratio()
                            if sim < 0.60:
                                contradicts_filename = True

                        if (
                            c_title
                            and not contradicts_filename
                            and verify_title_trust_gate(
                                candidate_title=c_title,
                                baseline_title=baseline_check,
                                filename=file_path.name,
                                tag_title=tag_title,
                                min_similarity=0.60,
                            )
                        ):
                            c_artist = (
                                (meta.get("artist") or meta.get("artist_name"))
                                if isinstance(meta, dict)
                                else (getattr(meta, "artist_name", None) or getattr(meta, "artist", None))
                            )
                            c_album = (
                                (meta.get("album") or meta.get("album_title"))
                                if isinstance(meta, dict)
                                else (getattr(meta, "album_title", None) or getattr(meta, "album", None))
                            )
                            c_rel_id = (
                                meta.get("release_id")
                                if isinstance(meta, dict)
                                else getattr(meta, "mb_release_id", None)
                            )
                            c_year, c_track, c_disc = _extract_release_details(
                                meta,
                                recording_id=str(deferred_embedded_mbid).strip(),
                                fallback_year=parsed_year,
                                fallback_track=parsed_track_num,
                                fallback_disc=parsed_disc_num,
                            )
                            logger.info(
                                "[resolution_engine] Demoted embedded MBID verified as fallback: %s → %s",
                                file_path.name,
                                deferred_embedded_mbid,
                            )
                            _add_diagnostic(
                                request,
                                "Fallback: Demoted Embedded MBID",
                                "hit",
                                f"Demoted embedded MBID verified as fallback: {deferred_embedded_mbid}",
                                {"mbid": str(deferred_embedded_mbid)},
                            )
                            return _create_resolved_track(
                                media_id=request.media_id,
                                sync_id=request.sync_id,
                                title=c_title or baseline_title,
                                artist=c_artist or baseline_artist,
                                album=c_album or baseline_album,
                                year=c_year,
                                track_number=c_track,
                                disc_number=c_disc,
                                musicbrainz_track_id=str(deferred_embedded_mbid).strip(),
                                musicbrainz_release_id=c_rel_id,
                                acoustid_id=raw_tags.get("acoustid_id"),
                                chromaprint=chromaprint,
                                duration_ms=duration_ms,
                                isrc=tag_isrc,
                                confidence_score=0.85,
                                resolution_method="embedded_mbid_fallback",
                                request=request,
                            )
                        else:
                            logger.warning(
                                "[resolution_engine] Demoted embedded MBID '%s' rejected by trust gate against %s",
                                deferred_embedded_mbid,
                                file_path.name,
                            )
                            _add_diagnostic(
                                request,
                                "Fallback: Demoted Embedded MBID",
                                "rejected",
                                f"Demoted embedded MBID '{deferred_embedded_mbid}' rejected by trust gate against {file_path.name}.",
                                {"mbid": str(deferred_embedded_mbid)},
                            )
                    else:
                        logger.info(
                            "[resolution_engine] Demoted embedded MBID '%s' returned no metadata (404 / dead tag)",
                            deferred_embedded_mbid,
                        )
                        _add_diagnostic(
                            request,
                            "Fallback: Demoted Embedded MBID",
                            "miss",
                            f"Demoted embedded MBID '{deferred_embedded_mbid}' returned no metadata.",
                            {"mbid": str(deferred_embedded_mbid)},
                        )
                except Exception as e_mb:
                    logger.debug(
                        "[resolution_engine] Demoted embedded MBID lookup error: %s",
                        e_mb,
                    )
                    _add_diagnostic(
                        request,
                        "Fallback: Demoted Embedded MBID",
                        "error",
                        f"Demoted embedded MBID lookup error: {e_mb}",
                        {"mbid": str(deferred_embedded_mbid), "error": str(e_mb)},
                    )

        # ── Unresolved Fallback ───────────────────────────────────────────────
        logger.info(
            "[resolution_engine] All resolution stages exhausted for %s. Marking for manual review.",
            file_path.name,
        )
        _add_diagnostic(
            request,
            "Unresolved Fallback",
            "miss",
            f"All resolution stages exhausted for {file_path.name}. Marking for manual review.",
            {},
        )
        return _create_resolved_track(
            media_id=request.media_id,
            sync_id=request.sync_id,
            title=baseline_title or file_path.stem,
            artist=baseline_artist or "Unknown Artist",
            album=baseline_album or None,
            year=parsed_year,
            track_number=parsed_track_num,
            disc_number=parsed_disc_num,
            musicbrainz_track_id=None,
            musicbrainz_release_id=None,
            acoustid_id=None,
            chromaprint=chromaprint,
            duration_ms=duration_ms,
            isrc=tag_isrc,
            confidence_score=0.0,
            resolution_method="text_waterfall",
            request=request,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _check_local_chromaprint_cache(
        self, chromaprint: str, sync_id: str | None = None, duration_ms: int | None = None
    ) -> dict[str, Any] | None:
        return self.cache.check_local(chromaprint, duration_ms=duration_ms, sync_id=sync_id)

    def _resolve_acoustid(
        self,
        chromaprint: str | None = None,
        file_duration_ms: int = 0,
        baseline_title: str = "",
        filename: str = "",
        tag_title: str | None = None,
        baseline_artist: str | None = None,
        baseline_album: str | None = None,
        request: ResolutionRequest | None = None,
        has_signature: bool = False,
        has_identifiable_tags: bool = False,
        deferred_embedded_mbid: str | None = None,
        is_untrusted: bool = False,
        stage_0_demoted: bool = False,
    ) -> dict[str, Any] | None:
        """Query AcoustID, pre-filter candidate recordings before network egress, and pick
        the highest scoring candidate using filename-first zero-trust title semantics.

        Stage 3 invariant: candidate title is compared against the physical filename stem,
        never against baseline_title (which may reflect corrupted embedded tags).
        """
        # ── Engine version signature ──────────────────────────────────────────
        logger.info("[resolution_engine] v2.4-filename-priority active")
        acoustid_candidates_diag: list[dict[str, Any]] = []

        is_untrusted = bool(
            is_untrusted
            or stage_0_demoted
            or deferred_embedded_mbid
            or (
                request
                and (
                    getattr(request, "untrusted_tags", False)
                    or getattr(request, "is_untrusted_legacy_tags", False)
                    or getattr(request, "stage_0_demoted", False)
                    or getattr(request, "signature_failed", False)
                )
            )
        )

        acoustid_plugin = self._get_acoustid_plugin()
        mb_plugin = self._get_mb_plugin()
        if not acoustid_plugin or not mb_plugin:
            _add_diagnostic(
                request,
                "Stage 3: AcoustID",
                "skipped",
                "AcoustID or MusicBrainz plugin not available.",
            )
            return None

        if request is not None:
            if request.chromaprint:
                chromaprint = request.chromaprint
                if len(chromaprint) > 4000:
                    logger.warning(
                        "[resolution_engine] Stale chromaprint detected in _resolve_acoustid (len=%d > 4000); "
                        "invalidating and regenerating via clamped Rust DSP engine: %s",
                        len(chromaprint),
                        request.file_path,
                    )
                    chromaprint = None
                    request.chromaprint = None

            if not chromaprint and request.file_path:
                try:
                    import echosync_core

                    res_fp = echosync_core.fingerprint_and_hash_audio(str(request.file_path), False)
                    if isinstance(res_fp, tuple) and len(res_fp) >= 2:
                        chromaprint = res_fp[0]
                        if file_duration_ms <= 0 and res_fp[1]:
                            file_duration_ms = round(float(res_fp[1]) * 1000)
                    elif isinstance(res_fp, str):
                        chromaprint = res_fp
                    if chromaprint:
                        request.chromaprint = chromaprint
                except Exception:
                    try:
                        chromaprint, fp_dur = FingerprintGenerator.generate_with_duration(str(request.file_path))
                        if fp_dur and file_duration_ms <= 0:
                            file_duration_ms = round(float(fp_dur) * 1000)
                        if chromaprint:
                            request.chromaprint = chromaprint
                    except Exception as fp_err:
                        logger.warning(
                            "[resolution_engine] Fingerprint generation failed in _resolve_acoustid: %s", fp_err
                        )

            if not filename and request.file_path:
                filename = Path(request.file_path).name
            if not baseline_title and request.baseline_title:
                baseline_title = request.baseline_title
            if not baseline_artist and request.baseline_artist:
                baseline_artist = request.baseline_artist
            if not baseline_album and request.baseline_album:
                baseline_album = request.baseline_album
            if request.duration_ms and file_duration_ms <= 0:
                file_duration_ms = request.duration_ms
            elif request.duration and file_duration_ms <= 0:
                d_val = float(request.duration)
                file_duration_ms = round(d_val * 1000) if d_val < 10000 else round(d_val)

        if chromaprint and len(chromaprint) > 4000:
            logger.warning(
                "[resolution_engine] Stale chromaprint parameter detected (len=%d > 4000); invalidating: %s",
                len(chromaprint),
                filename,
            )
            chromaprint = None

        if not chromaprint:
            _add_diagnostic(
                request,
                "Stage 3: AcoustID",
                "skipped",
                "No chromaprint available for AcoustID resolution.",
            )
            return None

        # Derive zero-trust title target from physical filename (ignores embedded tags)
        filename_stem = extract_filename_title(filename) if filename else ""
        logger.info(
            "[resolution_engine] Stage 3 target title derived from filename: '%s'",
            filename_stem,
        )

        file_duration_sec = file_duration_ms / 1000.0 if file_duration_ms > 0 else 0.0
        duration_sec = round(file_duration_sec)

        try:
            try:
                details = acoustid_plugin.resolve_fingerprint_details(fingerprint=chromaprint, duration=duration_sec)
            except TypeError:
                details = acoustid_plugin.resolve_fingerprint_details(chromaprint, duration_sec)
            if not isinstance(details, dict):
                _add_diagnostic(
                    request,
                    "Stage 3: AcoustID",
                    "miss",
                    f"No AcoustID details returned for duration={duration_sec}s.",
                    {"duration_sec": duration_sec},
                )
                return None
            acoustid_id = details.get("acoustid_id")
            recordings = details.get("recordings") or []
            candidate_mbids = details.get("mbids") or []
            api_error = details.get("error")
            if not recordings and not candidate_mbids:
                _add_diagnostic(
                    request,
                    "Stage 3: AcoustID",
                    "error" if api_error else "miss",
                    str(api_error)
                    if api_error
                    else f"No AcoustID recording candidates returned for duration={duration_sec}s.",
                    {"duration_sec": duration_sec, **({"error": api_error} if api_error else {})},
                )
                return None

            # Build enriched recording map keyed by MBID for O(1) lookup
            rec_by_mbid: dict[str, dict[str, Any]] = {}
            for r in recordings:
                if isinstance(r, dict) and r.get("id"):
                    rec_by_mbid[str(r["id"]).strip()] = r

            # Collect all unique MBIDs (enriched recordings take priority)
            seen_mbids: set[str] = set()
            ordered_mbids: list[str] = []
            for r_id in rec_by_mbid:
                if r_id not in seen_mbids:
                    seen_mbids.add(r_id)
                    ordered_mbids.append(r_id)
            for mbid in candidate_mbids:
                mbid_s = str(mbid).strip()
                if mbid_s and mbid_s not in seen_mbids:
                    seen_mbids.add(mbid_s)
                    ordered_mbids.append(mbid_s)

            # ── Pre-network In-Memory Filtering & Ranking ─────────────────────
            # Fast in-memory filtering against AcoustID candidate metadata:
            # 1. Hard duration gate (<= 2.0s cutoff)
            # 2. Artist token overlap check
            # 3. Filename stem title similarity (prune < 0.40, rank by title + duration)
            file_isrc = (request.baseline_isrc if request else None) or (
                request.track.isrc if request and getattr(request, "track", None) else None
            )
            if not file_isrc and request and request.file_path:
                try:
                    p_tags = extract_physical_tags(request.file_path)
                    if p_tags and p_tags.get("isrc"):
                        file_isrc = p_tags.get("isrc")
                except Exception:
                    pass

            clean_file_isrc = str(file_isrc).replace("-", "").strip().upper() if file_isrc else ""
            file_isrc_prefix = clean_file_isrc[:5] if len(clean_file_isrc) >= 5 else clean_file_isrc

            has_identifiable_filename = bool(filename_stem and not is_generic_title(filename_stem))
            fn_lower = filename_stem.lower().strip() if has_identifiable_filename else ""
            norm_fn = normalize_title(fn_lower) if fn_lower else ""
            fn_tokens = {w for w in re.findall(r"\w+", fn_lower) if len(w) > 2} if fn_lower else set()

            logger.info(
                "[resolution_engine] Filtering %d AcoustID candidate(s) against filename stem: '%s'",
                len(ordered_mbids),
                filename_stem or "(none)",
            )

            # Fast in-memory check: does any candidate match the physical filename stem?
            has_matching_candidate = False
            if has_identifiable_filename:
                for m_id in ordered_mbids:
                    r_m = rec_by_mbid.get(m_id) or {}
                    r_t = str(r_m.get("title") or "").strip()
                    if r_t:
                        rt_low = r_t.lower().strip()
                        s_val = difflib.SequenceMatcher(None, fn_lower, rt_low).ratio()
                        norm_rt = normalize_title(rt_low)
                        if norm_fn and norm_rt:
                            s_val = max(s_val, difflib.SequenceMatcher(None, norm_fn, norm_rt).ratio())
                        rt_toks = {w for w in re.findall(r"\w+", rt_low) if len(w) > 2}
                        if fn_tokens and rt_toks:
                            common_toks = fn_tokens & rt_toks
                            if not common_toks:
                                s_val = min(s_val, 0.15)
                            else:
                                s_val = max(s_val, len(common_toks) / max(len(fn_tokens), len(rt_toks)))
                        if s_val >= 0.35:
                            has_matching_candidate = True
                            break

            viable_candidates: list[tuple[str, float, float, float]] = []  # (mbid, rank_score, dur_delta, title_sim)

            for mbid_str in ordered_mbids:
                if not mbid_str:
                    continue

                rec_meta = rec_by_mbid.get(mbid_str) or {}

                # Candidate AcoustID match score (normalized 0.0 - 1.0)
                raw_score_val = rec_meta.get("score") if rec_meta.get("score") is not None else details.get("score")
                if raw_score_val is None:
                    cand_acoustid_score = 0.0
                else:
                    try:
                        raw_score = float(raw_score_val)
                        cand_acoustid_score = raw_score / 100.0 if raw_score > 1.0 else raw_score
                    except (ValueError, TypeError):
                        cand_acoustid_score = 0.0

                # Step A: Dynamic duration gate (pre-network, in seconds)
                cand_dur_raw = rec_meta.get("duration")
                if cand_dur_raw is not None:
                    try:
                        cand_dur_sec = float(cand_dur_raw)
                        # AcoustID durations are in seconds; guard against ms-scale values
                        if cand_dur_sec > 10000:
                            cand_dur_sec /= 1000.0
                        dur_delta_sec = abs(cand_dur_sec - file_duration_sec)
                        dynamic_threshold_a = compute_dynamic_duration_threshold(cand_acoustid_score)
                        if dur_delta_sec > dynamic_threshold_a:
                            logger.info(
                                "[resolution_engine] Step A DROPPED MBID %s: "
                                "duration delta %.2fs > %.2fs threshold (sim=%.2f, candidate=%.1fs, file=%.1fs)",
                                mbid_str,
                                dur_delta_sec,
                                dynamic_threshold_a,
                                cand_acoustid_score,
                                cand_dur_sec,
                                file_duration_sec,
                            )
                            acoustid_candidates_diag.append(
                                {
                                    "mbid": mbid_str,
                                    "title": rec_meta.get("title") or "Unknown Title",
                                    "artist": rec_meta.get("artist") or "Unknown Artist",
                                    "status": "DROPPED_DURATION_GATE",
                                    "candidate_duration": cand_dur_sec,
                                    "file_duration": file_duration_sec,
                                    "duration_delta": dur_delta_sec,
                                    "threshold": dynamic_threshold_a,
                                }
                            )
                            continue
                    except (ValueError, TypeError):
                        dur_delta_sec = 0.0  # Unknown duration — pass through
                else:
                    dur_delta_sec = 0.0  # Unknown duration — pass through

                # Veto authority evaluation (Rule A / B)
                veto_applies = should_bypass_filename_trust_gate(
                    acoustid_score=cand_acoustid_score,
                    duration_delta_sec=dur_delta_sec,
                    has_signature=has_signature,
                    has_identifiable_tags=has_identifiable_tags,
                )

                # Step B: Artist token filter (pre-network)
                # Skip filter if baseline_artist is missing, empty, or generic, OR if veto_applies,
                # OR if request tags are marked untrusted (preventing contaminated tags from dropping real artist)
                is_untrusted = bool(
                    is_untrusted
                    or (
                        request
                        and (
                            getattr(request, "untrusted_tags", False)
                            or getattr(request, "is_untrusted_legacy_tags", False)
                            or getattr(request, "stage_0_demoted", False)
                            or getattr(request, "signature_failed", False)
                        )
                    )
                )

                # Contradiction detection between candidate recording and file's embedded tags
                if deferred_embedded_mbid and mbid_str == str(deferred_embedded_mbid).strip():
                    cand_art = (rec_meta.get("artist") or "").strip()
                    emb_art = str(baseline_artist or "").strip()
                    if cand_art and emb_art:
                        c_art_str = cand_art.lower()
                        emb_art_str = emb_art.lower()
                        fuzzy_ratio = difflib.SequenceMatcher(None, emb_art_str, c_art_str).ratio()
                        is_alias_or_substr = (c_art_str in emb_art_str) or (emb_art_str in c_art_str)
                        if fuzzy_ratio < 0.60 and not is_alias_or_substr:
                            logger.warning(
                                "[resolution_engine] Embedded metadata contradiction detected: tag artist '%s' contradicts MBID artist '%s'. Demoting tags to untrusted legacy state.",
                                emb_art,
                                cand_art,
                            )
                            if request:
                                request.untrusted_tags = True
                                request.is_untrusted_legacy_tags = True
                            is_untrusted = True

                cand_artist = rec_meta.get("artist") or ""
                b_art = str(baseline_artist).lower().strip() if baseline_artist else ""
                generic_artists = {
                    "unknown",
                    "unknown artist",
                    "various artists",
                    "va",
                    "various",
                    "soundtrack",
                    "ost",
                    "various artist",
                }
                if (
                    not veto_applies
                    and not is_untrusted
                    and cand_artist
                    and b_art
                    and b_art not in generic_artists
                    and not is_generic_title(b_art)
                ):
                    c_art = cand_artist.lower().strip()
                    overlap = (
                        c_art in b_art
                        or b_art in c_art
                        or bool(
                            {w for w in re.findall(r"\w+", b_art) if len(w) > 2}
                            & {w for w in re.findall(r"\w+", c_art) if len(w) > 2}
                        )
                        or difflib.SequenceMatcher(None, b_art, c_art).ratio() >= 0.50
                    )
                    if not overlap:
                        logger.info(
                            "[resolution_engine] Step B DROPPED MBID %s: artist '%s' disjoint from baseline '%s'",
                            mbid_str,
                            cand_artist,
                            baseline_artist,
                        )
                        acoustid_candidates_diag.append(
                            {
                                "mbid": mbid_str,
                                "title": rec_meta.get("title") or "Unknown Title",
                                "artist": cand_artist,
                                "status": "DROPPED_ARTIST_FILTER",
                                "reason": f"Candidate artist '{cand_artist}' conflicts with baseline '{baseline_artist}'",
                            }
                        )
                        continue

                # Step C: Fast in-memory title check against filename stem
                cand_title = str(rec_meta.get("title") or "").strip()
                is_non_ascii = any(ord(c) > 127 for c in cand_title)

                if cand_title and has_identifiable_filename:
                    c_lower = cand_title.lower().strip()
                    sim = difflib.SequenceMatcher(None, fn_lower, c_lower).ratio()
                    norm_c = normalize_title(c_lower)
                    if norm_fn and norm_c:
                        sim = max(sim, difflib.SequenceMatcher(None, norm_fn, norm_c).ratio())
                    c_tokens = {w for w in re.findall(r"\w+", c_lower) if len(w) > 2}
                    if fn_tokens and c_tokens:
                        common_tokens = fn_tokens & c_tokens
                        if not common_tokens:
                            # Disjoint titles sharing no significant words:
                            # If acoustic match has veto authority and no other candidate matches, give 0.65 floor.
                            if not has_matching_candidate and (
                                veto_applies or (cand_acoustid_score >= 0.95 and dur_delta_sec <= 1.0)
                            ):
                                sim = max(sim, 0.65)
                            elif is_non_ascii:
                                sim = max(sim, 0.65)
                            else:
                                sim = min(sim, 0.15)
                        else:
                            token_overlap = len(common_tokens) / max(len(fn_tokens), len(c_tokens))
                            sim = max(sim, token_overlap)
                            if veto_applies and not has_matching_candidate:
                                sim = max(sim, 0.65)
                    elif veto_applies and not has_matching_candidate:
                        sim = max(sim, 0.65)
                    elif is_non_ascii:
                        sim = max(sim, 0.65)

                    # Check exemptions before dropping (< 0.35)
                    cand_aliases = rec_meta.get("aliases") or []
                    alias_matched = False
                    max_alias_sim = 0.0
                    for alias in cand_aliases:
                        a_str = ""
                        if isinstance(alias, str):
                            a_str = alias.strip()
                        elif isinstance(alias, dict):
                            a_str = str(alias.get("name") or alias.get("title") or "").strip()
                        if a_str:
                            a_low = a_str.lower()
                            a_sim = difflib.SequenceMatcher(None, fn_lower, a_low).ratio()
                            norm_a = normalize_title(a_low)
                            if norm_fn and norm_a:
                                a_sim = max(a_sim, difflib.SequenceMatcher(None, norm_fn, norm_a).ratio())
                            if a_sim > max_alias_sim:
                                max_alias_sim = a_sim
                            if a_sim >= 0.60:
                                alias_matched = True

                    cand_isrcs_list: list[str] = []
                    raw_cand_isrcs = rec_meta.get("isrcs") or rec_meta.get("isrc_list") or []
                    if isinstance(raw_cand_isrcs, list):
                        cand_isrcs_list.extend([str(i).replace("-", "").strip().upper() for i in raw_cand_isrcs if i])
                    elif isinstance(raw_cand_isrcs, str):
                        cand_isrcs_list.append(raw_cand_isrcs.replace("-", "").strip().upper())
                    if rec_meta.get("isrc"):
                        s_isrc = str(rec_meta.get("isrc")).replace("-", "").strip().upper()
                        if s_isrc and s_isrc not in cand_isrcs_list:
                            cand_isrcs_list.append(s_isrc)

                    shares_isrc = False
                    if clean_file_isrc and cand_isrcs_list:
                        for c_isrc in cand_isrcs_list:
                            if c_isrc == clean_file_isrc:
                                shares_isrc = True
                                break
                            if len(c_isrc) >= 5 and file_isrc_prefix and c_isrc[:5] == file_isrc_prefix:
                                shares_isrc = True
                                break

                    # Title pre-filter: Drop disjoint candidates (< 0.35) when a matching candidate exists
                    # EXCEPTION: Do NOT drop immediately if:
                    # 1. Candidate title contains non-ASCII characters (any(ord(c) > 127 for c in cand_title)).
                    # 2. Candidate shares exact ISRC with the physical file (and tags are not untrusted).
                    # 3. Any alias in candidate matches target title with similarity >= 0.60.
                    if has_matching_candidate and sim < 0.35:
                        if is_non_ascii or alias_matched or (shares_isrc and not is_untrusted):
                            if alias_matched:
                                sim = max(sim, max_alias_sim)
                            elif shares_isrc and not is_untrusted:
                                sim = max(sim, 0.70)
                            elif is_non_ascii:
                                sim = max(sim, 0.65)
                            logger.info(
                                "[resolution_engine] Script/alias tolerance: PRESERVED candidate MBID %s '%s' "
                                "(sim=%.2f -> %.2f, non-ascii=%s, alias_matched=%s, shares_isrc=%s)",
                                mbid_str,
                                cand_title,
                                difflib.SequenceMatcher(None, fn_lower, c_lower).ratio(),
                                sim,
                                is_non_ascii,
                                alias_matched,
                                shares_isrc,
                            )
                        else:
                            logger.debug(
                                "[resolution_engine] Title pre-filter DROPPED MBID %s '%s': "
                                "title similarity %.2f < 0.35 against filename '%s'",
                                mbid_str,
                                cand_title,
                                sim,
                                filename_stem,
                            )
                            acoustid_candidates_diag.append(
                                {
                                    "mbid": mbid_str,
                                    "title": cand_title,
                                    "artist": rec_meta.get("artist") or "Unknown Artist",
                                    "status": "DROPPED_TITLE_PREFILTER",
                                    "reason": f"Title similarity {sim:.2f} < 0.35 against filename '{filename_stem}'",
                                }
                            )
                            continue

                elif veto_applies and not has_matching_candidate:
                    sim = 0.65
                else:
                    sim = 0.50  # Neutral similarity for untagged candidates or generic filenames

                # Ensure non-ascii or no-matching acoustic veto candidate has at least 0.65 sim for ranking
                if is_non_ascii or (not has_matching_candidate and (veto_applies or (cand_acoustid_score >= 0.95 and dur_delta_sec <= 1.0))):
                    sim = max(sim, 0.65)

                # Ranking score: 80% title similarity + 20% AcoustID cluster score
                pre_rank_score = (sim * 0.8) + (cand_acoustid_score * 0.2)

                viable_candidates.append(
                    (mbid_str, pre_rank_score, dur_delta_sec, sim, cand_acoustid_score, veto_applies)
                )

            # Exit immediately if no candidates match
            if not viable_candidates:
                logger.info(
                    "[resolution_engine] No AcoustID candidate matched filename '%s' with >= 0.35 similarity. "
                    "Skipping MusicBrainz network calls.",
                    filename_stem or "(none)",
                )
                _add_diagnostic(
                    request,
                    "Stage 3: AcoustID",
                    "miss",
                    f"No AcoustID candidate matched filename '{filename_stem or '(none)'}'.",
                    {"viable_candidates": 0},
                    candidates=acoustid_candidates_diag,
                )
                return None

            # Sort descending by composite pre_rank_score
            viable_candidates.sort(key=lambda x: x[1], reverse=True)

            # Clear-Match Short-Circuit:
            # If Candidate 1 has AcoustID score >= 0.95, duration delta <= 1.0s, raw title matches filename_stem exactly (sim >= 0.99),
            # and all other candidates have lower raw title similarity (< 0.95) and no other candidate has non-ASCII script:
            # Only fetch MusicBrainz metadata for Candidate 1 (top_candidates = [viable_candidates[0]]).
            # This satisfies the 1-HTTP-call requirement on clear matches.
            top_candidates = viable_candidates[:5]
            if viable_candidates and fn_lower:
                c1 = viable_candidates[0]
                c1_mbid, c1_rank, c1_dur_delta, c1_sim, c1_acoustid_score, c1_veto = c1
                c1_rec = rec_by_mbid.get(c1_mbid) or {}
                c1_raw_title = str(c1_rec.get("title") or "").lower().strip()
                c1_raw_sim = difflib.SequenceMatcher(None, fn_lower, c1_raw_title).ratio() if c1_raw_title else 0.0

                other_candidates = viable_candidates[1:]
                other_raw_sims = [
                    difflib.SequenceMatcher(None, fn_lower, str((rec_by_mbid.get(c[0]) or {}).get("title") or "").lower().strip()).ratio()
                    for c in other_candidates
                ]
                has_other_non_ascii = any(
                    any(ord(char) > 127 for char in str((rec_by_mbid.get(c[0]) or {}).get("title") or ""))
                    for c in other_candidates
                )
                has_other_higher_acoustid = any(c[4] > c1_acoustid_score for c in other_candidates)

                if (
                    c1_acoustid_score >= 0.95
                    and c1_dur_delta <= 1.0
                    and c1_raw_sim >= 0.99
                    and (not other_raw_sims or all(s < 0.95 for s in other_raw_sims))
                    and not has_other_non_ascii
                    and not has_other_higher_acoustid
                ):
                    top_candidates = [c1]
                    logger.info(
                        "[resolution_engine] Clear-match detected for candidate %s '%s' (score=%.2f, delta=%.2fs, raw_sim=%.2f): "
                        "capping MusicBrainz detail lookup to 1 call.",
                        c1_mbid,
                        c1_rec.get("title"),
                        c1_acoustid_score,
                        c1_dur_delta,
                        c1_raw_sim,
                    )

            top_mbids = [item[0] for item in top_candidates]

            logger.info(
                "[resolution_engine] Stage 3: %d candidate(s) passed pre-network filters; "
                "querying MusicBrainz for top %d: %s",
                len(viable_candidates),
                len(top_mbids),
                top_mbids,
            )

            # file_isrc and prefixes were already extracted prior to pre-filtering

            # ── Step C: MusicBrainz Detail Lookup ─────────────────────────────
            # ── Step D: Filename-First Candidate Scoring via WeightedMatchingEngine ─
            best_candidate: dict[str, Any] | None = None
            best_mbid: str | None = None
            best_score = 0.0
            best_veto_applied = False
            best_acoustid_score = 0.0
            best_dur_delta = 0.0
            candidates_scored: list[Any] = []

            for cand_info in top_candidates:
                dur_delta_sec = 0.0
                mbid_str = cand_info[0]
                cand_sim = cand_info[3]
                cand_acoustid_score = cand_info[4]
                veto_applies = cand_info[5]
                try:
                    cand_meta = mb_plugin.get_metadata(mbid_str)
                except Exception as exc:
                    logger.warning(
                        "[resolution_engine] Failed to fetch MB metadata for candidate %s: %s", mbid_str, exc
                    )
                    continue
                if not isinstance(cand_meta, dict):
                    continue

                # Step D: Secondary duration gate on the detailed MB metadata
                mb_dur_raw = cand_meta.get("length") or cand_meta.get("duration_ms") or cand_meta.get("duration")
                mb_dur_sec: float | None = None
                if mb_dur_raw is not None:
                    try:
                        mb_dur_val = float(mb_dur_raw)
                        # Normalize: MB `length` is in ms, raw AcoustID duration in seconds
                        if 0 < mb_dur_val < 10000:
                            mb_dur_val *= 1000.0  # seconds → ms
                        mb_dur_sec = mb_dur_val / 1000.0
                        dur_delta = abs(mb_dur_sec - file_duration_sec)
                        dur_delta_sec = dur_delta
                        norm_sim = cand_acoustid_score / 100.0 if cand_acoustid_score > 1.0 else cand_acoustid_score
                        dynamic_threshold = compute_dynamic_duration_threshold(norm_sim)
                        if dur_delta > dynamic_threshold:
                            logger.info(
                                f"[resolution_engine] Step D duration veto DROPPED MBID {mbid_str} "
                                f"('{cand_meta.get('title') or 'Unknown Title'}' by "
                                f"'{cand_meta.get('artist') or cand_meta.get('artist_name') or 'Unknown Artist'}'): "
                                f"candidate_duration={mb_dur_sec:.2f}s, file_duration={file_duration_sec:.2f}s, "
                                f"delta={dur_delta:.2f}s > {dynamic_threshold:.2f}s threshold (sim={norm_sim:.2f})."
                            )
                            acoustid_candidates_diag.append(
                                {
                                    "mbid": mbid_str,
                                    "title": cand_meta.get("title") or "Unknown Title",
                                    "artist": cand_meta.get("artist")
                                    or cand_meta.get("artist_name")
                                    or "Unknown Artist",
                                    "status": "DROPPED_STEP_D_DURATION_VETO",
                                    "candidate_duration": mb_dur_sec,
                                    "file_duration": file_duration_sec,
                                    "duration_delta": dur_delta,
                                    "threshold": dynamic_threshold,
                                }
                            )
                            continue
                    except (ValueError, TypeError):
                        mb_dur_sec = None

                # Build query track using filename_stem — baseline_title is explicitly ignored
                c_title = str(cand_meta.get("title") or "")
                c_artist = str(cand_meta.get("artist") or cand_meta.get("artist_name") or "")
                c_album = str(cand_meta.get("album") or cand_meta.get("album_title") or "")
                cand_dur_ms = int(mb_dur_sec * 1000) if mb_dur_sec is not None else None

                # Check aliases and non-ASCII / ISRC alignment for candidate title
                cand_mb_aliases = cand_meta.get("aliases") or []
                best_cand_mb_title = c_title

                # Check candidate title similarity against filename_stem and baseline_title
                target_titles = [t for t in [filename_stem, baseline_title] if t]
                raw_title_sim = 0.0
                for tgt in target_titles:
                    tgt_low = tgt.lower().strip()
                    s = difflib.SequenceMatcher(None, tgt_low, c_title.lower().strip()).ratio()
                    norm_tgt = normalize_title(tgt_low)
                    norm_c = normalize_title(c_title.lower().strip())
                    if norm_tgt and norm_c:
                        s = max(s, difflib.SequenceMatcher(None, norm_tgt, norm_c).ratio())
                    if s > raw_title_sim:
                        raw_title_sim = s

                best_alias_ratio = raw_title_sim
                alias_transliteration_confirmed = False

                for alias in cand_mb_aliases:
                    a_name = alias if isinstance(alias, str) else (alias.get("name") or alias.get("title") or "")
                    if a_name:
                        a_str_low = str(a_name).lower().strip()
                        norm_a = normalize_title(a_str_low)
                        for tgt in target_titles:
                            tgt_low = tgt.lower().strip()
                            ratio = difflib.SequenceMatcher(None, tgt_low, a_str_low).ratio()
                            norm_tgt = normalize_title(tgt_low)
                            if norm_tgt and norm_a:
                                ratio = max(ratio, difflib.SequenceMatcher(None, norm_tgt, norm_a).ratio())
                            if ratio > best_alias_ratio:
                                best_alias_ratio = ratio
                                best_cand_mb_title = str(a_name)
                            if ratio >= 0.60:
                                alias_transliteration_confirmed = True

                # Check if candidate shares ISRC with file
                cand_isrcs_d = []
                raw_isrcs_d = cand_meta.get("isrcs") or cand_meta.get("isrc_list") or []
                if isinstance(raw_isrcs_d, list):
                    cand_isrcs_d.extend([str(i).replace("-", "").strip().upper() for i in raw_isrcs_d if i])
                elif isinstance(raw_isrcs_d, str):
                    cand_isrcs_d.append(raw_isrcs_d.replace("-", "").strip().upper())
                if cand_meta.get("isrc"):
                    s_isrc_d = str(cand_meta.get("isrc")).replace("-", "").strip().upper()
                    if s_isrc_d and s_isrc_d not in cand_isrcs_d:
                        cand_isrcs_d.append(s_isrc_d)

                isrc_prefix_match_d = False
                if clean_file_isrc and cand_isrcs_d:
                    for c_isrc in cand_isrcs_d:
                        if c_isrc == clean_file_isrc or (
                            len(c_isrc) >= 5 and file_isrc_prefix and c_isrc[:5] == file_isrc_prefix
                        ):
                            isrc_prefix_match_d = True
                            break

                if raw_title_sim < 0.50 and alias_transliteration_confirmed:
                    cand_sim = 1.0
                    c_title = best_cand_mb_title
                    logger.info(
                        "[resolution_engine] Alias transliteration match: MBID %s alias '%s' matched target (sim -> 1.0)",
                        mbid_str,
                        best_cand_mb_title,
                    )
                elif best_alias_ratio >= 0.60:
                    c_title = best_cand_mb_title
                elif (not c_title.isascii()) and isrc_prefix_match_d and filename_stem:
                    c_title = filename_stem

                # Build query track: when veto applies or tags are untrusted, do not let
                # contaminated baseline artist pollute the query track
                if is_untrusted:
                    # In untrusted mode, candidate text matching must evaluate candidate title against filename_stem
                    # and acoustic similarity, not against the tainted tag artist
                    matcher_score = ((cand_sim * 0.7) + (cand_acoustid_score * 0.3)) * 100.0
                else:
                    query_title = c_title if veto_applies else (filename_stem or c_title)
                    query_artist = c_artist if veto_applies else (baseline_artist or c_artist)
                    query_album = baseline_album or c_album

                    query_track = EchosyncTrack(
                        raw_title=query_title,
                        title=query_title,
                        artist_name=query_artist,
                        album_title=query_album,
                        duration_ms=file_duration_ms if file_duration_ms > 0 else None,
                    )
                    cand_ver = cand_meta.get("disambiguation") or cand_meta.get("version")
                    if not cand_ver and c_title:
                        from core.matching_engine.track_parser import extract_version_descriptors

                        _, _ext_v, _ext_e = extract_version_descriptors(c_title)
                        cand_ver = _ext_v or _ext_e
                    cand_track = EchosyncTrack(
                        raw_title=c_title,
                        title=c_title,
                        artist_name=c_artist,
                        album_title=c_album,
                        duration_ms=cand_dur_ms,
                        version=cand_ver,
                        edition=cand_ver,
                    )
                    dynamic_base, dynamic_limit = compute_dynamic_duration_bounds(cand_acoustid_score or 0.0)
                    match_res = self.matcher.calculate_match(
                        query_track,
                        cand_track,
                        context="metadata_resolution",
                        tolerance_override_ms=int(dynamic_limit * 1000),
                    )
                    matcher_score = match_res.confidence_score if match_res else 0.0

                raw_releases = (
                    cand_meta.get("releases")
                    or cand_meta.get("release-list")
                    or cand_meta.get("release_list")
                    or []
                )
                cand_meta["releases"] = raw_releases

                # Album type bonus for canonical studio releases
                release_group = cand_meta.get("release_group") or cand_meta.get("release-group") or {}
                if not release_group and raw_releases:
                    for r in raw_releases:
                        if isinstance(r, dict):
                            rg = r.get("release-group") or r.get("release_group") or {}
                            if rg.get("primary_type") == "Album" or rg.get("primary-type") == "Album":
                                release_group = rg
                                break
                p_type = release_group.get("primary_type") or release_group.get("primary-type")
                prefer_studio = request.prefer_studio_album if request else True
                album_bonus = 5.0 if prefer_studio and p_type == "Album" else 0.0

                # Duration proximity weight (quadratic decay with dynamic bounds)
                if cand_dur_ms is not None and file_duration_ms > 0:
                    cand_sim = cand_acoustid_score or (details.get("score") if isinstance(details, dict) else 0.0) or 0.0
                    dynamic_base, dynamic_limit = compute_dynamic_duration_bounds(cand_sim)
                    dur_weight = calculate_acoustid_duration_weight(
                        file_duration_sec,
                        cand_dur_ms / 1000.0,
                        base_sec=dynamic_base,
                        max_sec=dynamic_limit,
                    )
                else:
                    dur_weight = 1.0  # Unknown duration — no penalty

                # Release group count, popularity bonus, and canonical weight
                rg_count = (
                    cand_meta.get("release_group_count")
                    or (len(cand_meta["release-groups"]) if isinstance(cand_meta.get("release-groups"), list) else None)
                    or (len(cand_meta["release_groups"]) if isinstance(cand_meta.get("release_groups"), list) else None)
                    or cand_meta.get("release_count")
                    or len(raw_releases)
                )
                cand_meta["release_group_count"] = rg_count
                release_count = cand_meta.get("release_count") or len(raw_releases)
                cand_meta["release_count"] = release_count

                # Continuous logarithmic scaling: min(10.0, 3.0 * log10(R + 1))
                pop_bonus = min(10.0, 3.0 * math.log10(rg_count + 1))
                canon_weight = 10.0 if rg_count >= 20 else (5.0 if rg_count >= 5 else 0.0)
                popularity_bonus = pop_bonus
                canonical_weight = canon_weight

                # ISRC penalty or bonus
                raw_isrcs = (
                    cand_meta.get("isrcs")
                    or cand_meta.get("isrc-list")
                    or cand_meta.get("isrc_list")
                    or []
                )
                if isinstance(raw_isrcs, str):
                    raw_isrcs = [raw_isrcs]
                cand_isrcs = [
                    (item if isinstance(item, str) else item.get("isrc", ""))
                    for item in raw_isrcs
                ]
                cand_isrcs = [i.strip().upper() for i in cand_isrcs if i]
                single_isrc = cand_meta.get("isrc")
                if single_isrc and isinstance(single_isrc, str) and single_isrc.strip().upper() not in cand_isrcs:
                    cand_isrcs.append(single_isrc.strip().upper())
                cand_meta["isrcs"] = cand_isrcs

                clean_cand_isrcs = [str(i).replace("-", "").strip().upper() for i in cand_isrcs if i]
                is_exact_isrc_match = bool(
                    clean_file_isrc
                    and (clean_file_isrc in clean_cand_isrcs or (file_isrc and file_isrc.strip().upper() in cand_isrcs))
                )

                stage_0_demoted = bool(getattr(request, "stage_0_demoted", False)) if request else False
                if is_exact_isrc_match and not stage_0_demoted:
                    # Authoritative embedded stream ISRC grants Master ISRC Match bonus
                    # (+25.0 when text tags are untrusted, +50.0 when verified).
                    # Demoted Stage 0 files (corrupted/unverified embedded MBID) get 0.0 bonus.
                    isrc_adjustment = 25.0 if is_untrusted else 50.0
                    cand_meta["isrc_match"] = True
                else:
                    cand_meta["isrc_match"] = False
                    isrc_adjustment = calculate_isrc_penalty_or_bonus(file_isrc, cand_isrcs)
                    if is_untrusted and isrc_adjustment > 0:
                        # Do NOT evaluate unverified physical tags for prefix bonuses.
                        # Only allow aggregator penalties (< 0).
                        isrc_adjustment = 0.0

                cand_meta["duration_delta_sec"] = dur_delta_sec

                # Cover Disambiguation Gate:
                # delta_sim = sim_cand - sim_runner_up
                other_sims = [c[4] for c in top_candidates if c[0] != mbid_str]
                runner_up_sim = max(other_sims) if other_sims else 0.0
                delta_sim = cand_acoustid_score - runner_up_sim if other_sims else 1.0

                album_str = str(c_album or "").lower()
                rg_title_str = str(release_group.get("title") or "").lower()
                c_title_lower = str(c_title or "").lower()
                c_artist_lower = str(c_artist or "").lower()
                is_cover_collection = any(
                    k in album_str or k in rg_title_str or k in c_title_lower or k in c_artist_lower
                    for k in ("cover", "tribute", "karaoke")
                )

                if delta_sim > 0.08:
                    cover_penalty = 0.0
                elif is_cover_collection and (abs(delta_sim) <= 0.08 or delta_sim < -0.08):
                    cover_penalty = -25.0
                else:
                    cover_penalty = 0.0

                # Variant / Remix / Instrumental Disambiguation Gate:
                # If candidate title, disambiguation, or album indicates a non-original variant
                # (remix, instrumental, karaoke, acapella, acoustic, live, demo, 5.1 mix, etc.)
                # while baseline title / filename is clean, deduct 25.0 points from cand_score.
                base_clean_for_remix = (baseline_title or filename_stem or "").lower()
                _variant_cues = (
                    "mix",
                    "remix",
                    "country mix",
                    "acoustic",
                    "edit",
                    "live",
                    "instrumental",
                    "karaoke",
                    "acapella",
                    "a cappella",
                    "demo",
                )
                baseline_has_remix_cue = any(
                    re.search(rf"\b{re.escape(k)}\b", base_clean_for_remix) for k in _variant_cues
                )
                c_disambig = str(cand_meta.get("disambiguation") or cand_meta.get("version") or "").lower()
                rg_sec_types = [
                    str(st).lower()
                    for st in (
                        release_group.get("secondary_types")
                        or release_group.get("secondary-types")
                        or ([release_group.get("secondary_type")] if release_group.get("secondary_type") else [])
                    )
                ]
                _strict_title_variants = (
                    "instrumental",
                    "karaoke",
                    "acapella",
                    "a cappella",
                    "remix",
                    "acoustic",
                    "live",
                    "demo",
                    "5.1 mix",
                    "club mix",
                    "radio edit",
                )
                _album_only_variants = ("instrumental", "karaoke", "acapella", "a cappella")
                c_is_remix_variant = (
                    any(k in c_disambig for k in _variant_cues)
                    or any(re.search(rf"\b{re.escape(k)}\b", c_title_lower) for k in _strict_title_variants)
                    or any(re.search(rf"\b{re.escape(k)}\b", album_str) for k in _album_only_variants)
                    or any(k in rg_sec_types for k in ("remix", "dj-mix", "live"))
                )

                remix_penalty = -25.0 if (c_is_remix_variant and not baseline_has_remix_cue) else 0.0

                # Final score: candidate scoring combines matcher score (70%), duration weight (30%), album bonus, popularity bonus, canonical weight, cover penalty, remix penalty, and ISRC adjustment
                raw_cand_score = (
                    (matcher_score * 0.7)
                    + (dur_weight * 30.0)
                    + album_bonus
                    + popularity_bonus
                    + canonical_weight
                    + cover_penalty
                    + remix_penalty
                    + isrc_adjustment
                )
                cand_score = raw_cand_score
                if veto_applies:
                    cand_sim = max(cand_sim, 0.65)

                logger.info(
                    "[resolution_engine] Stage 3 candidate MBID %s '%s': "
                    "matcher=%.1f dur_weight=%.3f album_bonus=%.1f pop_bonus=%.1f canon_weight=%.1f cover_pen=%.1f remix_pen=%.1f isrc_adj=%.1f veto=%s => score=%.2f (raw=%.2f)",
                    mbid_str,
                    c_title,
                    matcher_score,
                    dur_weight,
                    album_bonus,
                    popularity_bonus,
                    canonical_weight,
                    cover_penalty,
                    remix_penalty,
                    isrc_adjustment,
                    veto_applies,
                    min(100.0, max(0.0, cand_score)),
                    raw_cand_score,
                )
                cand_diag_entry = {
                    "mbid": mbid_str,
                    "title": c_title,
                    "artist": c_artist,
                    "album": c_album,
                    "matcher_score": matcher_score,
                    "duration_weight": dur_weight,
                    "album_bonus": album_bonus,
                    "popularity_bonus": popularity_bonus,
                    "canonical_weight": canonical_weight,
                    "release_count": release_count,
                    "release_group_count": rg_count,
                    "cover_penalty": cover_penalty,
                    "remix_penalty": remix_penalty,
                    "isrc_adjustment": isrc_adjustment,
                    "isrc_match": is_exact_isrc_match,
                    "duration_delta_sec": dur_delta_sec,
                    "isrcs": cand_isrcs,
                    "file_isrc": file_isrc,
                    "delta_sim": delta_sim,
                    "is_cover_collection": is_cover_collection,
                    "veto_applied": veto_applies,
                    "raw_score": raw_cand_score,
                    "total_score": min(100.0, max(0.0, raw_cand_score)),
                    "status": "EVALUATED",
                }
                acoustid_candidates_diag.append(cand_diag_entry)

                candidates_scored.append(
                    (raw_cand_score, mbid_str, cand_meta, veto_applies, cand_acoustid_score, dur_delta_sec, cand_diag_entry)
                )

                # Short-circuit: When the top candidate is an unambiguous exact match
                # (cand_score >= 100.0, dur_delta_sec <= 1.0s, raw title similarity >= 0.95)
                # and no remaining candidate has a competing exact title match (raw_sim >= 0.95),
                # stop querying MusicBrainz to avoid redundant network egress.
                target_title_clean = (filename_stem or baseline_title or "").lower().strip()
                raw_title_sim = (
                    difflib.SequenceMatcher(None, target_title_clean, c_title.lower().strip()).ratio()
                    if target_title_clean and c_title
                    else 0.0
                )

                has_competing_exact_candidate = False
                for other_item in top_candidates[len(candidates_scored):]:
                    other_mbid = other_item[0]
                    other_acoustid_score = other_item[4] if len(other_item) > 4 else 0.0
                    other_rec = rec_by_mbid.get(other_mbid) or {}
                    other_t = str(other_rec.get("title") or "").lower().strip()
                    if other_t and target_title_clean:
                        other_raw_sim = difflib.SequenceMatcher(None, target_title_clean, other_t).ratio()
                        if other_raw_sim >= 0.95:
                            has_competing_exact_candidate = True
                            break
                    if other_acoustid_score >= 0.90 or (other_t and not other_t.isascii()):
                        has_competing_exact_candidate = True
                        break
                    if other_acoustid_score > cand_acoustid_score:
                        has_competing_exact_candidate = True
                        break

                if clean_file_isrc and not is_exact_isrc_match:
                    has_competing_exact_candidate = True

                if (
                    raw_cand_score >= 100.0
                    and dur_delta_sec <= 1.0
                    and raw_title_sim >= 0.95
                    and not has_competing_exact_candidate
                ):
                    logger.info(
                        "[resolution_engine] Short-circuiting candidate evaluation: candidate (%s) is an unambiguous exact match (score=%.1f, delta=%.2fs, raw_sim=%.2f).",
                        mbid_str,
                        min(100.0, max(0.0, raw_cand_score)),
                        dur_delta_sec,
                        raw_title_sim,
                    )
                    break

            def candidate_ranking_key(cand_tuple):
                # cand_tuple: (raw_cand_score, mbid, meta, veto, acoustid_score, dur_delta, diag)
                raw_score = cand_tuple[0]
                meta = cand_tuple[2] or {}
                has_isrc = 1 if meta.get("isrc_match") else 0
                rgs = meta.get("release_group_count", 0)
                dur_delta = abs(
                    cand_tuple[5]
                    if len(cand_tuple) > 5 and isinstance(cand_tuple[5], (int, float))
                    else meta.get("duration_delta_sec", 0.0)
                )
                return (raw_score, has_isrc, rgs, -dur_delta)

            valid_scored = [c for c in candidates_scored if c[0] > 0]
            if valid_scored:
                winner_tuple = max(valid_scored, key=candidate_ranking_key)
                (
                    best_score,
                    best_mbid,
                    best_candidate,
                    best_veto_applied,
                    best_acoustid_score,
                    best_dur_delta,
                    winner_diag,
                ) = winner_tuple
                winner_diag["status"] = "WINNER"

            if best_candidate and best_mbid:
                cand_year, cand_track, cand_disc = _extract_release_details(
                    best_candidate,
                    recording_id=best_mbid,
                )
                clamped_winner_score = min(100.0, max(0.0, best_score))
                logger.info(
                    "[resolution_engine] Stage 3 WINNER MBID %s '%s' (score=%.2f, raw=%.2f, veto=%s, filename_stem='%s')",
                    best_mbid,
                    best_candidate.get("title"),
                    clamped_winner_score,
                    best_score,
                    best_veto_applied,
                    filename_stem,
                )
                for c in acoustid_candidates_diag:
                    if c.get("mbid") == best_mbid and c.get("status") == "EVALUATED":
                        c["status"] = "WINNER"
                    elif c.get("status") == "EVALUATED":
                        c["status"] = "RUNNER_UP"
                _add_diagnostic(
                    request,
                    "Stage 3: AcoustID",
                    "hit",
                    f"AcoustID matched recording '{best_candidate.get('title')}' with score {clamped_winner_score:.2f}",
                    {
                        "winner_mbid": best_mbid,
                        "score": clamped_winner_score,
                        "raw_score": best_score,
                        "veto_applied": best_veto_applied,
                    },
                    candidates=acoustid_candidates_diag,
                )
                result_payload = {
                    "title": str(best_candidate.get("title") or baseline_title),
                    "artist": str(best_candidate.get("artist") or best_candidate.get("artist_name") or ""),
                    "album": str(best_candidate.get("album") or best_candidate.get("album_title") or ""),
                    "year": cand_year,
                    "track_number": cand_track,
                    "disc_number": cand_disc,
                    "musicbrainz_track_id": best_mbid,
                    "musicbrainz_release_id": best_candidate.get("release_id") or best_candidate.get("mb_release_id"),
                    "acoustid_id": acoustid_id,
                    "isrc": best_candidate.get("isrc"),
                    "candidate_score": min(100.0, max(0.0, best_score)),
                    "acoustid_score": best_acoustid_score,
                    "duration_delta_sec": best_dur_delta,
                    "veto_applied": best_veto_applied,
                }
                # Explicitly dereference intermediate structures to prevent heap retention
                details = None
                recordings = None
                candidate_mbids = None
                rec_by_mbid = None
                viable_candidates = None
                top_candidates = None
                best_candidate = None
                return result_payload

            logger.info(
                "[resolution_engine] All AcoustID candidate(s) for '%s' were rejected by duration/similarity gates. "
                "Falling back to subsequent resolution stages.",
                filename_stem or filename or "(none)",
            )
            _add_diagnostic(
                request,
                "Stage 3: AcoustID",
                "miss",
                "All AcoustID candidate(s) rejected by duration/similarity gates.",
                {"candidates_evaluated": len(acoustid_candidates_diag)},
                candidates=acoustid_candidates_diag,
            )
        except Exception as exc:
            logger.warning("[resolution_engine] AcoustID resolution error: %s", exc)
            _add_diagnostic(
                request,
                "Stage 3: AcoustID",
                "error",
                f"AcoustID resolution error: {exc}",
                {"error": str(exc)},
                candidates=acoustid_candidates_diag,
            )

        return None

    def _resolve_isrc(
        self,
        isrc: str,
        baseline_title: str,
        filename: str,
        tag_title: str | None,
        has_signature: bool = False,
    ) -> dict[str, Any] | None:
        """Query ISRC resolution via dispatch_isrc_lookup."""
        try:
            from services.isrc_lookup_service import dispatch_isrc_lookup

            isrc_track = dispatch_isrc_lookup(str(isrc).strip())
            if not isrc_track:
                return None

            cand_title = isrc_track.title or getattr(isrc_track, "raw_title", "") or ""
            if (
                cand_title
                and not has_signature
                and not verify_title_trust_gate(
                    candidate_title=cand_title,
                    baseline_title=baseline_title,
                    filename=filename,
                    tag_title=tag_title,
                    min_similarity=0.60,
                    # ISRC is a deterministic ISO identifier — filename similarity
                    # confirmation is not applicable for ISRC-sourced candidates.
                    bypass_filename_check=True,
                )
            ):
                logger.warning(
                    "[resolution_engine] Trust Gate REJECTED ISRC candidate '%s' vs baseline '%s'",
                    cand_title,
                    baseline_title,
                )
                return None

            mbid = (
                isrc_track.identifiers.get("musicbrainz_id")
                if isinstance(isrc_track.identifiers, dict)
                else getattr(isrc_track, "musicbrainz_id", None)
            )
            rel_id = (
                isrc_track.identifiers.get("musicbrainz_release_group_id")
                if isinstance(isrc_track.identifiers, dict)
                else None
            )

            return {
                "title": cand_title,
                "artist": isrc_track.artist_name,
                "album": isrc_track.album_title,
                "year": isrc_track.release_year,
                "track_number": isrc_track.track_number,
                "disc_number": isrc_track.disc_number,
                "musicbrainz_track_id": mbid,
                "musicbrainz_release_id": rel_id,
                "duration_ms": isrc_track.duration_ms,
                "source": (
                    isrc_track.identifiers.get("source")
                    if isinstance(isrc_track.identifiers, dict)
                    else None
                ),
            }
        except Exception as exc:
            logger.warning("[resolution_engine] ISRC resolution error: %s", exc)
            return None

    def _resolve_text_waterfall(
        self,
        baseline_title: str,
        baseline_artist: str,
        baseline_album: str,
        file_duration_ms: int,
        filename: str,
        tag_title: str | None,
        baseline_isrc: str | None = None,
        has_signature: bool = False,
        request: ResolutionRequest | None = None,
    ) -> dict[str, Any] | None:
        """Scoped text search waterfall with prefix sanitization and strict recording: + artist: matching.

        Blocks artist-only discography leaks ([] fallback).
        """
        text_candidates_diag: list[dict[str, Any]] = []

        if not baseline_title or not baseline_artist:
            _add_diagnostic(
                request,
                "Stage 5: Text Waterfall",
                "skipped",
                "Missing baseline title or artist for text search waterfall.",
            )
            return None

        # Sanitize track prefixes (e.g., "01 - Title", "01. Title")
        sanitized_title = re.sub(r"^(?:(?:\d{1,2}[.-])?\d{1,3}[\s\-_.]{1,3}\s*)+", "", str(baseline_title)).strip()
        if not sanitized_title:
            sanitized_title = baseline_title

        mb_client = self._get_mb_plugin()
        if not mb_client:
            _add_diagnostic(
                request,
                "Stage 5: Text Waterfall",
                "skipped",
                "MusicBrainz plugin not available for text search waterfall.",
            )
            return None

        query_track = EchosyncTrack(
            raw_title=sanitized_title,
            title=sanitized_title,
            artist_name=baseline_artist,
            album_title=baseline_album,
            duration_ms=file_duration_ms if file_duration_ms > 0 else None,
        )

        try:
            # Strict query via MusicBrainzClient
            results = mb_client.search_metadata(query_track, limit=5) if hasattr(mb_client, "search_metadata") else None
            if not results:
                # Block artist-only discography leaks
                _add_diagnostic(
                    request,
                    "Stage 5: Text Waterfall",
                    "miss",
                    f"No MusicBrainz search results found for query '{sanitized_title}' by '{baseline_artist}'.",
                    {"query_title": sanitized_title, "query_artist": baseline_artist},
                )
                return None

            results_list = results if isinstance(results, (list, tuple)) else [results]
            candidate_tracks = []
            for item in results_list:
                cand_t = None
                mbid = None
                if isinstance(item, EchosyncTrack):
                    cand_t = item
                    mbid = item.musicbrainz_id
                    if not mbid and isinstance(item.identifiers, dict):
                        mbid = item.identifiers.get("musicbrainz_recording_id") or item.identifiers.get("mbid")
                elif isinstance(item, dict):
                    mbid = item.get("recording_id") or item.get("mbid")
                    cand_t = EchosyncTrack(
                        raw_title=item.get("title") or "",
                        artist_name=item.get("artist") or item.get("artist_name") or "",
                        album_title=item.get("album") or item.get("album_title") or "",
                        musicbrainz_id=mbid,
                    )
                if cand_t and mbid:
                    candidate_tracks.append((cand_t, mbid))

            if not candidate_tracks:
                _add_diagnostic(
                    request,
                    "Stage 5: Text Waterfall",
                    "miss",
                    f"No usable candidate tracks in search results for '{sanitized_title}'.",
                    candidates=text_candidates_diag,
                )
                return None

            matcher = self.matcher
            best_score = 0.0
            best_cand = None
            best_mbid = None

            for cand, mbid in candidate_tracks:
                cand_title = cand.title or cand.raw_title
                if not has_signature and not verify_title_trust_gate(
                    candidate_title=cand_title,
                    baseline_title=baseline_title,
                    filename=filename,
                    tag_title=tag_title,
                    min_similarity=0.60,
                ):
                    text_candidates_diag.append(
                        {
                            "mbid": mbid,
                            "title": cand_title,
                            "artist": cand.artist_name,
                            "status": "DROPPED_TRUST_GATE",
                            "reason": f"Title trust gate failed for candidate '{cand_title}' vs baseline '{baseline_title}'",
                        }
                    )
                    continue

                # Stage 5 MusicBrainz Text Waterfall Duration Decay Curve
                text_dur_weight = 1.0
                if file_duration_ms > 0 and cand.duration_ms:
                    try:
                        cand_dur_val = float(cand.duration_ms)
                        cand_dur_sec = cand_dur_val / 1000.0 if cand_dur_val > 1000 else cand_dur_val
                        track_dur_sec = file_duration_ms / 1000.0
                        text_dur_weight = calculate_text_duration_weight(track_dur_sec, cand_dur_sec)
                        if text_dur_weight <= 0.0:
                            # Complete failure threshold: delta > 8.0s -> 0.0
                            text_candidates_diag.append(
                                {
                                    "mbid": mbid,
                                    "title": cand_title,
                                    "artist": cand.artist_name,
                                    "status": "DROPPED_DURATION_DELTA",
                                    "candidate_duration": cand_dur_sec,
                                    "file_duration": track_dur_sec,
                                    "reason": f"Duration delta > 8.0s (track: {track_dur_sec:.1f}s, cand: {cand_dur_sec:.1f}s)",
                                }
                            )
                            continue
                    except (ValueError, TypeError):
                        pass

                match_res = matcher.calculate_match(query_track, cand)
                raw_score = match_res.confidence_score if match_res else 0.0
                score = raw_score * text_dur_weight
                logger.info(
                    "[resolution_engine] Stage 5 candidate MBID %s '%s': raw_score=%.1f dur_weight=%.2f => score=%.2f",
                    mbid,
                    cand_title,
                    raw_score,
                    text_dur_weight,
                    score,
                )
                text_candidates_diag.append(
                    {
                        "mbid": mbid,
                        "title": cand_title,
                        "artist": cand.artist_name,
                        "album": cand.album_title,
                        "raw_score": raw_score,
                        "duration_weight": text_dur_weight,
                        "total_score": score,
                        "status": "EVALUATED",
                    }
                )
                if score > best_score:
                    best_score = score
                    best_cand = cand
                    best_mbid = mbid

            if best_score >= 85.0 and best_mbid and best_cand:
                # Retrieve canonical recording metadata if available
                meta = None
                try:
                    meta = mb_client.get_metadata(best_mbid)
                except Exception as meta_err:
                    logger.debug("[resolution_engine] Metadata fetch failed for %s: %s", best_mbid, meta_err)

                final_title = (
                    (meta.get("title") if isinstance(meta, dict) else getattr(meta, "title", None))
                    or best_cand.title
                    or sanitized_title
                )
                final_artist = (
                    (
                        (meta.get("artist") or meta.get("artist_name"))
                        if isinstance(meta, dict)
                        else (getattr(meta, "artist_name", None) or getattr(meta, "artist", None))
                    )
                    or best_cand.artist_name
                    or baseline_artist
                )
                final_album = (
                    (
                        (meta.get("album") or meta.get("album_title"))
                        if isinstance(meta, dict)
                        else (getattr(meta, "album_title", None) or getattr(meta, "album", None))
                    )
                    or best_cand.album_title
                    or baseline_album
                )
                final_release_id = (
                    meta.get("release_id") if isinstance(meta, dict) else getattr(meta, "mb_release_id", None)
                )

                final_year, final_track, final_disc = _extract_release_details(
                    meta,
                    recording_id=best_mbid,
                    fallback_year=getattr(best_cand, "release_year", None),
                    fallback_track=getattr(best_cand, "track_number", None),
                    fallback_disc=getattr(best_cand, "disc_number", None),
                )

                final_isrc = (
                    (meta.get("isrc") if isinstance(meta, dict) else getattr(meta, "isrc", None))
                    or getattr(best_cand, "isrc", None)
                    or baseline_isrc
                )

                for c in text_candidates_diag:
                    if c.get("mbid") == best_mbid and c.get("status") == "EVALUATED":
                        c["status"] = "WINNER"
                    elif c.get("status") == "EVALUATED":
                        c["status"] = "RUNNER_UP"

                _add_diagnostic(
                    request,
                    "Stage 5: Text Waterfall",
                    "hit",
                    f"Text Waterfall matched recording '{final_title}' with score {best_score:.2f}",
                    {
                        "winner_mbid": best_mbid,
                        "score": best_score,
                    },
                    candidates=text_candidates_diag,
                )

                result_payload = {
                    "title": final_title,
                    "artist": final_artist,
                    "album": final_album,
                    "year": final_year,
                    "track_number": final_track,
                    "disc_number": final_disc,
                    "musicbrainz_track_id": best_mbid,
                    "musicbrainz_release_id": final_release_id,
                    "isrc": final_isrc,
                    "confidence_score": best_score / 100.0,
                }
                # Explicitly dereference intermediate structures to prevent heap retention
                meta = None
                results = None
                results_list = None
                candidate_tracks = None
                best_cand = None
                return result_payload

            _add_diagnostic(
                request,
                "Stage 5: Text Waterfall",
                "miss",
                f"No candidate met the >= 85.0 confidence threshold (best score: {best_score:.2f}).",
                {"candidates_evaluated": len(text_candidates_diag), "best_score": best_score},
                candidates=text_candidates_diag,
            )
        except Exception as exc:
            logger.warning("[resolution_engine] Scoped text waterfall error: %s", exc)
            _add_diagnostic(
                request,
                "Stage 5: Text Waterfall",
                "error",
                f"Text waterfall error: {exc}",
                {"error": str(exc)},
                candidates=text_candidates_diag,
            )

        return None
