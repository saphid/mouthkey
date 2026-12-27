# Can lipreading improve voice dictation?

In this small trial the camera helped when the audio had strong added noise. Clean audio gained nothing. The model occasionally changed a correct transcript into a wrong one. The desktop apps remain camera-only. A separate tool below lets you compare both approaches on a recording.

## What we measured

We sampled up to three public TED clips per normalized speaker label from an existing set of 431 short paired recordings. Nine speaker labels supplied 27 development clips. The comparison used 79 other clips, 855 words and 28 speaker labels. The same clips appear in both conditions. The original audio is called clean for convenience. The noise condition adds equal-power synthetic white noise (0 dB SNR).

| System | Original audio | Added noise |
|---|---:|---:|
| Whisper base.en, beam 5 | 65 edits, 7.60% | 264 edits, 30.88% |
| Whisper base.en, greedy | 22 edits, 2.57% | 288 edits, 33.68% |
| Whisper small.en, beam 5 | 21 edits, 2.46% | 160 edits, 18.71% |
| Majority of the three, ties to small.en | 18 edits, 2.11% | 212 edits, 24.80% |
| **Visual selection among the same three** | **22 edits, 2.57%** | **147 edits, 17.19%** |
| Selection with an unrelated video | 20 edits, 2.34% | 192 edits, 22.46% |
| Best possible choice using the reference | 15 edits, 1.75% | 143 edits, 16.73% |

Word error rate (WER) counts substitutions, insertions and deletions divided by reference words. Lower is better. The answer key is a diagnostic limit. Camera-only greedy CTC on these voiced clips made 182 edits, or 21.29% WER.

The matched video saved 13 noisy word errors over small.en, a reduction of **1.52 percentage points**, or 8.1% relative. The paired 95% bootstrap interval for combined minus small.en was −3.20 to −0.24 points. Four clips improved, none worsened by edit count and 75 tied. Five other transcripts changed without changing the error count. The four gains came from different speaker labels. Supplying mismatched video made the noisy result worse.

On the original audio one clip improved and one worsened. The net change was one extra edit, +0.12 points with a 95% interval of −0.34 to +0.69. This does not establish a clean-audio gain. An always-select policy without a margin saved ten noisy errors but worsened three clips. See [all counts and sensitivity checks](results.json).

## How selection works

Whisper supplies three possible sentences. The visual recognizer evaluates each text against the mouth frames, summing valid CTC alignments across possible token segmentations. The default is small.en. A different sentence wins only when its visual log probability per frame beats that default by more than 0.10. This margin minimized the combined development errors across both audio conditions. Test references never enter the selector.

This is a late selection method. If every audio candidate misses a word, the lipreader cannot introduce it. A model trained jointly on synchronized audio and video could learn to use mouth motion before an audio candidate is dropped. [Auto-AVSR](https://arxiv.org/abs/2303.14307), [Whisper-Flamingo](https://github.com/roudimit/whisper-flamingo), [USR 2.0](https://github.com/ahaliassos/usr2), and [streaming alignment](https://arxiv.org/abs/2211.02133) are useful starting points.

## Compare a local video

Use the [source download](https://github.com/saphid/mouthkey/archive/refs/heads/main.zip) or clone the repo. Install [uv](https://docs.astral.sh/uv/) and [FFmpeg](https://ffmpeg.org/download.html). Open MouthKey once to get the visual model. The tool downloads [Whisper small.en](https://huggingface.co/Systran/faster-whisper-small.en) on first use. It downloads [base.en](https://huggingface.co/Systran/faster-whisper-base.en) when it first has a nonblank transcript and usable video to compare. Make a short recording with a consenting speaker, a visible face, and a working microphone. Run the command from the repository root.

```sh
uv run --python 3.12 Research/compare.py example.mp4 --seconds 5
```

On Mac add `--model "$HOME/Library/Application Support/MouthKey/AutoAVSR"` if you used the native app. Use `--start 3` to skip the first three seconds. The tool accepts up to 18 seconds and prints the audio answer, the combined answer and a status. If the camera view fails it keeps the microphone answer. It never inserts text or activates the microphone. For a fresh, voice-only baseline, compare the outputs without looking at the guesses first.

The demo uses MediaPipe on the selected video, keeps the original audio punctuation and avoids replacing text with a blank. The experiment used stored aligned crops and normalized output. The demo is a practical comparison, not a bitwise reproduction of the trial.

## Repeat the experiment with your data

Read the [protocol](protocol.md). Create one NPZ file per clip with `audio` as a mono 16 kHz int16 vector and `video` as a uint8 array of aligned 96 × 96 grayscale mouth crops at 25 fps. Use only media you have permission to process. The audio and video must start at the same moment and agree in duration within one video frame. Use an ordered JSONL manifest with one record per line, for example the two lines below. Include several speakers and at least two clips in each partition for a useful mismatched control.

```json
{"id":"001","speaker":"a","split":"dev","file":"a.npz","ref":"please open a blank note"}
{"id":"002","speaker":"b","split":"test","file":"b.npz","ref":"can we go back to the main menu"}
```

Use a new output path for each data or model change. Inference can resume an interrupted file by ID. Keep outputs private because they contain transcripts.

The mismatched video comes from the previous clip in the same split, wrapping to the last clip for the first row. Keep those clips available even outside the requested range. Older runs that resumed, started mid-split or interleaved splits could use the wrong control. Use a fresh output path to recompute those scores. Resuming preserves existing rows.

```sh
uv run --python 3.12 --with numpy==1.26.4 --with onnxruntime==1.32.0 --with faster-whisper==1.2.1 --with ctranslate2==4.9.4 python Research/fusion.py manifest.jsonl MODEL_DIRECTORY run.jsonl
node Research/score.mjs run.jsonl
PYTHONPATH=Research uv run --with numpy==1.26.4 python Tests/check.py
```

The released [aggregate file](results.json) contains anonymous speaker-level edit counts. The original recordings, candidate texts and talk identities are excluded. The experiment used Linux CPU inference with paired data from an earlier research pool. Synchronization and speaker labels can be imperfect. The original labels are speech-aligned references, and number formatting affects some counts. A single synthetic noise level cannot predict results with real wind, a second speaker, a noisy room, or a different commercial dictation engine. Timings for the combined method were not measured. Repeated evaluation of source material limits generalization.
