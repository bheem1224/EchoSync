from pathlib import Path
from typing import Any
from core.models import EchosyncTrack, EchosyncMedia
from core.matching_engine.fingerprinting import FingerprintGenerator
from core.tiered_logger import get_logger

logger = get_logger("core.metadata.dsp")


def _tags_to_echosync_track(
    file_path: Path,
    raw_tags: dict[str, Any],
    duration_ms: int = 0,
    chromaprint: str | None = None,
) -> EchosyncTrack:
    tag_title = raw_tags.get("title")
    tag_artist = raw_tags.get("artist") or raw_tags.get("artist_name") or ""
    tag_album = raw_tags.get("album") or raw_tags.get("album_title") or ""
    raw_title = str(tag_title).strip() if tag_title else file_path.stem

    parsed_track_num: int | None = None
    tag_track = raw_tags.get("track_number") or raw_tags.get("tracknumber")
    if tag_track:
        try:
            parsed_track_num = int(str(tag_track).split("/")[0].strip())
        except (ValueError, TypeError):
            parsed_track_num = None

    parsed_disc_num: int | None = None
    tag_disc = raw_tags.get("disc_number") or raw_tags.get("discnumber")
    if tag_disc:
        try:
            parsed_disc_num = int(str(tag_disc).split("/")[0].strip())
        except (ValueError, TypeError):
            parsed_disc_num = None

    parsed_year: int | None = None
    tag_year = raw_tags.get("year") or raw_tags.get("date")
    if tag_year:
        try:
            parsed_year = int(str(tag_year)[:4])
        except (ValueError, TypeError):
            parsed_year = None

    if duration_ms <= 0:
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

    mbid = (
        raw_tags.get("musicbrainz_id")
        or raw_tags.get("mbid")
        or raw_tags.get("recording_id")
        or raw_tags.get("musicbrainz_trackid")
    )
    mb_release_id = (
        raw_tags.get("musicbrainz_release_id") or raw_tags.get("musicbrainz_albumid") or raw_tags.get("release_mbid")
    )

    custom_tags: dict[str, str] = {}
    for k, v in raw_tags.items():
        if isinstance(v, (str, int, float, bool)):
            custom_tags[k] = str(v)

    from core.matching_engine.track_parser import normalize_track_dto

    resolved_duration_ms = duration_ms if duration_ms > 0 else None
    track = EchosyncTrack(
        raw_title=raw_title,
        title=raw_title,
        display_title=raw_title,
        artist_name=str(tag_artist).strip() if tag_artist else "",
        album_title=str(tag_album).strip() if tag_album else "",
        duration_ms=resolved_duration_ms,
        track_number=parsed_track_num,
        disc_number=parsed_disc_num,
        release_year=parsed_year,
        isrc=raw_tags.get("isrc"),
        musicbrainz_id=str(mbid).strip() if mbid else None,
        mb_release_id=str(mb_release_id).strip() if mb_release_id else None,
        acoustid_id=raw_tags.get("acoustid_id") or raw_tags.get("acoustid"),
        fingerprint=chromaprint,
        custom_tags=custom_tags,
        media=[
            EchosyncMedia(
                file_path=str(file_path),
                duration_ms=resolved_duration_ms,
            )
        ],
    )
    return normalize_track_dto(track)


def extract_physical_tags(file_path: Path) -> EchosyncTrack:
    """Extract raw physical header tags from audio file using Rust DSP, returning a baseline EchosyncTrack."""
    raw_tags: dict[str, Any] = {}
    try:
        import echosync_core

        raw_tags = echosync_core.extract_metadata(str(file_path)) or {}
    except Exception as exc:
        logger.debug("[dsp] Failed to extract header tags from %s: %s", file_path.name, exc)

    return _tags_to_echosync_track(file_path, raw_tags)


