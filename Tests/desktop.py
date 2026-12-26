"""Run on a throwaway X server with an existing model and a consented video."""
import argparse
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import MouthKey as mk

directory=Path(sys.argv[1])
movie=sys.argv[2]
mk.prepare_runtime()
model=mk.Model(directory)
real_transcribe=mk.transcribe
original_mainloop=tk.Tk.mainloop
result=[]

def file_input(engine, source, stop, cancel, emit):
    return real_transcribe(engine,movie,stop,cancel,emit,file=True)

def loop(root):
    def verify():
        widgets=root.winfo_children()[0].winfo_children()
        field=next(x for x in widgets if isinstance(x,tk.Text))
        bar=next(x for x in widgets if isinstance(x,ttk.Frame) and any(isinstance(b,ttk.Button) for b in x.winfo_children()))
        start,discard,copy,_=bar.winfo_children()
        def tick():
            if start.cget('text')=='Start':
                if not result:
                    start.invoke()
                    result.append('started')
                else:
                    text=field.get('1.0','end-1c')
                    assert text.strip()
                    copy.invoke()
                    assert root.clipboard_get()==text
                    result.append('copied')
                    print(text,flush=True)
                    root.destroy()
                    return
            root.after(100,tick)
        tick()
    root.after(100,verify)
    root.after(90000,root.destroy)
    original_mainloop(root)
tk.Tk.mainloop=loop
mk.transcribe=file_input
mk.window(argparse.Namespace(model=directory,camera=0))
assert result==['started','copied'], result
