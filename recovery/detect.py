"""Ransomware-like mass change detection over a stream of object events."""
from __future__ import annotations

from collections import deque


class MassChangeDetector:
    def __init__(self, window_s: int = 60, modify_threshold: int = 500, delete_threshold: int = 100):
        self.window, self.mt, self.dt = window_s, modify_threshold, delete_threshold
        self.events = deque()

    def add(self, ts: float, kind: str) -> list[str]:
        self.events.append((ts, kind))
        while self.events and ts - self.events[0][0] > self.window:
            self.events.popleft()
        mods = sum(1 for _, k in self.events if k in ("put", "overwrite"))
        dels = sum(1 for _, k in self.events if k == "delete")
        alerts = []
        if mods > self.mt:
            alerts.append("mass-modification")
        if dels > self.dt:
            alerts.append("mass-deletion")
        return alerts
