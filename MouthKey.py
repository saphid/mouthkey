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
import urllib.error
import shutil
import webbrowser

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


class DownloadCancelled(Exception):
    pass


def install(folder, status, cancel=None):
    """Only commit complete, digest-checked files. Never replace a valid download."""
    for attempt in range(3):
        try:
            return _install(folder,status,cancel)
        except (OSError, urllib.error.URLError) as error:
            if isinstance(error,urllib.error.HTTPError) and error.code not in (408,429,500,502,503,504):
                raise
            if isinstance(error, (PermissionError, FileNotFoundError)) or attempt == 2:
                raise
            status(f"Connection interrupted. Retrying ({attempt+1}/2)…")
            if (cancel or threading.Event()).wait(2**attempt):
                raise DownloadCancelled()


def _install(folder, status, cancel):
    def check():
        if cancel is not None and cancel.is_set():
            raise DownloadCancelled()

    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        check()
        dest = folder / name
        if valid(dest):
            continue
        if shutil.disk_usage(folder).free < 240_000_000:
            raise ValueError("Free at least 240 MB and try again.")
        fd, tmp = tempfile.mkstemp(dir=folder)
        try:
            digest = hashlib.sha256()
            with os.fdopen(fd, "wb") as out, urllib.request.urlopen(
                f"{CARD}/resolve/{REVISION}/{name}", timeout=30
            ) as response:
                if not response.url.startswith("https://"):
                    raise ValueError("Insecure download.")
                while part := response.read(1024 * 1024):
                    check()
                    out.write(part)
                    digest.update(part)
                    if out.tell() > 204_000_000:
                        raise ValueError("Unexpected model size.")
                    status(f"Downloading {name} · {out.tell()/1e6:.1f} MB")
            if digest.hexdigest() != FILES[name]:
                raise ValueError("Model verification failed. Retry the download.")
            check()
            os.replace(tmp, dest)
        finally:
            Path(tmp).unlink(missing_ok=True)


class Model:
    def __init__(self, folder):
        import onnxruntime as ort

        if not all(valid(folder / f) for f in FILES):
            raise ValueError("Model missing or damaged. Download it again.")
        self.tokens = json.loads((folder / "tokens.json").read_text(encoding="utf-8"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 2)
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(folder / "lipread_ctc.int8.onnx"),
                                           options, providers=["CPUExecutionProvider"])

    def read(self, crops):
        import numpy as np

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
        import cv2
        import numpy as np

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
        if self.start is None:
            self.start = stamp
        self.last = stamp
        end = min(LIMIT,round((stamp-self.start)*25)+1)
        if end <= len(self.crops):
            return True
        x,y,a,b = geom
        inv = np.float32([[a,-b,x-43.5*(a-b)],[b,a,y-43.5*(a+b)]])
        crop = cv2.warpAffine(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),inv,(88,88),
                              flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
        self.crops.extend([crop]*(end-len(self.crops)))
        return True


def preview_bytes(crop):
    """Tk reads binary PGM directly from Take's 88×88 uint8 grayscale crop."""
    return b"P5\n88 88\n255\n" + crop.tobytes()


def transcribe(model, src, stop, cancel, emit, file=False):
    import cv2
    import mediapipe as mp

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
        pending = None
        latest_draft = None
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
                previous = len(take.crops)
                if not take.add(img,stamp,mesh):
                    emit("status","Center your face in the camera.")
                    continue
                n = len(take.crops)
                if not file and n>previous and (n==1 or n%5==0):
                    emit("preview",preview_bytes(take.crops[-1]))
                emit("status",f"Reading lips · {n/25:.1f} / 18 seconds")
                if pending and pending.done():
                    emit("draft",pending.result())
                    pending = None
                if next_draft <= n < LIMIT and not pending and not file and not stop.is_set() and not cancel.is_set():
                    pending = pool.submit(model.read,take.crops.copy())
                    latest_draft = n, pending
                    next_draft = n+30
            source.release()
            emit("status","Finishing…")
        if cancel.is_set():
            return ""
        if len(take.crops)<12:
            raise ValueError("Too short. Try a full phrase.")
        if latest_draft is not None:
            count, prediction = latest_draft
            if count == len(take.crops) and prediction.exception() is None:
                return prediction.result()
        return model.read(take.crops)
    finally:
        source.release()


