import unittest

from igma.interactions.mouse_controller import (
    CursorMapper,
    MouseController,
    PinchStateMachine,
)
from igma.interactions.scroll_controller import ScrollController
from tests.fixtures import FakeMouseBackend


class TestCursorMapper(unittest.TestCase):
    def test_centre_maps_to_centre(self):
        mapper = CursorMapper(smoothing=1.0, dead_zone_px=0)
        x, y = mapper.map(0.5, 0.5)
        self.assertAlmostEqual(x, 960, delta=2)
        self.assertAlmostEqual(y, 540, delta=2)

    def test_active_region_edges_clamp(self):
        mapper = CursorMapper(smoothing=1.0, dead_zone_px=0)
        self.assertEqual(mapper.map(0.0, 0.0), (0, 0))
        mapper.reset()
        self.assertEqual(mapper.map(1.0, 1.0), (1919, 1079))

    def test_dead_zone_suppresses_jitter(self):
        mapper = CursorMapper(smoothing=1.0, dead_zone_px=5)
        first = mapper.map(0.5, 0.5)
        self.assertEqual(mapper.map(0.501, 0.5), first)

    def test_smoothing_moves_partway(self):
        mapper = CursorMapper(smoothing=0.5, dead_zone_px=0)
        mapper.map(0.15, 0.5)
        x, _ = mapper.map(0.85, 0.5)
        self.assertTrue(400 < x < 1500)


class TestPinch(unittest.TestCase):
    def test_quick_pinch_is_click(self):
        machine = PinchStateMachine()
        self.assertIsNone(machine.update(True, (100, 100), 0.0))
        self.assertEqual(machine.update(False, (100, 100), 0.1), "click")

    def test_held_moved_pinch_is_drag(self):
        machine = PinchStateMachine()
        machine.update(True, (100, 100), 0.0)
        self.assertEqual(machine.update(True, (200, 100), 0.4), "drag_start")
        self.assertEqual(machine.update(False, (200, 100), 0.6), "drag_end")

    def test_controller_click_and_release(self):
        backend = FakeMouseBackend()
        mouse = MouseController(backend=backend)
        mouse.pinch_update(True, (10, 10), 0.0)
        mouse.pinch_update(False, (10, 10), 0.1)
        self.assertIn(("click", "left"), backend.events)
        mouse.pinch_update(True, (10, 10), 1.0)
        mouse.pinch_update(True, (100, 10), 1.4)
        mouse.release_drag()
        self.assertEqual(backend.events[-1], ("up", "left"))


class TestScroll(unittest.TestCase):
    def test_scroll_accumulates(self):
        backend = FakeMouseBackend()
        scroll = ScrollController(backend, gain=40)
        self.assertEqual(scroll.update(0.6), 0)
        steps = scroll.update(0.5)  # hand moved up -> scroll up
        self.assertGreater(steps, 0)
        self.assertIn(("scroll", steps), backend.events)


if __name__ == "__main__":
    unittest.main()
