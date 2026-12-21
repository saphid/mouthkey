"""Build the standalone x64 Windows folder using only installed package files."""
from importlib.metadata import distributions
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

flags=["--noconfirm","--clean","--onedir","--windowed","--disable-windowed-traceback","--name","MouthKey",
       "--collect-data","mediapipe","--collect-binaries","onnxruntime",
       "--hidden-import","PIL._tkinter_finder","--exclude-module","jax",
       "--exclude-module","jaxlib","--exclude-module","IPython",
       "--exclude-module","pytest","--exclude-module","torch",
       "--exclude-module","tensorflow","--exclude-module","numba"]
subprocess.run([sys.executable,"-m","PyInstaller",*flags,"MouthKey.py"],check=True)
dest=Path("dist/MouthKey")
licenses=dest/"Licenses"
licenses.mkdir(exist_ok=True)
for dist in distributions():
    for f in dist.files or []:
        if f.name.upper().startswith(("LICENSE","LICENCE","COPYING","NOTICE")) and dist.locate_file(f).is_file():
            out=licenses/dist.name/f.name
            out.parent.mkdir(exist_ok=True)
            copyfile(dist.locate_file(f),out)
copyfile(Path(sys.base_prefix)/"LICENSE.txt",licenses/"Python-LICENSE.txt")
copyfile("NOTICE.md",dest/"NOTICE.md")
copyfile("README.md",dest/"README.md")
if list(dest.rglob("*.onnx")):raise RuntimeError("Unexpected model in package")