def windows_key(emit):
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    if user.RegisterHotKey(None,1,0x4005,0x20):
        key="Alt + Shift + Space"
    elif user.RegisterHotKey(None,1,0x4003,0x20):
        key="Ctrl + Alt + Space"
    else:
        emit("shortcut","Shortcut unavailable. Use the button.")
        return
    emit("shortcut",f"{key} starts and stops in any app.")
    msg = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(msg),None,0,0)>0:
        if msg.message==0x0312 and msg.wParam==1:
            emit("toggle","")


def window(args):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("MouthKey")
    root.minsize(495,410)
    panel=ttk.Frame(root,padding=20)
    panel.pack(fill="both",expand=True)
    header=ttk.Frame(panel)
    header.pack(fill="x")
    ttk.Label(header,text="MouthKey",font=("TkDefaultFont",19,"bold")).pack(side="left")
    ttk.Label(header,text="English  ·  Camera only  ·  Local").pack(side="right")
    hint=tk.StringVar(value="Use Start or press Ctrl + Return in this window.")
    ttk.Label(panel,textvariable=hint).pack(anchor="w",pady=8)
    transcript=tk.Text(panel,width=46,height=5,font=("TkDefaultFont",13),wrap="word",
                       padx=12,pady=10,undo=True)
    transcript.pack(fill="both",expand=True)
    feedback=ttk.Frame(panel)
    feedback.pack(fill="x",pady=10)
    image=ttk.Label(feedback)
    image.pack(side="right")
    status=tk.StringVar()
    ttk.Label(feedback,textvariable=status,wraplength=385).pack(side="left")
    controls=ttk.Frame(panel)
    controls.pack(fill="x")
    jobs=queue.Queue()
    def emit(kind,value):
        jobs.put((kind,value))
    stop,cancel=threading.Event(),threading.Event()
    model=None
    state="setup"
    previous=""
    camera=tk.IntVar(value=args.camera)
    auto=tk.BooleanVar(value=False)
    closing=False
    # Startup calls handle directly. Keep ownership while draining, since a
    # Windows shortcut can call begin from inside handle.
    polling=True

    def change(new):
        nonlocal state
        state=new
        primary.configure(text={"setup":"Accept terms and download","loading":"Loading…",
                                "ready":"Start","active":"Finish","wait":"Finishing…"}[new],
                          state="disabled" if new in ("loading","wait") else "normal")
        discard.configure(state="normal" if new in ("active","wait","loading") else "disabled")
        copy_button.configure(state="normal" if new=="ready" else "disabled")
        clear_button.configure(state="normal" if new=="ready" else "disabled")
        options.configure(state="readonly" if new=="ready" else "disabled")
        checkbox.configure(state="normal" if new=="ready" else "disabled")
        if new!="active":
            image.configure(image="")
            image.image=None
        if new=="ready":
            root.title("MouthKey")
    def put(text):
        transcript.configure(state="normal")
        transcript.delete("1.0","end")
        transcript.insert("1.0",text)
        transcript.edit_reset()
        transcript.configure(state="normal" if state=="ready" else "disabled")
    def copy():
        text=transcript.get("1.0","end-1c").strip()
        if not text:
            status.set("There’s no text to copy.")
            return
        try:
            root.clipboard_clear()
            root.clipboard_append(text)
            status.set("Copied. Paste into your text field.")
        except tk.TclError:
            status.set("Clipboard busy. Your text is here. Try Copy again.")
    def task(load,download,source):
        try:
            if load:
                if download:
                    install(args.model,lambda t:emit("status",t),cancel)
                if cancel.is_set():
                    raise DownloadCancelled()
                emit("model",Model(args.model))
            else:
                text=transcribe(model,source,stop,cancel,emit)
                emit("result",text)
        except DownloadCancelled:
            emit("error","Download cancelled.")
        except Exception as exc:
            emit("error",str(exc)[:230])
    def begin(load,download=False):
        nonlocal previous,polling
        previous=transcript.get("1.0","end-1c")
        change("loading" if load else "active")
        stop.clear()
        cancel.clear()
        if not load:
            put("")
            root.title("MouthKey · Camera active")
        status.set("Preparing model…" if load else "Camera starting…")
        threading.Thread(target=task,args=(load,download,camera.get()),daemon=True).start()
        if not polling:
            polling=True
            root.after(50,handle)
    def toggle(event=None):
        if state=="active":
            stop.set()
            change("wait")
        elif state=="ready":
            begin(False)
        elif state=="setup" and event is None:
            begin(True,True)
        return "break"
    def abort(event=None):
        if state in ("active","wait","loading"):
            cancel.set()
            stop.set()
            change("wait")
            status.set("Cancelling…")
    def close():
        nonlocal closing
        closing=True
        if state in ("setup","ready"):
            root.destroy()
            return
        abort()
        root.after(35000,root.destroy)
    def handle():
        nonlocal model,polling
        while not jobs.empty():
            kind,value=jobs.get()
            if closing:
                if kind in ("result","error","model"):
                    root.destroy()
                    return
                continue
            if kind=="shortcut":
                hint.set(value)
            elif kind=="toggle":
                if state in ("ready","active"):
                    toggle()
            elif kind=="model" and not cancel.is_set():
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
            elif kind in ("error","model"):
                change("ready" if model else "setup")
                put(previous)
                status.set("Cancelled." if cancel.is_set() else value)
            elif not cancel.is_set():
                if kind=="draft" and state=="active":
                    put(value)
                elif kind=="preview" and state=="active":
                    image.image=tk.PhotoImage(data=value)
                    image.configure(image=image.image)
                elif kind=="status":
                    status.set(value)
        # Only the Windows hotkey thread can enqueue work between tasks.
        if sys.platform=="win32" or state not in ("setup","ready"):
            root.after(50,handle)
        else:
            polling=False
    primary=ttk.Button(controls,command=toggle)
    primary.pack(side="left")
    discard=ttk.Button(controls,text="Cancel",command=abort)
    discard.pack(side="left",padx=6)
    copy_button=ttk.Button(controls,text="Copy",command=copy)
    copy_button.pack(side="right")
    clear_button=ttk.Button(controls,text="Clear",command=lambda:put(""))
    clear_button.pack(side="right",padx=5)
    row=ttk.Frame(panel)
    row.pack(fill="x",pady=10)
    checkbox=ttk.Checkbutton(row,variable=auto,text="Copy automatically after each take")
    checkbox.pack(side="left")
    options=ttk.Combobox(row,textvariable=camera,values=sorted({args.camera,*range(6)}),width=3)
    options.pack(side="right")
    ttk.Label(row,text="Camera  ").pack(side="right")
    ttk.Button(panel,text="Model terms",command=lambda:webbrowser.open(CARD)).pack(anchor="w")
    root.bind("<Control-Return>",toggle)
    root.bind("<Escape>",abort)
    root.protocol("WM_DELETE_WINDOW",close)
    if sys.platform=="win32":
        threading.Thread(target=windows_key,args=(emit,),daemon=True).start()
    change("setup")
    put("Face the camera and mouth a short phrase. Check the words before you paste.\n\nDownload the 203 MB English model from Hugging Face for noncommercial research. Read the terms first.")
    if all((args.model/f).exists() for f in FILES):
        begin(True)
    else:
        status.set("Record only yourself or people who consent.")
    handle()
    root.mainloop()


