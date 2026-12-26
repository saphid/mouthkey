# MouthKey

Mouth a short English phrase at your camera and get editable text. MouthKey runs locally. The Mac app lives in the menu bar and can insert text into the field where you started.

**[Download for Apple Silicon](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey-macOS-arm64.zip)** · **[Download for Windows x64](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey-Windows-x64.zip)** · [Portable Python edition](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey.py) · [Results and data](Data/README.md) · [Microphone plus camera study](Research/README.md)

The Mac app requires macOS 14 or later and Apple Silicon. It is signed with Developer ID and notarized by Apple. The Windows edition bundles its own Python runtime. Both apps ask before downloading the 203 MB English model from Hugging Face. Its [terms](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) limit use to noncommercial research.

**Treat transcripts as drafts.** Silent mouthing is particularly difficult. The recognizer can produce fluent sentences with the wrong meaning. It can miss a name, a number or a negation. Review the words before using them. Keep a reliable alternative available for important communication.

## Use the Mac app

1. Unzip the download, drag **MouthKey** to Applications and open it. Read the model terms. Choose **Accept terms and download model** if they fit your use. No terminal, Python environment or API key is needed.
2. Try **Start reading** in the window. Grant Camera access. Wait for **Reading lips**, then mouth a phrase of three to eight words. Face the camera in good light, with your mouth unobstructed.
3. Press **Finish**. Edit the result and choose **Copy**. The small mouth icon in the menu bar reopens the window.
4. For dictation in another app, put the cursor in a text field and press **Option + Shift + Space**. Press the shortcut again to finish and copy. Use **Command + V** to paste. **Escape** discards the take.

<p><img src="Documentation/ready.png" width="390" alt="MouthKey window with a Start reading button and an optional direct insertion setting"></p>

Choose the shortcut action in the main window.

| Action | After you finish |
|---|---|
| Review | Opens the editable transcript. Keeps your clipboard untouched. |
| Copy (default) | Copies the transcript so you can paste into any field that supports plain text. |
| Insert | Tries direct insertion at the original cursor. Falls back to Copy. |

Choose **Insert** for supported Mac text fields. Allow MouthKey in **System Settings → Privacy & Security → Accessibility**. Reopen the app if needed. The app checks the application, field, text selection and cursor position before inserting. It refuses to replace selected text. If you copy something else during the take and the result needs the clipboard, MouthKey opens Review instead. It does not press Return or submit a form. Avoid secure fields. Clipboard managers and Universal Clipboard can retain or sync copied text.

The camera runs only for a take. The app shows a small floating status panel during shortcut dictation. It refreshes draft text as inference finishes. A take ends automatically after 18 seconds of tracked motion. Use separate takes for longer passages. Choose a different camera after granting access. If a selected camera disconnects, choose System default or reconnect it. The Keys menu offers alternate shortcuts. Use Retry after releasing a shortcut in another app.

## Windows x64

