# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "numpy==1.26.4",
#   "opencv-contrib-python==4.11.0.86",
#   "mediapipe==0.10.21",
#   "onnxruntime==1.23.2",
# ]
# ///
"""Local desktop reader. Run 'uv run MouthKey.py' with a desktop session."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser

import numpy as np
import cv2
import mediapipe as mp
import onnxruntime as ort

CARD = "https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx"
REVISION = "9359b251b8d9b8e2d63bada99013bb92eee3b087"
FILES = {
    "tokens.json": "97f0f20cfebadaf51f7cdb9e7a26835fa0fbd6a956701434e899a4f9934d979c",
    "lipread_ctc.int8.onnx": "da02d72ee472eb3d7d50f7dd309bfe81973acb4cac8bb770dd86aa97872f195b",
}
DEFAULT = Path.home() / ".mouthkey"
LEFT = [33, 133, 159, 145]
RIGHT = [362, 263, 386, 374]
LIPS = [61, 291, 13, 14, 0, 17]
LIMIT = 450


def valid(path):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == FILES[path.name]


def install(folder, status):
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        dest = folder / name
        if valid(dest):
            continue
        fd, tmp = tempfile.mkstemp(dir=folder)
        try:
            digest = hashlib.sha256()
            with os.fdopen(fd, "wb") as out, urllib.request.urlopen(
                f"{CARD}/resolve/{REVISION}/{name}", timeout=60
            ) as response:
                if not response.url.startswith("https://"):
                    raise ValueError("Insecure download.")
                while part := response.read(1024 * 1024):
                    out.write(part)
                    digest.update(part)
                    if out.tell() > 204_000_000:
                        raise ValueError("Unexpected model size.")
                    status(f"Downloading {name} · {out.tell()/1e6:.1f} MB")
            if digest.hexdigest() != FILES[name]:
                raise ValueError("Model verification failed. Retry the download.")
            os.replace(tmp, dest)
        finally:
            Path(tmp).unlink(missing_ok=True)


class Model:
    def __init__(self, folder):
        if not all(valid(folder / f) for f in FILES):
            raise ValueError("Model missing or damaged. Download it again.")
        self.tokens = json.loads((folder / "tokens.json").read_text(encoding="utf-8"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 2)
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(folder / "lipread_ctc.int8.onnx"),
                                           options, providers=["CPUExecutionProvider"])

    def read(self, crops):
        x = (np.stack(crops).astype(np.float32) / 255 - .421) / .165
        scores, = self.session.run(["log_probs"], {"video": x[None, None]})
        ids = scores.argmax(axis=-1)
        pieces = [self.tokens[i] for t, i in enumerate(ids)
                  if 1 < i < len(self.tokens) - 1 and (t == 0 or i != ids[t-1])]
        words = "".join(pieces).replace("▁", " ").lower().split()
        result = " ".join("I"+w[1:] if w=="i" or w.startswith("i'") else w for w in words)
        return result[:1].upper() + result[1:]


class Take:
    def __init__(self):
        self.start = self.last = self.transform = None
        self.crops = []

    def add(self, frame, stamp, mesh):
        h, w = frame.shape[:2]
        detections = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).multi_face_landmarks
        if self.last is not None and stamp-self.last > .50:
            raise ValueError("Lost the face or camera. Try again.")
        if not detections:
            return False
        if len(detections) != 1:
            raise ValueError("Keep one face in view. Take discarded.")
        pts = detections[0].landmark
        def center(group):
            return np.mean([(pts[i].x*w, pts[i].y*h) for i in group], axis=0)
        a,b = (center(RIGHT)-center(LEFT))/54.3
        if a*54.3 < 36:
            raise ValueError("Move closer to the camera.")
        x,y = center(LIPS)
        if not (0 < x < w and 0 < y < h):
            raise ValueError("Center your face.")
        geom = np.array([x,y,a,b])
        if self.transform is not None:
            geom += (self.transform-geom)*[.4,.4,.72,.72]
        self.transform = geom
        x,y,a,b = geom
        inv = np.float32([[a,-b,x-43.5*(a-b)],[b,a,y-43.5*(a+b)]])
        crop = cv2.warpAffine(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),inv,(88,88),
                              flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
        if self.start is None:
            self.start = stamp
        self.last = stamp
        end = min(LIMIT,round((stamp-self.start)*25)+1)
        self.crops.extend([crop]*max(0,end-len(self.crops)))
        return True


def transcribe(model, src, stop, cancel, emit, file=False):
    source = cv2.VideoCapture(src)
    try:
        if not source.isOpened():
            raise ValueError("Could not open the camera or video.")
        if not file:
            source.set(cv2.CAP_PROP_FRAME_WIDTH,640)
            source.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            source.set(cv2.CAP_PROP_FPS,30)
        take = Take()
        rate = source.get(cv2.CAP_PROP_FPS) or 25
        start = time.monotonic()
        frame_index = 0
        draft = None
        next_draft = 30
        with mp.solutions.face_mesh.FaceMesh(max_num_faces=2) as mesh, ThreadPoolExecutor(1) as pool:
            while not stop.is_set() and not cancel.is_set() and len(take.crops)<LIMIT:
                ok, img = source.read()
                if not ok:
                    if file:
                        break
                    raise ValueError("Camera disconnected.")
                stamp = frame_index/rate if file else time.monotonic()-start
                frame_index += 1
                if stamp > 8 and not take.crops:
                    raise ValueError("No face found. Try better lighting.")
                if not take.add(img,stamp,mesh):
                    emit("status","Center your face in the camera.")
                    continue
                n = len(take.crops)
                emit("status",f"Reading lips · {n/25:.1f} / 18 seconds")
                if draft and draft.done():
                    emit("draft",draft.result())
                    draft = None
                if n>=next_draft and not draft and not file:
                    draft = pool.submit(model.read,take.crops.copy())
                    next_draft = n+30
            source.release()
            emit("status","Finishing…")
        if cancel.is_set():
            return ""
        if len(take.crops)<12:
            raise ValueError("Too short. Try a full phrase.")
        return model.read(take.crops)
    finally:
        source.release()


def windows_key(emit):
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    if not user.RegisterHotKey(None,1,0x4005,0x20):  # no-repeat, Alt + Shift + Space
        emit("shortcut","Shortcut unavailable. Use the button.")
        return
    emit("shortcut","Alt + Shift + Space starts and stops in any app.")
    msg = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(msg),None,0,0)>0:
        if msg.message==0x0312 and msg.wParam==1:
            emit("toggle","")


def window(args):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("MouthKey")
    root.minsize(470,370)
    panel = ttk.Frame(root,padding=20)
    panel.pack(fill="both",expand=True)
    ttk.Label(panel,text="MouthKey",font=("TkDefaultFont",18,"bold")).pack(anchor="w")
    ttk.Label(panel,text="English  ·  Camera only  ·  On device").pack(anchor="w")
    hint = tk.StringVar(value="Use Start or press Ctrl + Return in this window.")
    ttk.Label(panel,textvariable=hint).pack(anchor="w",pady=8)
    transcript = tk.Text(panel,width=46,height=5,font=("TkDefaultFont",13),wrap="word",padx=10,pady=10)
    transcript.pack(fill="both",expand=True)
    status = tk.StringVar()
    ttk.Label(panel,textvariable=status,wraplength=450).pack(anchor="w",pady=10)
    controls = ttk.Frame(panel)
    controls.pack(fill="x")
    jobs = queue.Queue()
    emit = lambda kind,value: jobs.put((kind,value))
    stop,cancel = threading.Event(),threading.Event()
    model = None
    state = "setup"
    previous = ""

    def change(new):
        nonlocal state
        state = new
        primary.configure(text={"setup":"Accept terms and download","loading":"Loading…",
                                "ready":"Start","active":"Finish","wait":"Finishing…"}[new],
                          state="disabled" if new in ("loading","wait") else "normal")
        discard.configure(state="normal" if new in ("active","wait") else "disabled")
        copy_button.configure(state="normal" if new=="ready" else "disabled")
    def put(text):
        transcript.configure(state="normal")
        transcript.delete("1.0","end")
        transcript.insert("1.0",text)
        transcript.configure(state="normal" if state=="ready" else "disabled")
    def copy():
        text=transcript.get("1.0","end-1c").strip()
        if text:
            root.clipboard_clear()
            root.clipboard_append(text)
            status.set("Copied. Paste into your text field.")
    def task(load,download):
        try:
            if load:
                if download:
                    install(args.model,lambda t:emit("status",t))
                emit("model",Model(args.model))
            else:
                text=transcribe(model,args.camera,stop,cancel,emit)
                emit("result",text)
        except Exception as exc:
            emit("error",str(exc))
    def toggle(event=None):
        nonlocal previous
        if state=="active":
            stop.set()
            change("wait")
        elif state in ("setup","ready"):
            if state=="setup" and event is not None:
                return "break"
            load=state=="setup"
            previous=transcript.get("1.0","end-1c")
            change("loading" if load else "active")
            stop.clear()
            cancel.clear()
            if not load:
                put("")
            status.set("Preparing model…" if load else "Camera starting…")
            threading.Thread(target=task,args=(load,load),daemon=True).start()
        return "break"
    def abort(event=None):
        if state in ("active","wait"):
            cancel.set()
            stop.set()
            change("wait")
    def handle():
        nonlocal model
        while not jobs.empty():
            kind,value=jobs.get()
            if kind=="shortcut":
                hint.set(value)
            elif kind=="toggle":
                if state in ("ready","active"):
                    toggle()
            elif kind=="model":
                model=value
                change("ready")
                put("")
                status.set("Ready. Start a take, then mouth a short phrase.")
            elif kind=="result":
                change("ready")
                if cancel.is_set() or not value:
                    put(previous)
                    status.set("Cancelled." if cancel.is_set() else "No words detected.")
                else:
                    put(value)
                    if auto.get():
                        copy()
                    else:
                        status.set("Review the text, then copy it.")
            elif kind=="error":
                change("ready" if model else "setup")
                put(previous)
                status.set(value)
            elif kind=="draft":
                put(value)
            else:
                status.set(value)
        root.after(50,handle)
    primary=ttk.Button(controls,command=toggle)
    primary.pack(side="left")
    discard=ttk.Button(controls,text="Cancel",command=abort)
    discard.pack(side="left",padx=6)
    copy_button=ttk.Button(controls,text="Copy",command=copy)
    copy_button.pack(side="right")
    auto=tk.BooleanVar(value=False)
    ttk.Checkbutton(panel,variable=auto,text="Copy automatically after each take").pack(anchor="w",pady=7)
    ttk.Button(panel,text="Model terms",command=lambda:webbrowser.open(CARD)).pack(anchor="w")
    root.bind("<Control-Return>",toggle)
    root.bind("<Escape>",abort)
    if sys.platform=="win32":
        threading.Thread(target=windows_key,args=(emit,),daemon=True).start()
    if all((args.model/f).exists() for f in FILES):
        change("loading")
        status.set("Checking model…")
        threading.Thread(target=task,args=(True,False),daemon=True).start()
    else:
        change("setup")
        put("Download the 203 MB English model from Hugging Face for noncommercial research. Check the model terms first.")
        status.set("Record only yourself or people who consent.")
    handle()
    root.mainloop()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path,default=DEFAULT)
    parser.add_argument("--camera",type=int,default=0)
    parser.add_argument("--video",help="Read an upright video locally instead of starting the app.")
    args=parser.parse_args()
    cv2.setNumThreads(1)
    if args.video:
        if not Path(args.video).is_file():
            parser.error("Choose a local file.")
        print(transcribe(Model(args.model),args.video,threading.Event(),threading.Event(),
                         lambda *_:None,file=True))
    else:
        window(args)
