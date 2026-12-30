import tempfile
import unittest
from pathlib import Path

from igma.analytics.analytics_storage import AnalyticsStorage
from igma.analytics.gesture_statistics import GestureStatistics
from igma.analytics.performance_monitor import PerformanceMonitor
from igma.core.event_manager import EventManager


class TestAnalytics(unittest.TestCase):
    def test_statistics_from_real_events_only(self):
        stats = GestureStatistics()
        self.assertIsNone(stats.summary()["acceptance_rate"])
        stats.record("pinch", True, 0.9)
        stats.record("pinch", True, 0.8)
        stats.record("fist", False, 0.4)
        stats.record_latency(10)
        stats.record_latency(20)
        summary = stats.summary()
        self.assertEqual(summary["total_recognised"], 2)
        self.assertAlmostEqual(summary["acceptance_rate"], 2 / 3)
        self.assertAlmostEqual(summary["average_latency_ms"], 15)
        self.assertEqual(summary["by_gesture"]["pinch"], 2)

    def test_sqlite_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = AnalyticsStorage(Path(tmp) / "analytics.db")
            storage.record_event("pinch", True, 0.9, "desktop")
            storage.record_event("pinch", True, 0.8, "desktop")
            storage.record_event("fist", False, 0.3, "desktop")
            self.assertEqual(storage.total_events(), 3)
            self.assertEqual(storage.counts_by_gesture(), {"pinch": 2})
            storage.close()

    def test_performance_fps(self):
        monitor = PerformanceMonitor()
        self.assertIsNone(monitor.fps)
        for i in range(31):
            monitor.record_frame(i / 30)
        self.assertAlmostEqual(monitor.fps, 30, delta=1)
        snapshot = monitor.snapshot()
        self.assertIn("memory_mb", snapshot)

    def test_event_manager_isolates_failures(self):
        events = EventManager()
        received = []
        events.subscribe("x", lambda e, p: received.append(p))
        events.subscribe("x", lambda e, p: (_ for _ in ()).throw(RuntimeError()))
        self.assertEqual(events.publish("x", 42), 1)
        self.assertEqual(received, [42])


if __name__ == "__main__":
    unittest.main()
