import unittest

from igma.core.gesture_classifier import Gesture, SwipeDetector, classify
from tests.fixtures import make_hand


class TestClassifier(unittest.TestCase):
    def test_index_point(self):
        self.assertEqual(classify(make_hand(index=True)).gesture, Gesture.INDEX_POINT)

    def test_open_palm_vs_four_finger(self):
        all_up = dict(index=True, middle=True, ring=True, pinky=True)
        self.assertEqual(classify(make_hand(**all_up, thumb=True)).gesture, Gesture.OPEN_PALM)
        self.assertEqual(classify(make_hand(**all_up)).gesture, Gesture.FOUR_FINGER)

    def test_two_and_three_finger(self):
        self.assertEqual(classify(make_hand(index=True, middle=True)).gesture,
                         Gesture.TWO_FINGER)
        self.assertEqual(
            classify(make_hand(index=True, middle=True, ring=True)).gesture,
            Gesture.THREE_FINGER)

    def test_fist_and_thumbs_up(self):
        self.assertEqual(classify(make_hand()).gesture, Gesture.FIST)
        self.assertEqual(classify(make_hand(thumbs_up=True)).gesture, Gesture.THUMBS_UP)

    def test_pinch(self):
        result = classify(make_hand(pinch=True))
        self.assertEqual(result.gesture, Gesture.PINCH)
        self.assertGreater(result.confidence, 0.5)
        self.assertLess(result.pinch_ratio, 0.35)

    def test_missing_landmarks(self):
        self.assertEqual(classify(None).gesture, Gesture.NONE)
        self.assertEqual(classify([(0, 0, 0)] * 5).gesture, Gesture.NONE)

    def test_confidence_range(self):
        for kwargs in (dict(index=True), dict(), dict(pinch=True)):
            result = classify(make_hand(**kwargs))
            self.assertTrue(0.0 <= result.confidence <= 1.0)


class TestSwipe(unittest.TestCase):
    def test_swipe_right_and_cooldown(self):
        detector = SwipeDetector()
        self.assertIsNone(detector.update(0.2, 0.5, 0.0))
        self.assertIsNone(detector.update(0.3, 0.5, 0.1))
        self.assertEqual(detector.update(0.45, 0.5, 0.2), Gesture.SWIPE_RIGHT)
        # Cooldown suppresses an immediate second swipe.
        detector.update(0.2, 0.5, 0.3)
        detector.update(0.3, 0.5, 0.4)
        self.assertIsNone(detector.update(0.45, 0.5, 0.5))

    def test_swipe_up(self):
        detector = SwipeDetector()
        detector.update(0.5, 0.7, 0.0)
        detector.update(0.5, 0.55, 0.1)
        self.assertEqual(detector.update(0.5, 0.4, 0.2), Gesture.SWIPE_UP)

    def test_diagonal_rejected(self):
        detector = SwipeDetector()
        detector.update(0.2, 0.7, 0.0)
        detector.update(0.32, 0.58, 0.1)
        self.assertIsNone(detector.update(0.44, 0.46, 0.2))

    def test_slow_drift_rejected(self):
        detector = SwipeDetector()
        for i in range(10):
            self.assertIsNone(detector.update(0.2 + i * 0.01, 0.5, i * 0.2))


if __name__ == "__main__":
    unittest.main()
