# MouthKey

Mouth a short English phrase at your camera and get editable text. MouthKey runs locally. The Mac app lives in the menu bar and can insert text into the field where you started.

**[Download MouthKey for Apple Silicon](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey-macOS-arm64.zip)** · [Portable Python edition](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey.py) · [Results and data](Data/README.md) · [Microphone plus camera study](Research/README.md)

Requires an Apple Silicon Mac with macOS 14 or newer for the native app. The Mac download is about 14 MB, signed with Developer ID and notarized by Apple. Both editions ask before downloading the 203 MB English model from Hugging Face. Its [terms](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) limit use to noncommercial research.

**Treat transcripts as drafts.** Silent mouthing is particularly difficult. The recognizer can produce fluent sentences with the wrong meaning. It can miss a name, a number or a negation. Review the words before using them. Keep a reliable alternative available for important communication.

## Use the Mac app

1. Unzip the download, drag **MouthKey** to Applications and open it. Read the model terms. Choose **Accept terms and download model** if they fit your use. No terminal, Python environment or API key is needed.
2. Try **Start reading** in the window. Grant Camera access. Wait for **Reading lips**, then mouth a phrase of three to eight words. Face the camera in good light, with your mouth unobstructed.
3. Press **Finish**. Edit the result and choose **Copy**. The small mouth icon in the menu bar reopens the window.
4. For dictation in another app, put the cursor in a text field and press **Option + Shift + Space**. Press the shortcut again to finish and copy. Use **Command + V** to paste. **Escape** discards the take.

<p><img src="Documentation/ready.png" width="390" alt="MouthKey window with a Start reading button and an optional direct insertion setting"></p>

Turn on **Insert directly when I use the shortcut** for supported Mac text fields. Allow MouthKey in **System Settings → Privacy & Security → Accessibility**. Reopen the app if needed. The app checks the original application and field, refuses to replace selected text, and tries the Accessibility selected-text API. If insertion is unavailable it copies the result instead. It does not press Return or submit a form. Avoid secure fields. Clipboard managers and Universal Clipboard can retain or sync copied text.

The camera runs only for a take. The app shows a small floating status panel during shortcut dictation. It refreshes draft text as inference finishes. A take ends automatically after 18 seconds of tracked motion. Use separate takes for longer passages. The native app uses the default camera. If a different app owns the shortcut, use the window button.

## Windows and Linux

[Download the Python script](https://github.com/saphid/mouthkey/releases/latest/download/MouthKey.py) and install [uv](https://docs.astral.sh/uv/getting-started/installation/). In the download directory, run the following command.

```sh
uv run --python 3.12 MouthKey.py
```

The first run installs Python dependencies. On Linux use a desktop session with Tk, OpenGL libraries and camera access. On Windows, **Alt + Shift + Space** toggles recording when the shortcut is available. On either platform use the button or **Ctrl + Return** inside the window. Review and copy the result, or enable automatic copying. Keep the window open until you paste. The portable version uses the clipboard for text entry. Add `--camera 1` to select the second camera.

The portable pipeline and copy action were tested with a prerecorded video on Linux. Windows, physical camera selection and its global shortcut still need device testing. A successful capture depends on camera permissions and frame rate.

## Privacy and removal

The Mac app requests video only. It samples the camera in memory and never requests microphone access. The portable app uses local OpenCV camera frames. Neither app saves the recording, sends audio or video to a service, or trains on your input. The model download contacts Hugging Face, and uv fetches dependencies for the portable edition. Offline inference works once the required files are installed. Only record yourself or consenting participants.

To remove the Mac app, quit from its window and delete the app and `~/Library/Application Support/MouthKey/AutoAVSR`. The portable model lives in `~/.mouthkey`. Revoke Camera and Accessibility in System Settings if you no longer use the app.

## How it works

The native app locates eyes and lips with Apple Vision. The portable edition uses MediaPipe. Both center a grayscale patch on the mouth, correct head roll, normalize scale and sample 88 × 88 pixels at 25 frames per second. A quantized [Auto-AVSR](https://arxiv.org/abs/2303.14307) encoder and CTC head predict English word pieces. A greedy decoder collapses repeated tokens and blank positions. No language model rewrites the result. The full research system's benchmark figures use different decoders.

- [Try paired prompts or download per-clip error counts](Data/README.md)
- [Read the microphone and camera experiment](Research/README.md)
- [Explore 426 speech and lipreading references](https://github.com/saphid/awesome-speech-and-lipreading)
- [Check third-party terms](NOTICE.md)

## Build and test

On an Apple Silicon Mac with Xcode command line tools, run `Scripts/build.sh`. It fetches the pinned ONNX Runtime distribution, checks its SHA-256, and builds an ad hoc signed app in `.build/MouthKey.app`. For Developer ID releases, see [the packaging script](Scripts/notarize.sh). Signing credentials stay in the developer's keychain.

After accepting the model terms, run the following commands in the project directory. Supply an upright video with a single consenting speaker to exercise the same tracking and decoding path. The last two arguments are the start and duration in seconds.

```sh
Scripts/compile.sh test
.build/test "$HOME/Library/Application Support/MouthKey/AutoAVSR" example.mp4 0 4
node Scripts/verify-data.mjs
```

The Mac test executable checks token decoding and resampling before loading the model. The app also supports `MouthKey.app/Contents/MacOS/MouthKey --replay MODEL_DIRECTORY VIDEO 0 4`. A first-run download can be checked in a new directory with `.build/test .build/test-model --download`. On Linux, `Tests/desktop-run.sh MODEL_DIRECTORY VIDEO` checks the Python window and clipboard on an isolated X server with Xvfb and xauth.