def self_test(directory):
    """Test the packaged widgets, local face graph and inference runtime without a camera."""
    import mediapipe as mp
    import numpy as np
    import onnxruntime as ort
    import tkinter as tk
    root=tk.Tk()
    root.withdraw()
    field=tk.Text(root)
    field.insert("1.0","Local")
    if field.get("1.0","end-1c")!="Local":
        raise RuntimeError("Text editor failed")
    crop=np.zeros((88,88),np.uint8)
    samples=[(0,0,32),(1,0,0),(2,0,10),(3,0,255),(87,87,127)]
    for x,y,value in samples:
        crop[y,x]=value
    image=tk.PhotoImage(data=preview_bytes(crop))
    if (image.width(),image.height())!=(88,88) or any(
        image.get(x,y)!=(value,)*3 for x,y,value in samples
    ):
        raise RuntimeError("Thumbnail failed")
    root.destroy()
    with mp.solutions.face_mesh.FaceMesh(max_num_faces=2) as mesh:
        mesh.process(np.zeros((480,640,3),np.uint8))
    if "CPUExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError("CPU provider unavailable")
    if all((directory/name).is_file() for name in FILES):
        Model(directory).read([np.zeros((88,88),np.uint8)]*15)


def prepare_runtime():
    """Load native libraries on the main thread before starting any workers."""
    import cv2
    import mediapipe
    import onnxruntime

    cv2.setNumThreads(1)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path,default=DEFAULT)
    parser.add_argument("--camera",type=int,default=0)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--video",help="Read an upright video locally instead of starting the app.")
    args=parser.parse_args()
    prepare_runtime()
    if args.self_test:
        self_test(args.model)
    elif args.video:
        if not Path(args.video).is_file():
            parser.error("Choose a local file.")
        print(transcribe(Model(args.model),args.video,threading.Event(),threading.Event(),
                         lambda *_:None,file=True))
    else:
        window(args)
