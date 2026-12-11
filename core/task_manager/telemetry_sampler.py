"""Asynchronous background telemetry sampler for system stats, health, and queue state."""

from __future__ import annotations

import copy
import os
import platform
import sys
import threading
import time
from datetime import UTC, datetime
from typing import Any

import psutil

from core.state import system_state
from core.task_manager.health_service import get_system_health
from core.task_manager.models import OwnerType, ProcessCategory
from core.task_manager.supervisor import supervisor
from core.tiered_logger import get_logger

logger = get_logger("core.telemetry_sampler")


class TelemetrySampler:
    """Caches system metrics, health checks, and queue summaries off a supervised loop."""

    def __init__(self, interval_seconds: float = 2.0) -> None:
        self._interval = max(0.5, float(interval_seconds))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._reg_id: str | None = None
        self._running = False
        self._process = psutil.Process(os.getpid())
        self._snapshot: dict[str, Any] | None = None

        # Prime non-blocking CPU percent baselines once
        try:
            psutil.cpu_percent(interval=None)
            self._process.cpu_percent(interval=None)
        except Exception:
            pass

    def start(self) -> None:
        """Start the supervised background sampling thread if not already running."""
        with self._lock:
            if self._running and self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._running = True
            self._thread, self._reg_id = supervisor.spawn_supervised_thread(
                target=self._sample_loop,
                name="TelemetrySampler",
                owner_id="core.telemetry_sampler",
                owner_type=OwnerType.CORE,
                category=ProcessCategory.CORE_SYSTEM,
                bound_to_general_pool=False,
            )

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the background sampling thread cleanly."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            thread = self._thread
            reg_id = self._reg_id
            self._thread = None
            self._reg_id = None

        if thread and thread.is_alive():
            thread.join(timeout=timeout)
        if reg_id:
            supervisor.unregister_process(reg_id)

    def _sample_loop(self) -> None:
        while self._running and not self._stop_event.is_set():
            if supervisor.is_current_task_cancelled():
                break
            try:
                self.sample_once()
            except Exception as exc:
                logger.debug("TelemetrySampler tick failed: %s", exc)

            # Cooperative sliced wait (Rule 9)
            deadline = time.monotonic() + self._interval
            while self._running and not self._stop_event.is_set():
                if supervisor.is_current_task_cancelled():
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._stop_event.wait(timeout=min(0.2, remaining))

    def sample_once(self) -> dict[str, Any]:
        """Collect a single non-blocking snapshot of stats, health, and queue state."""
        sys_mem = psutil.virtual_memory()
        sys_cpu = psutil.cpu_percent(interval=None)
        app_cpu = self._process.cpu_percent(interval=None)
        app_mem = self._process.memory_info().rss
        disk_stats = psutil.disk_usage(os.getcwd())._asdict()

        stats_payload = {
            "memory": {
                "total": sys_mem.total,
                "available": sys_mem.available,
                "percent": sys_mem.percent,
                "app_rss": app_mem,
            },
            "cpu": {
                "system": sys_cpu,
                "app": app_cpu,
            },
            "disk": disk_stats,
        }

        try:
            health_payload = get_system_health()
        except Exception as he:
            logger.debug("Failed to gather health for telemetry sampler: %s", he)
            health_payload = {"status": "unknown", "error": str(he)}

        uptime_seconds = int(max(0, time.time() - getattr(system_state, "start_time", time.time())))
        system_info = {
            "status": "online" if health_payload.get("status") != "error" else "degraded",
            "platform": sys.platform,
            "python_version": platform.python_version(),
            "uptime": uptime_seconds,
            "restart_pending": bool(getattr(system_state, "restart_pending", False)),
            "timestamp": datetime.now(UTC).isoformat(),
        }
        enriched_health = {**health_payload, "system": system_info}

        queue_state: dict[str, Any] = {
            "running_jobs": [],
            "pending_jobs": [],
            "blocked_jobs": [],
            "stats": {"total": 0, "running": 0, "pending": 0, "blocked": 0},
        }
        try:
            from core.task_manager.task_queue import job_queue

            queue_state = job_queue.get_queue_state()
        except Exception as qe:
            logger.debug("Failed to fetch job_queue state for telemetry sampler: %s", qe)

        queue_summary = {"active": 0, "queued": 0}
        try:
            from core.database.models.working import DownloadQueue, DownloadStatus
            from database.working_database import get_working_database

            w_db = get_working_database()
            with w_db.session_scope() as session:
                active_count = (
                    session.query(DownloadQueue)
                    .filter(
                        DownloadQueue.status.in_(
                            [
                                DownloadStatus.DOWNLOADING.value,
                                DownloadStatus.SEARCHING.value,
                                DownloadStatus.VERIFYING.value,
                                DownloadStatus.RETRYING.value,
                            ]
                        )
                    )
                    .count()
                )
                queued_count = (
                    session.query(DownloadQueue)
                    .filter(DownloadQueue.status == DownloadStatus.QUEUED.value)
                    .count()
                )
                queue_summary = {"active": active_count, "queued": queued_count}
        except Exception as qe:
            logger.debug("Failed to fetch queue summary for telemetry sampler: %s", qe)

        task_queue_update = {
            "running_jobs": queue_state.get("running_jobs", []),
            "pending_jobs": queue_state.get("pending_jobs", []),
            "blocked_jobs": queue_state.get("blocked_jobs", []),
            "stats": queue_state.get("stats", {"total": 0, "running": 0, "pending": 0, "blocked": 0}),
            "queue_summary": queue_summary,
        }

        snapshot = {
            "system_stats": stats_payload,
            "system_health": enriched_health,
            "queue_summary": queue_summary,
            "task_queue_update": task_queue_update,
        }
        with self._lock:
            self._snapshot = snapshot
        return copy.deepcopy(snapshot)

    def get_snapshot(self) -> dict[str, Any]:
        """Return the latest cached snapshot, lazily starting the background sampler."""
        if not self._running:
            self.start()
        with self._lock:
            snap = self._snapshot
        if snap is None:
            return self.sample_once()
        return copy.deepcopy(snap)

    def get_stats(self) -> dict[str, Any]:
        """Return cached system_stats payload for HTTP /api/v1/system/stats."""
        stats = self.get_snapshot()["system_stats"]
        return {"memory": stats["memory"], "cpu": stats["cpu"]}


_telemetry_sampler: TelemetrySampler | None = None
_sampler_init_lock = threading.Lock()


def get_telemetry_sampler() -> TelemetrySampler:
    """Return the process-wide TelemetrySampler singleton."""
    global _telemetry_sampler
    if _telemetry_sampler is None:
        with _sampler_init_lock:
            if _telemetry_sampler is None:
                _telemetry_sampler = TelemetrySampler()
    return _telemetry_sampler
