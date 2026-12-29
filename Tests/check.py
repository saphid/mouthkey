"""Exhaustive toy checks for the candidate scoring math."""
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
from fusion import ctc_text, greedy, normalize, run


def path_totals(frames, pieces):
    totals = {}

    def visit(frame, previous, text, probability):
        if frame == len(frames):
            totals[text] = totals.get(text, 0) + probability
            return
        for token, weight in enumerate(frames[frame]):
            piece = pieces[token] if token != 0 and token != previous else ''
            visit(frame + 1, token, text + piece, probability * weight)

    visit(0, 0, '', 1.0)
    return totals


rng=np.random.default_rng(77)
pieces=['<blank>','<unk>','▁','A','AA','▁A','▁AA','<eos>']
vocab={c:i for i,c in enumerate(pieces) if 1<i<len(pieces)-1}
vocab['max']=3
for n in range(1,6):
    p=rng.dirichlet(np.ones(len(pieces)),size=n)
    totals = path_totals(p.tolist(), pieces)
    for s in ['','a','aa','aaa','a a','a aa','aa a']:
        canonical=('▁'+s.upper().replace(' ','▁')) if s else ''
        result=np.exp(ctc_text(np.log(p),vocab,s))
        assert abs(result-totals.get(canonical,0))<1e-10,(s,n,result,totals.get(canonical,0))
assert greedy(np.eye(8)[[5,5,0,5,7]],pieces)=='a a'
assert normalize("Hi, I’m HERE!")=="hi i'm here"
print('CTC enumeration and normalization passed')

with TemporaryDirectory() as directory:
    manifest=Path(directory)/'clips.jsonl'
    output=Path(directory)/'results.jsonl'
    manifest.write_text('{"id":"a"}\n{"id":"b"}\n{"id":"c"}\n')
    output.write_text('{"id":"b"}\n')
    run(SimpleNamespace(manifest=manifest,output=output,start=1,stop=2))
    assert output.read_text()=='{"id":"b"}\n'
print('Completed range resumed without models')

# Help and validation should work without any third-party packages.
script = Path(__file__).resolve().parents[1] / "Research" / "compare.py"
with TemporaryDirectory() as folder:
    video = Path(folder) / "clip.mp4"
    video.touch()
    for args, code, message in [
        (["--help"], 0, "Compare English audio-only"),
        ([Path(folder) / "missing"], 2, "Choose a local movie."),
        ([video, "--seconds", "0"], 2, "Choose 0.5 to 18 seconds"),
        ([video, "--start", "-1"], 2, "nonnegative start time"),
        ([video, "--model", folder], 2, "Install the camera model"),
    ]:
        result = subprocess.run(
            [sys.executable, "-ESB", script, *args], capture_output=True, text=True
        )
        assert result.returncode == code, (args, result.stderr)
        assert message in (result.stderr if code else result.stdout), args
print("Comparison CLI help and validation passed without site packages")
