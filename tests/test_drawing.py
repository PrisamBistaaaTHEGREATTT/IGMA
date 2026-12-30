import tempfile
import unittest
from pathlib import Path

from igma.interactions.drawing_controller import DrawingController


class TestDrawing(unittest.TestCase):
    def draw_line(self, drawing):
        for i in range(6):
            drawing.draw_point(0.2 + i * 0.05, 0.5)
        drawing.end_stroke()

    def test_stroke_undo_redo_clear(self):
        drawing = DrawingController(200, 100)
        self.draw_line(drawing)
        self.assertEqual(len(drawing.strokes), 1)
        self.assertTrue(drawing.undo())
        self.assertEqual(len(drawing.strokes), 0)
        self.assertTrue(drawing.redo())
        self.assertEqual(len(drawing.strokes), 1)
        self.assertEqual(drawing.clear(), 1)
        self.assertFalse(drawing.undo())

    def test_pen_toggle_blocks_drawing(self):
        drawing = DrawingController(200, 100)
        self.assertFalse(drawing.toggle_pen())
        self.assertFalse(drawing.draw_point(0.5, 0.5))
        self.assertEqual(len(drawing.strokes), 0)

    def test_cycle_tool_reaches_eraser(self):
        drawing = DrawingController(200, 100)
        seen = [drawing.cycle_tool() for _ in range(7)]
        self.assertIn("eraser", seen)
        self.assertEqual(drawing.tool, "pen")  # wrapped around

    def test_brush_width_clamped(self):
        drawing = DrawingController(200, 100)
        self.assertEqual(drawing.set_brush_width(999), 40)
        self.assertEqual(drawing.set_brush_width(0), 1)

    def test_export_produces_file(self):
        drawing = DrawingController(120, 80)
        self.draw_line(drawing)
        with tempfile.TemporaryDirectory() as tmp:
            out = drawing.export(Path(tmp) / "art.png")
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 100)
            self.assertIn(out.suffix, (".png", ".ppm"))


if __name__ == "__main__":
    unittest.main()
