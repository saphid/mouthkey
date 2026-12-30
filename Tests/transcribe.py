"""Exercise the live finish path without a camera or model."""
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import MouthKey as app


class Frame(int):
    """Keep the frame ID for draft assertions and provide grayscale pixels."""
    def tobytes(self):
        return bytes([self]) * (88 * 88)


class FinishTest(unittest.TestCase):
    def finish(self, frames, predict, discard=False):
        stop, cancel = threading.Event(), threading.Event()
        cv2 = MagicMock()
        source = cv2.VideoCapture.return_value
        images = map(Frame, range(frames))
        self.previews = []

        def read():
            image = next(images, None)
            if image is None:
                (cancel if discard else stop).set()
            return True, image

        def add(image, stamp, mesh):
            if image is None:
                return False
            take.crops.append(image)
            return True

        source.read.side_effect = read
        take = Mock(crops=[], add=add)
        with (
            patch.dict(sys.modules, cv2=cv2, mediapipe=MagicMock()),
            patch.object(app, "Take", return_value=take),
        ):
            def emit(kind, value):
                if kind == "preview":
                    self.previews.append(value)
            return app.transcribe(Mock(read=predict), 0, stop, cancel, emit)

    def test_preview_payloads(self):
        self.finish(16, Mock(return_value="Final"))
        self.assertEqual(self.previews, [
            b"P5\n88 88\n255\n" + bytes([i]) * 7744 for i in (0, 4, 9, 14)
        ])

    def test_same_crops(self):
        predict = Mock(return_value="Draft")
        self.assertEqual(self.finish(30, predict), "Draft")
        predict.assert_called_once_with(list(range(30)))

    def test_more_crops(self):
        predict = Mock(side_effect=lambda crops: str(len(crops)))
        self.assertEqual(self.finish(31, predict), "31")

    def test_failed_draft_retries_on_finish(self):
        predict = Mock(side_effect=[RuntimeError(), "Final"])
        self.assertEqual(self.finish(30, predict), "Final")

    def test_discard(self):
        predict = Mock(return_value="Draft")
        self.assertEqual(self.finish(30, predict, discard=True), "")
        predict.assert_called_once()


if __name__ == "__main__":
    # Include the headless desktop checks in the existing CI entry point.
    from window_polling import PollingTest
    unittest.main()
