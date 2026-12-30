"""Exercise the live finish path without a camera or model."""
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import MouthKey as app


class FinishTest(unittest.TestCase):
    def finish(self, frames, predict, discard=False):
        stop, cancel = threading.Event(), threading.Event()
        cv2 = MagicMock()
        source = cv2.VideoCapture.return_value
        images = iter(range(frames))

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
            return app.transcribe(Mock(read=predict), 0, stop, cancel, lambda *_: None)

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
