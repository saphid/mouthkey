"""Test installation and retry without writing to a user's model directory."""
from pathlib import Path
import hashlib
import io
import tempfile
import threading
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import MouthKey as app

class Reply(io.BytesIO):
    @property
    def url(self):
        return "https://example.org/fixture"


class InstallTest(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder=Path(directory.name)
        testdata={"test.bin":hashlib.sha256(b"fixture").hexdigest()}
        keys=patch.object(app,"FILES",testdata)
        keys.start()
        self.addCleanup(keys.stop)

    def test_cancel(self):
        end=threading.Event()
        with patch("urllib.request.urlopen",return_value=Reply(b"fixture")):
            with self.assertRaises(app.DownloadCancelled):
                app.install(self.folder,lambda _:end.set(),end)
        self.assertFalse(list(self.folder.iterdir()))

    def test_hash(self):
        with patch("urllib.request.urlopen",return_value=Reply(b"bad")):
            with self.assertRaises(ValueError):app.install(self.folder,print)
        self.assertFalse(list(self.folder.iterdir()))

    def test_retry_and_reuse(self):
        cancel=threading.Event()
        with (
            patch.object(cancel,"wait",return_value=False) as wait,
            patch("urllib.request.urlopen",side_effect=[TimeoutError(),Reply(b"fixture")]) as urlopen,
        ):
            app.install(self.folder,print,cancel)
            wait.assert_called_once_with(1)
            self.assertEqual(urlopen.call_count,2)
            self.assertEqual((self.folder/"test.bin").read_bytes(),b"fixture")

        with patch("urllib.request.urlopen",return_value=Reply(b"fixture")) as urlopen:
            app.install(self.folder,print)
            urlopen.assert_not_called()
        self.assertTrue(app.valid(self.folder/"test.bin"))


if __name__=="__main__":
    unittest.main()
