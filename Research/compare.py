# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "numpy==1.26.4", "opencv-contrib-python==4.11.0.86", "mediapipe==0.10.21",
#   "onnxruntime==1.23.2", "faster-whisper==1.2.1", "ctranslate2==4.9.4",
# ]
# ///
"""Compare English audio-only and visually reranked dictation on a local movie."""
import argparse
from pathlib import Path
import subprocess
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from MouthKey import Model, Take, DEFAULT, FILES


def compare(args):
    if not args.video.is_file():
        raise ValueError("Choose a local movie.")
    if not (0.5 <= args.seconds <= 18 and args.start >= 0):
        raise ValueError("Choose 0.5 to 18 seconds and a nonnegative start time.")
    if not all((args.model/name).exists() for name in FILES):
        raise ValueError("Install the camera model in MouthKey first, or use --model.")

    import mediapipe as mp
    import numpy as np
    from faster_whisper import WhisperModel
    from fusion import ctc_text, normalize, greedy

    if __name__ == "__main__":
        import cv2
        cv2.setNumThreads(1)

    cmd = ["ffmpeg","-nostdin","-v","error","-threads","2","-ss",str(args.start),"-i",
           str(args.video.resolve()),"-t",str(args.seconds)]
    pcm=subprocess.check_output(cmd+["-map","0:a:0","-ac","1","-ar","16000","-f","s16le","-"])
    audio=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
    if len(audio)<8000 or np.max(np.abs(audio))<1e-5:
        raise ValueError("No usable audio in that interval.")
    primary=WhisperModel(args.small,device="cpu",compute_type="int8",cpu_threads=2)

    def transcribe(engine,beam):
        segments,_=engine.transcribe(audio,language="en",temperature=0.,beam_size=beam,
                                     condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()

    original=transcribe(primary,5)
    result={"microphone":original,"combined":original,"status":"Audio retained"}
    if not normalize(original):
        return {**result,"status":"Audio was blank. No change."}
    # Use the same segment on both tracks. Restrict this demo to stable frontal video.
    take=Take()
    try:
        with mp.solutions.face_mesh.FaceMesh(max_num_faces=2) as mesh:
            with subprocess.Popen(cmd+["-map","0:v:0","-vf","fps=25,scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2",
                    "-pix_fmt","bgr24","-f","rawvideo","-"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
                try:
                    count=0
                    while True:
                        frame=proc.stdout.read(360*640*3)
                        if not frame:break
                        img=np.frombuffer(frame,dtype=np.uint8).reshape(360,640,3)
                        if not take.add(img,count/25,mesh):
                            raise ValueError("Face lost.")
                        count+=1
                    if proc.wait()!=0:raise ValueError("Cannot decode video.")
                finally:
                    if proc.poll() is None:proc.terminate()
        if len(take.crops)<12 or abs(len(take.crops)*640-len(audio))>1280:
            raise ValueError("Video and audio duration mismatch.")
    except ValueError as exc:
        return {**result,"status":str(exc)+" Audio retained."}
    secondary=WhisperModel(args.base,device="cpu",compute_type="int8",cpu_threads=2)
    choices=[transcribe(secondary,5),original,transcribe(secondary,1)]
    reader=Model(args.model)
    pixels=(np.stack(take.crops).astype(np.float32)/255-.421)/.165
    logp,=reader.session.run(["log_probs"],{"video":pixels[None,None]})
    vocab={s:i for i,s in enumerate(reader.tokens) if 1<i<len(reader.tokens)-1}
    vocab["max"]=max(map(len,vocab))
    texts=[normalize(s) for s in choices]
    by_text={s:ctc_text(logp,vocab,s)/len(logp) for s in set(texts)}
    scores=[by_text[s] for s in texts]
    winner=max([1,0,2],key=lambda j:scores[j])
    result["lip_only"]=greedy(logp,reader.tokens)
    if scores[winner]-scores[1]>.10 and texts[winner]:
        result.update(combined=choices[winner],status="Visual model preferred an alternate transcript")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("--model",type=Path,default=DEFAULT)
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--seconds",type=float,default=8)
    p.add_argument("--small",default="small.en")
    p.add_argument("--base",default="base.en")
    try:
        print(json.dumps(compare(p.parse_args()),indent=2))
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        p.error(str(exc))
