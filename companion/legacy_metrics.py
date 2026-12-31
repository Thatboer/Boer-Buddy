"""On-demand aggregate metrics fallback for an unavailable native core.

No background polling or private process data. A shared CPU delta is used
across request threads (psutil.cpu_percent's nonblocking API is per-thread).
Short CPU/RAM and disk refresh windows match the native monitor's cadence.
"""
from __future__ import annotations

import math
from pathlib import Path
import threading
import time

import psutil

CPU_INTERVAL = 0.12
CPU_MAX_SAMPLE_AGE = 5.0
RAM_INTERVAL = 0.2
DISK_INTERVAL = 3.0


def cpu_usage(previous, current):
    """Calculate aggregate utilization from two psutil cpu_times snapshots."""
    # Ignore counters that regress during OS sampling/resume. Linux guest
    # time is already included in user/nice; iowait is idle time.
    if previous._fields != current._fields:
        return None
    fields = {name: max(0.0, getattr(current, name) - getattr(previous, name))
              for name in current._fields}
    total = sum(fields.values()) - fields.get("guest", 0) - fields.get("guest_nice", 0)
    idle = fields.get("idle", 0) + fields.get("iowait", 0)
    if not math.isfinite(total) or total <= 0 or not math.isfinite(idle):
        return None
    return round(min(100.0, max(0.0, 100 * (total-idle)/total)), 1)


class LegacyMetrics:
    def __init__(self):
        self._lock = threading.Lock()
        self._cpu_times = psutil.cpu_times()
        self._cpu_at = time.monotonic()
        self._cpu = None
        self._memory = self._disk = None
        self._memory_at = self._disk_at = 0.0

    def sample(self, missing):
        """Sample only metrics that the native backend did not supply."""
        with self._lock:
            out = {}
            if "cpu" in missing:
                now = time.monotonic()
                # Never describe a minutes-old cumulative average as current
                # utilization after the app resumes. Regular 1.5-second panel
                # polls still use the shared interval with no extra waits.
                if now - self._cpu_at > CPU_MAX_SAMPLE_AGE:
                    self._cpu_times = psutil.cpu_times()
                    self._cpu_at = time.monotonic()
                    self._cpu = None
                    now = self._cpu_at
                # The first reading (including after a long gap) needs a
                # genuine interval; subsequent requests do not each sleep.
                if self._cpu is None:
                    wait = CPU_INTERVAL - (now - self._cpu_at)
                    if wait > 0:
                        time.sleep(wait)
                    now = time.monotonic()
                if self._cpu is None or now - self._cpu_at >= CPU_INTERVAL:
                    current = psutil.cpu_times()
                    usage = cpu_usage(self._cpu_times, current)
                    self._cpu_times, self._cpu_at = current, now
                    if usage is not None:
                        self._cpu = round(usage)
                    elif self._cpu is None:
                        self._cpu = 0
                out["cpu"] = self._cpu
            if "memory" in missing:
                now = time.monotonic()
                if self._memory is None or now-self._memory_at >= RAM_INTERVAL:
                    self._memory = round(psutil.virtual_memory().percent)
                    self._memory_at = now
                out["memory"] = self._memory
            if "disk" in missing:
                now = time.monotonic()
                if self._disk is None or now-self._disk_at >= DISK_INTERVAL:
                    self._disk = round(psutil.disk_usage(str(Path.home())).percent)
                    self._disk_at = now
                out["disk"] = self._disk
            return out
