"""Exhaustive toy checks for the candidate scoring math."""
import itertools
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
from fusion import ctc_text, greedy, normalize, run

rng=np.random.default_rng(77)
pieces=['<blank>','<unk>','▁','A','AA','▁A','▁AA','<eos>']
vocab={c:i for i,c in enumerate(pieces) if 1<i<len(pieces)-1}
vocab['max']=3
for n in range(1,6):
    p=rng.dirichlet(np.ones(len(pieces)),size=n)
    totals={}
    for ids in itertools.product(range(len(pieces)),repeat=n):
        seq=''.join(pieces[k] for j,k in enumerate(ids) if k and (j==0 or ids[j-1]!=k))
        totals[seq]=totals.get(seq,0)+np.prod(p[range(n),ids])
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