def probe_physical_audio(
    file_path: Path,
    channels: int = 2,
    duration_ms: int = 0,
    existing_chromaprint: str | None = None,
    log_prefix: str = "[resolution_engine]",
) -> EchosyncTrack:
    """Handles native Rust FFI calls, duration clamping, and channel gating.

    Returns an EchosyncTrack populated with baseline tags, duration, and chromaprint.
    """
    raw_tags: dict[str, Any] = {}
    try:
        import echosync_core

        raw_tags = echosync_core.extract_metadata(str(file_path)) or {}
    except Exception as exc:
        logger.debug("%s Failed to extract header tags from %s: %s", log_prefix, file_path.name, exc)

    # Determine channel count from tags if present
    try:
        raw_ch = raw_tags.get("channels")
        if raw_ch is not None:
            channels = int(raw_ch)
    except (ValueError, TypeError):
        pass

    # Extract duration from physical header if not already provided
    if duration_ms <= 0:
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

    chromaprint = existing_chromaprint
    audio_analysis: dict[str, Any] | None = None

    if chromaprint and len(chromaprint) > 4000:
        logger.warning(
            "%s Stale chromaprint detected (len=%d > 4000); "
            "invalidating and regenerating via clamped Rust DSP engine: %s",
            log_prefix,
            len(chromaprint),
            file_path.name,
        )
        chromaprint = None

    ext_lower = file_path.suffix.lower().lstrip(".")
    is_lossless_pcm = ext_lower in {"flac", "wav", "alac", "aiff"}

    if not chromaprint:
        if channels > 2:
            logger.info(
                "%s Multi-channel audio (%d channels) for %s; skipping Chromaprint extraction.",
                log_prefix,
                channels,
                file_path.name,
            )
        else:
            try:
                import echosync_core

                if ext_lower not in {"dsf", "dff", "dsd"} and hasattr(echosync_core, "analyze_and_fingerprint_audio"):
                    try:
                        analysis = echosync_core.analyze_and_fingerprint_audio(
                            str(file_path), True, is_lossless_pcm
                        )
                        if isinstance(analysis, dict):
                            chromaprint = analysis.get("fingerprint") or None
                            if duration_ms <= 0 and analysis.get("duration_seconds"):
                                duration_ms = round(float(analysis["duration_seconds"]) * 1000)
                            audio_analysis = {
                                "is_fake_lossless": bool(analysis.get("is_fake_lossless")),
                                "estimated_cutoff_hz": float(analysis.get("estimated_cutoff_hz") or 0.0),
                                "high_freq_drop_db": float(analysis.get("high_freq_drop_db") or 0.0),
                                "has_interior_silence_dropout": bool(analysis.get("has_interior_silence_dropout")),
                                "max_interior_silence_ms": int(analysis.get("max_interior_silence_ms") or 0),
                                "decode_error_count": int(analysis.get("decode_error_count") or 0),
                                "is_corrupt": bool(analysis.get("is_corrupt")),
                                "active_duration_ms": int(analysis.get("active_duration_ms") or 0),
                                "pcm_hash": analysis.get("pcm_hash"),
                            }
                    except ValueError as decode_err:
                        logger.warning(
                            "%s Single-pass PCM decode failed for %s: %s",
                            log_prefix,
                            file_path.name,
                            decode_err,
                        )
                        try:
                            fp_fallback, fp_dur = FingerprintGenerator.generate_with_duration(str(file_path))
                            if fp_fallback:
                                chromaprint = fp_fallback
                                if fp_dur and (duration_ms <= 0):
                                    duration_ms = round(float(fp_dur) * 1000)
                        except Exception:
                            pass
                        if not chromaprint:
                            audio_analysis = {
                                "is_corrupt": True,
                                "decode_error_count": 1,
                                "is_fake_lossless": False,
                                "has_interior_silence_dropout": False,
                                "error": str(decode_err),
                            }
                else:
                    res_fp = echosync_core.fingerprint_and_hash_audio(str(file_path), False)
                    if isinstance(res_fp, tuple) and len(res_fp) >= 2:
                        chromaprint = res_fp[0]
                        if duration_ms <= 0 and res_fp[1]:
                            duration_ms = round(float(res_fp[1]) * 1000)
                    elif isinstance(res_fp, str):
                        chromaprint = res_fp
            except Exception:
                try:
                    chromaprint, fp_dur = FingerprintGenerator.generate_with_duration(str(file_path))
                    if fp_dur and (duration_ms <= 0):
                        duration_ms = round(float(fp_dur) * 1000)
                except Exception as fp_err:
                    logger.warning(
                        "%s Fingerprint generation failed for %s: %s",
                        log_prefix,
                        file_path.name,
                        fp_err,
                    )
                    chromaprint = None

    from dataclasses import replace

    track = _tags_to_echosync_track(file_path, raw_tags, duration_ms=duration_ms, chromaprint=chromaprint)
    extra_meta = dict(track.extra_metadata or {})
    if audio_analysis is not None:
        extra_meta["audio_analysis"] = audio_analysis
    if track.media:
        updated_media = [replace(track.media[0], channels=channels), *track.media[1:]]
        track = replace(track, media=updated_media, extra_metadata=extra_meta)
    else:
        track = replace(
            track,
            media=[EchosyncMedia(file_path=str(file_path), channels=channels)],
            extra_metadata=extra_meta,
        )
    return track
