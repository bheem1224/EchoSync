"""Tests for v2.5.1 TelemetrySampler, sdk.telemetry.emit(), and unified SSE stream."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest


def test_telemetry_sampler_caches_and_stops_cleanly():
    from core.task_manager.telemetry_sampler import TelemetrySampler

    sampler = TelemetrySampler(interval_seconds=0.5)
    try:
        snap = sampler.sample_once()
        assert "system_stats" in snap
        assert "memory" in snap["system_stats"]
        assert "cpu" in snap["system_stats"]
        assert "system_health" in snap
        assert "system" in snap["system_health"]
        assert "queue_summary" in snap
        assert "task_queue_update" in snap

        stats = sampler.get_stats()
        assert "memory" in stats and "cpu" in stats
    finally:
        sampler.stop(timeout=1.0)


def test_sdk_telemetry_emit_publishes_and_validates(monkeypatch):
    from core.nexus_framework.plugin_loader import generate_plugin_id
    from core.nexus_framework.sdk.facades import _TelemetrySDKFacade

    captured = []
    monkeypatch.setattr(
        "core.event_bus.event_bus.publish_lightweight",
        lambda payload: captured.append(payload),
    )

    facade = _TelemetrySDKFacade("EchoSync.spotify")
    expected_id = generate_plugin_id("EchoSync.spotify") & 0xFFFFFFFF
    assert facade.plugin_id == expected_id

    env = facade.emit("card_update", {"active": 3})
    assert env["event"] == "PLUGIN_TELEMETRY"
    assert env["plugin_id"] == expected_id
    assert env["telemetry_event"] == "card_update"
    assert env["payload"] == {"active": 3}
    assert len(captured) == 1

    with pytest.raises(ValueError):
        facade.emit("", {"a": 1})

    with pytest.raises(TypeError):
        facade.emit("bad_type", ["not", "a", "dict"])  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        facade.emit("too_large", {"blob": "x" * (40 * 1024)})


@pytest.mark.asyncio
async def test_telemetry_stream_emits_unified_and_plugin_events(monkeypatch):
    from core.event_bus import event_bus
    from core.nexus_framework.sdk.facades import _TelemetrySDKFacade
    from core.task_manager.telemetry_sampler import get_telemetry_sampler
    from web.routes.telemetry import telemetry_stream

    # Prime snapshot so test doesn't wait on background loop
    sampler = get_telemetry_sampler()
    sampler.sample_once()

    req = AsyncMock()
    req.is_disconnected.side_effect = [False, False, False, True]
    response = await telemetry_stream(req)

    events = []
    try:
        async for item in response.body_iterator:
            events.append((item.get("event"), json.loads(item.get("data", "{}"))))
            if len(events) == 4:
                # Emit plugin telemetry while stream is waiting on the 2s window
                _TelemetrySDKFacade("EchoSync.slskd").emit("queue_tick", {"queued": 2})
            if any(ev == "plugin_telemetry" for ev, _ in events):
                break
            if len(events) >= 6:
                break
    finally:
        sampler.stop(timeout=1.0)
        event_bus.stop(timeout=2.0)

    event_names = [ev for ev, _ in events]
    assert "system_stats" in event_names
    assert "system_health" in event_names
    assert "queue_summary" in event_names
    assert "task_queue_update" in event_names
    assert "plugin_telemetry" in event_names

    plugin_payload = next(data for ev, data in events if ev == "plugin_telemetry")
    assert plugin_payload["telemetry_event"] == "queue_tick"
    assert plugin_payload["payload"] == {"queued": 2}
    assert isinstance(plugin_payload["plugin_id"], int)