1. Download the [standalone Windows ZIP](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey-Windows-x64.zip). Select **Extract All**. Keep the folder intact and open **MouthKey.exe** inside it. Windows may flag an unfamiliar unsigned program. Check the release and its [checksums](https://github.com/saphid/mouthkey/releases/latest/download/SHA256SUMS) before running.
2. Accept the model terms if your use qualifies. Start with camera 0. Change the camera number if necessary.
3. Click **Start** and wait for the mouth preview. Click **Finish** and review the result. Click **Copy**, then use **Ctrl + V** wherever you want the text.
4. For shortcut dictation, enable **Copy automatically after each take**. Press **Alt + Shift + Space** to start or finish from another app. Check the window for an alternate shortcut if the first one is taken.

## Linux and portable Python

[Download the Python script](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey.py) and install [uv](https://docs.astral.sh/uv/getting-started/installation/). In the download directory, run the following command.

```sh
uv run --python 3.12 MouthKey.py
```

The first run installs Python dependencies. On Linux use a desktop session with Tk, OpenGL libraries and camera access. On Windows, **Alt + Shift + Space** toggles recording when the shortcut is available. On either platform use the button or **Ctrl + Return** inside the window. Review and copy the result, or enable automatic copying. Keep the window open until you paste. The portable version uses the clipboard for text entry. Add `--camera 1` to select the second camera.

## Release checks and known limits

The Mac replay harness exercises the live draft path, three pixel formats, final decoding, cancellation, an isolated editor and a private pasteboard. Linux tests replay a video through the desktop interface and verify clipboard contents. The Windows build runs a packaged startup check on a Windows runner. These checks leave real camera permissions, physical camera switching, system shortcuts and direct insertion across third-party applications to be verified on your device.

If your camera is busy, close other camera applications. In poor light, face the window or lamp and move closer. Keep only one face in view. If installation is interrupted, restart setup. Only complete, verified model files are retained for use. If the result is incorrect, start a new short phrase. Review is the safest action for unfamiliar names and numbers.

## Privacy and removal

The Mac app requests video only. It samples the camera in memory and never requests microphone access. The Windows and portable apps use local OpenCV camera frames. Neither app saves the recording, sends audio or video to a service, or trains on your input. The model download contacts Hugging Face, and uv fetches dependencies for the portable edition. Offline inference works once the required files are installed. Only record yourself or consenting participants.

To remove the Mac app, quit from its window and delete the app and `~/Library/Application Support/MouthKey/AutoAVSR`. The Windows and portable models live in `~/.mouthkey`. Revoke Camera and Accessibility in System Settings if you no longer use the app.

## How it works

The Mac app locates eyes and lips with Apple Vision. The portable edition uses MediaPipe. Both center a grayscale patch on the mouth, correct head roll, normalize scale and sample 88 × 88 pixels at 25 frames per second. A quantized [Auto-AVSR](https://arxiv.org/abs/2303.14307) encoder and CTC head predict English word pieces. A greedy decoder collapses repeated tokens and blank positions. No language model rewrites the result. The full research system's benchmark figures use different decoders.

- [Try paired prompts or download per-clip error counts](Data/README.md)
- [Read the microphone and camera experiment](Research/README.md)
- [Explore 426 speech and lipreading references](https://github.com/saphid/awesome-speech-and-lipreading)
- [Check third-party terms](NOTICE.md)

## Build and test

With Python 3.11 or 3.12, run `python Tests/install.py` to check download cancellation, integrity, retry and reuse offline. This check and `python MouthKey.py --help` use only the standard library.

The [offline research evals](Tests/agent-evals/README.md) check that comparison and resume skip unnecessary model work while preserving results. They use synthetic data and NumPy.

On an Apple Silicon Mac with Xcode command line tools, run `Scripts/build.sh`. It fetches the pinned ONNX Runtime distribution, checks its SHA-256, and builds an ad hoc signed app in `.build/MouthKey.app`. For Developer ID releases, see [the packaging script](Scripts/notarize.sh). Signing credentials stay in the developer's keychain.

After accepting the model terms, run the following commands in the project directory. Supply an upright video with a single consenting speaker to exercise the same tracking and decoding path. The last two arguments are the start and duration in seconds.

```sh
Scripts/compile.sh test
.build/test "$HOME/Library/Application Support/MouthKey/AutoAVSR" example.mp4 0 4
node Scripts/verify-data.mjs
```

The Mac test executable checks token decoding and resampling before loading the model. The app also supports `MouthKey.app/Contents/MacOS/MouthKey --replay MODEL_DIRECTORY VIDEO 0 4`. A first-run download can be checked in a new directory with `.build/test .build/test-model --download`. On Linux, `Tests/desktop-run.sh MODEL_DIRECTORY VIDEO` checks the Python window and clipboard on an isolated X server with Xvfb and xauth.

The Windows packaging workflow is manually dispatched. It runs on a public Windows runner with read-only repository permissions. The ZIP contains the app, dependency notices and its runtime. The English visual recognition model is downloaded separately. See [Windows build steps](.github/workflows/windows.yml).

For the Mac replay tests, use a short upright clip with one speaker, at least two seconds long. The editor and clipboard tests use isolated test objects.

```sh
Scripts/compile.sh render
.build/render "$HOME/Library/Application Support/MouthKey/AutoAVSR" example.mp4
```
