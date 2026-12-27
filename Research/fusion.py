"""Compare the same ASR candidates with and without video. Run on local, consented clips."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import numpy as np

def normalize(text):
    return ' '.join(re.findall("[a-z0-9]+(?:'[a-z0-9]+)*", text.lower().replace('’', "'")))

def greedy(scores, pieces):
    ids = scores.argmax(axis=1)
    return normalize(''.join(pieces[i] for t, i in enumerate(ids)
        if i not in (0, 1, len(pieces)-1) and (not t or ids[t-1] != i)).replace('▁', ' '))

def ctc_text(logp, vocab, text):
    """Sum CTC paths across *all* valid segmentations of the requested string.

    b[j] ends with blank at character j. a[e] ends with the nonblank
    piece on edge e spanning characters [start[e], end[e]). Adjacent
    equal pieces require an intervening blank. Scale at each frame.
    """
    s = ('▁' + text.replace(' ', '▁').upper()) if text else ''
    n = len(s)
    edges = {(i, j): vocab[s[i:j]] for i in range(n)
             for j in range(i+1, min(n, i+vocab['max'])+1) if s[i:j] in vocab}
    if not n:
        return float(logp[:, 0].sum())
    if not edges:
        return -1e6
    starts, ends = np.array(list(edges)).T
    tokens = list(edges.values())
    lookup = {key:k for k,key in enumerate(edges)}
    same = [(e,lookup[(2*i-j,i)]) for e,(i,j) in enumerate(edges)
            if (2*i-j,i) in edges and edges[2*i-j,i]==edges[i,j]]
    adjacent = np.array(same).T if same else None
    if same:
        # Precompute the other token edges that may enter each repeated piece.
        other = [(k,j) for k,(e,f) in enumerate(same)
                 for j in np.flatnonzero(ends==starts[e]) if j!=f]
        left,idx = np.array(other,dtype=int).reshape(-1,2).T
    a = np.zeros(len(tokens))
    b = np.zeros(n+1)
    b[0] = 1.
    total = 0.
    for prob in np.exp(logp[:,[0]+tokens].astype(np.float64)):
        mass = b + np.bincount(ends, weights=a, minlength=n+1)
        incoming = mass[starts]
        if adjacent is not None:
            x,y = adjacent
            incoming[x] = b[starts[x]] + np.bincount(
                left, weights=a[idx], minlength=len(x))
        b = mass * prob[0]
        a = (incoming + a) * prob[1:]
        scale = max(b.max(),a.max())
        if scale <= 0:
            return -1e6
        b /= scale
        a /= scale
        total += np.log(scale)
    return float(total + np.log(max(1e-300,b[-1] + a[ends==n].sum())))

def run(args):
    records = [json.loads(x) for x in args.manifest.read_text().splitlines()]
    done = set()
    if args.output.exists():
        done = {json.loads(l)['id'] for l in args.output.read_text().splitlines()}

    def pending(i, r):
        return args.start <= i < args.stop and r['id'] not in done

    if not any(pending(i,r) for i,r in enumerate(records)):
        with args.output.open('a'):
            return

    from faster_whisper import WhisperModel
    import onnxruntime as ort
    model = WhisperModel(args.asr,device='cpu',compute_type='int8',cpu_threads=2)
    alt = WhisperModel(args.alt,device='cpu',compute_type='int8',cpu_threads=2)
    pieces = json.loads((args.visual/'tokens.json').read_text())
    vocab = {s:i for i,s in enumerate(pieces) if 1<i<len(pieces)-1}
    vocab['max'] = max(map(len,vocab))
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    opt.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(args.visual/'lipread_ctc.int8.onnx'),opt,providers=['CPUExecutionProvider'])
    def see(video):
        assert video.shape[1:] == (96,96)
        video = video[:,4:92,4:92].astype('float32')
        return sess.run(['log_probs'],{'video':((video/255.-.421)/.165)[None,None]})[0]
    with args.output.open('a') as f:
        # The first clip wraps to the last in its split. Skipped rows still count.
        last_by_split = {r['split']: r for r in records}
        prev = None
        for i,r in enumerate(records):
            control = last_by_split[r['split']]
            last_by_split[r['split']] = r
            if not pending(i,r):
                prev=None
                continue
            with np.load(args.manifest.parent / r['file']) as clip:
                current = see(clip['video'])
                if prev is None or records[i-1]['split']!=r['split']:
                    with np.load(args.manifest.parent / control['file']) as other:
                        prev = see(other['video'])
                clean = clip['audio']
            # Length-match the wrong video to keep the speech rate control simple.
            wrong = prev[np.linspace(0,len(prev)-1,len(current)).round().astype(int)]
            prev = current
            assert clean.dtype == np.int16
            clean = clean.astype('float32')/32768
            assert abs(len(clean)-len(current)*640)<=640
            seed = int(hashlib.sha256(r['id'].encode()).hexdigest()[:8],16)
            noise = np.random.default_rng(seed).standard_normal(len(clean)).astype('float32')
            noisy = clean + noise*(np.linalg.norm(clean)/np.linalg.norm(noise))
            row = dict(id=r['id'],speaker=r['speaker'],split=r['split'],ref=normalize(r['ref']),
                       visual=greedy(current,pieces))
            scores = {}
            for mode,audio in [('clean',clean),('noise',noisy)]:
                audio=audio/max(1.,float(np.abs(audio).max()))
                choices = []
                for engine,beam in [(model,5),(alt,5),(model,1)]:
                    segments,_=engine.transcribe(audio,language='en',temperature=0.,
                        beam_size=beam, condition_on_previous_text=False)
                    text = normalize(' '.join(q.text for q in segments))
                    if text not in scores:
                        scores[text] = dict(text=text,video=ctc_text(current,vocab,text)/len(current),
                                            wrong=ctc_text(wrong,vocab,text)/len(current))
                    choices.append(scores[text])
                row[mode] = choices
            print(json.dumps(row),file=f,flush=True)
            if i%10==0:print(i+1,len(records),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('manifest',type=Path)
    p.add_argument('visual',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--asr',default='base.en')
    p.add_argument('--alt',default='small.en')
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--stop',type=int,default=10**9)
    run(p.parse_args())
