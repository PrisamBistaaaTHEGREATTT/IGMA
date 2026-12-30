"""SQLite persistence for analytics. Local only; never stores video."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path


class AnalyticsStorage:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS gesture_events ("
            "id INTEGER PRIMARY KEY, ts REAL, gesture TEXT, accepted INTEGER, "
            "confidence REAL, mode TEXT)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "id INTEGER PRIMARY KEY, started REAL, ended REAL, summary TEXT)"
        )
        self._conn.commit()

    def record_event(
        self, gesture: str, accepted: bool, confidence: float | None, mode: str,
        timestamp: float | None = None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO gesture_events (ts, gesture, accepted, confidence, mode) "
            "VALUES (?, ?, ?, ?, ?)",
            (time.time() if timestamp is None else timestamp, gesture,
             int(accepted), confidence, mode),
        )
        self._conn.commit()

    def counts_by_gesture(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT gesture, COUNT(*) FROM gesture_events WHERE accepted=1 GROUP BY gesture"
        ).fetchall()
        return {name: count for name, count in rows}

    def total_events(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM gesture_events").fetchone()[0])

    def close(self) -> None:
        self._conn.close()
