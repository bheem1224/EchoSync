import asyncio
import json
import time

from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

from core.event_bus import event_bus
from core.task_manager.telemetry_sampler import get_telemetry_sampler
from core.tiered_logger import get_logger

logger = get_logger("telemetry_route")

router = APIRouter(prefix="/api/v1/system/telemetry", tags=["Telemetry"])


@router.get("/stream")
async def telemetry_stream(request: Request):
    """
    Unified SSE telemetry multiplexer streaming:
    - system_stats: CPU, Memory, Disk (from background TelemetrySampler)
    - system_health: Health service summary, status, and runtime info
    - queue_summary: Download queue active vs queued counts
    - task_queue_update: JobQueue running/pending/blocked jobs & stats
    - plugin_telemetry: Real-time plugin events emitted via sdk.telemetry.emit()
    """

    async def event_generator():
        sampler = get_telemetry_sampler()
        loop = asyncio.get_running_loop()
        plugin_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=100)

        def _on_plugin_telemetry(payload: dict) -> None:
            if not isinstance(payload, dict):
                return
            event_frame = {
                "plugin_id": payload.get("plugin_id"),
                "plugin_name": payload.get("plugin_name"),
                "telemetry_event": payload.get("telemetry_event"),
                "payload": payload.get("payload", {}),
                "_origin": payload.get("_origin"),
                "_passport": payload.get("_passport"),
            }

            def _enqueue() -> None:
                if plugin_queue.full():
                    try:
                        plugin_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    plugin_queue.put_nowait(event_frame)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_enqueue)
            except RuntimeError:
                pass

        event_bus.subscribe("PLUGIN_TELEMETRY", _on_plugin_telemetry)
        try:
            while True:
                if await request.is_disconnected():
                    break

                try:
                    snap = sampler.get_snapshot()

                    yield {
                        "event": "system_stats",
                        "data": json.dumps(snap["system_stats"], default=str),
                    }
                    yield {
                        "event": "system_health",
                        "data": json.dumps(snap["system_health"], default=str),
                    }
                    yield {
                        "event": "queue_summary",
                        "data": json.dumps(snap["queue_summary"], default=str),
                    }
                    yield {
                        "event": "task_queue_update",
                        "data": json.dumps(snap["task_queue_update"], default=str),
                    }

                    # Drain any queued plugin telemetry events and wait up to 2.0s for new ones
                    deadline = time.monotonic() + 2.0
                    while True:
                        while not plugin_queue.empty():
                            p_evt = plugin_queue.get_nowait()
                            yield {
                                "event": "plugin_telemetry",
                                "data": json.dumps(p_evt, default=str),
                            }

                        if await request.is_disconnected():
                            return

                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        try:
                            p_evt = await asyncio.wait_for(plugin_queue.get(), timeout=remaining)
                            yield {
                                "event": "plugin_telemetry",
                                "data": json.dumps(p_evt, default=str),
                            }
                        except TimeoutError:
                            break
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in telemetry event generator: {e}")
                    await asyncio.sleep(2.0)
        finally:
            event_bus.unsubscribe("PLUGIN_TELEMETRY", _on_plugin_telemetry)

    return EventSourceResponse(event_generator(), ping=15)
