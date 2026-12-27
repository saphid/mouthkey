"""Synthetic model and media boundaries for run.py. Never open a real clip."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np

TOKENS = ["<blank>", "<unk>", "▁A", "▁B", "▁C", "<eos>"]
# Strong visual evidence for B, so the successful comparison must change A to B.
SCORES = np.log(np.tile([.01, .01, .01, .95, .01, .01], (13, 1)))


class ResearchTasks(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        (self.folder / "tokens.json").write_text(json.dumps(TOKENS))
        (self.folder / "lipread_ctc.int8.onnx").touch()
        self.primary = "A!"
        self.decodes = []

        def load(name, **options):
            def transcribe(audio, beam_size, **options):
                self.decodes.append((name, beam_size))
                text = self.primary if name == "small" else ("B." if beam_size == 5 else "C")
                return [Obj(text=text)], None
            return Obj(transcribe=transcribe)

        self.whisper = Mock(side_effect=load)
        session = Obj(run=lambda *args: [SCORES])
        self.visual = Mock(return_value=session)
        self.reader = Mock(return_value=Obj(tokens=TOKENS, session=session))
        self.enterContext(patch.dict(sys.modules, {
            "faster_whisper": Obj(WhisperModel=self.whisper),
            "onnxruntime": Obj(SessionOptions=Obj, InferenceSession=self.visual),
            "mediapipe": MagicMock(),
            "cv2": Obj(),
        }))

    def movie(self, frames=13, face=True):
        self.enterContext(patch.object(sys, "path", sys.path.copy()))
        import compare

        movie = self.folder / "clip.mp4"
        movie.touch()
        media = MagicMock()
        media.check_output.return_value = np.ones(8320, dtype="<i2").tobytes()
        process = media.Popen.return_value.__enter__.return_value
        process.stdout.read.side_effect = [bytes(360 * 640 * 3)] * frames + [b""]
        process.wait.return_value = 0
        take = Obj(crops=[])

        def add(*args):
            take.crops.append(np.zeros((88, 88), dtype=np.uint8))
            return face

        take.add = add
        args = Obj(video=movie, model=self.folder, start=0, seconds=.52, small="small", base="base")
        with (
            patch.object(compare, "subprocess", media),
            patch.object(compare, "Model", self.reader),
            patch.object(compare, "Take", return_value=take),
        ):
            return compare.compare(args)

    def fallback(self, status, **kwargs):
        expected = dict(microphone=self.primary, combined=self.primary, status=status)
        self.assertEqual(self.movie(**kwargs), expected)
        self.assertEqual(self.decodes, [("small", 5)])
        self.assertEqual(self.whisper.call_count, 1)
        self.reader.assert_not_called()

    def test_blank(self):
        self.primary = "..."
        self.fallback("Audio was blank. No change.")

    def test_face_lost(self):
        self.fallback("Face lost. Audio retained.", face=False)

    def test_duration(self):
        self.fallback("Video and audio duration mismatch. Audio retained.", frames=16)

    def test_usable_video(self):
        self.assertEqual(self.movie(), dict(microphone="A!", combined="B.", lip_only="b",
                                            status="Visual model preferred an alternate transcript"))
        self.assertCountEqual(self.decodes, [("small", 5), ("base", 5), ("base", 1)])
        self.assertEqual(self.whisper.call_count, 2)
        self.reader.assert_called_once()

    def resume(self, start, stop, previous, splits=("dev", "dev", "dev")):
        from fusion import run

        manifest = self.folder / "clips.jsonl"
        output = self.folder / "run.jsonl"
        rows = [dict(id=i, file=f"{i}.npz", ref="B", speaker=i, split=split)
                for i, split in zip("abcde", splits)]
        manifest.write_text("".join(json.dumps(row) + "\n" for row in rows))
        if previous:
            output.write_bytes(previous)
        run(Obj(manifest=manifest, output=output, start=start, stop=stop,
                visual=self.folder, asr="base", alt="small"))
        return output.read_bytes()

    def test_completed_subrange(self):
        previous = b'{"id":"b"}\n'
        self.assertEqual(self.resume(1, 2, previous), previous)
        self.assertEqual((self.whisper.call_count, self.visual.call_count), (0, 0))

    def test_empty_range(self):
        self.assertEqual(self.resume(1, 1, b""), b"")
        self.assertEqual((self.whisper.call_count, self.visual.call_count), (0, 0))

    def clips(self, labels):
        # Identify each synthetic clip by duration and give its video a clear winner.
        scores = {}
        for frames, (name, label) in enumerate(zip("abcde", labels), start=13):
            np.savez(self.folder / f"{name}.npz", audio=np.ones(frames * 640, dtype=np.int16),
                     video=np.zeros((frames, 96, 96), dtype=np.uint8))
            probabilities = np.full((frames, len(TOKENS)), .01)
            probabilities[:, TOKENS.index("▁" + label.upper())] = .95
            scores[frames] = np.log(probabilities)

        self.visual.return_value.run = lambda outputs, inputs: [scores[inputs["video"].shape[2]]]

    def check_video(self, row, matched, control):
        for mode in ("clean", "noise"):
            aligned = max(row[mode], key=lambda c: c["video"])
            mismatched = max(row[mode], key=lambda c: c["wrong"])
            self.assertEqual((aligned["text"], mismatched["text"]), (matched, control),
                             (row["id"], mode))
            # The synthetic peaks have equal strength once the lengths match.
            self.assertAlmostEqual(aligned["video"], mismatched["wrong"])

    def test_interleaved_slice(self):
        self.clips("abcab")
        result = self.resume(1, 5, b"", ("dev", "test", "dev", "test", "dev"))
        rows = [json.loads(line) for line in result.splitlines()]
        self.assertEqual([row["id"] for row in rows], ["b", "c", "d", "e"])
        self.check_video(rows[0], "b", "a")  # b wraps to d
        self.check_video(rows[1], "c", "a")  # c uses a, outside the slice
        self.check_video(rows[2], "a", "b")  # d uses b
        self.check_video(rows[3], "b", "c")  # e uses c

    def test_partial_resume(self):
        self.clips("abc")
        previous = b'{"id":"a"}\n'
        result = self.resume(0, 2, previous)
        self.assertTrue(result.startswith(previous))
        appended = result[len(previous):].splitlines()
        self.assertEqual(len(appended), 1)
        row = json.loads(appended[0])
        self.assertEqual(row["id"], "b")
        self.check_video(row, "b", "a")
        for mode in ("clean", "noise"):
            self.assertEqual([c["text"] for c in row[mode]], ["b", "a", "c"])
        self.assertEqual(self.whisper.call_count, 2)
        self.visual.assert_called_once()
        self.assertCountEqual(self.decodes, [("base", 5), ("small", 5), ("base", 1)] * 2)


if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd() / "Research"))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ResearchTasks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.testsRun - len(result.errors) - len(result.failures) - len(result.skipped)
    print(f"Score: {passed}/{result.testsRun}", file=sys.stderr)
    sys.exit(not result.testsRun or passed != result.testsRun)
