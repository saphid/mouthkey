# Third-party notices

MouthKey uses [ONNX Runtime](https://github.com/microsoft/onnxruntime) under MIT. A built Mac app contains the runtime's licence and third-party notices in its Resources directory.

On your request the app downloads the [English Auto-AVSR INT8 model](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) by eschmechel, derived from the [Amanvir checkpoint mirror](https://huggingface.co/Amanvir/LRS3_V_WER19.1). The [Auto-AVSR paper](https://arxiv.org/abs/2303.14307) is by Pingchuan Ma, Alexandros Haliassos, Adriana Fernandez-Lopez, Honglie Chen, Stavros Petridis and Maja Pantic. The [model card](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) specifies research and noncommercial use only. The English recognizer and training recordings are not bundled.

The [Chaplin project](https://github.com/amanvirparhar/chaplin) and the [Auto-AVSR preprocessing code](https://github.com/mpc001/auto_avsr) informed the expected input geometry. MouthKey uses its own Vision landmark and sampling code.

The Windows bundle includes CPython, Tcl/Tk, MediaPipe face tracking, OpenCV, NumPy and ONNX Runtime. See the Licenses folder for their upstream notices. MediaPipe's face tracking assets are distinct from the separately downloaded English lipreading model.
