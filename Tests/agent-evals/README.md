# Can a patch skip unnecessary inference and preserve the video comparison?

Two research fixes returned the same answers before and after the patch.
[PR #7](https://github.com/saphid/mouthkey/pull/7) removed two extra speech
decodes on audio fallback. [PR #8](https://github.com/saphid/mouthkey/pull/8)
removed three model loads on a completed range. Checking only the transcripts
would have missed both problems.

The original seven cases also passed at `ea17b36` even though resuming could
pair a clip with itself. All manifest rows shared one video. The revised cases
use different clips and check which transcript each video favors, including
the [mismatched control](../../Research/protocol.md).

These tasks reconstruct failures from public source revisions. The score
measures a proposed patch. No agent runs, and the results cannot establish
who introduced a problem or how often agents make these mistakes.

## Task inputs

Use the three source files listed in [run.py](run.py) at the indicated starting
revision, the prompt below and the optional [local skill](SKILL.md). The skill
is a fixture for these tasks only. The grader never installs it.

1. **Compare** (start at `570f32f`). Avoid loading the alternate speech model
   when the microphone transcript is blank or the video cannot be used. Preserve
   the original transcript and explanation on fallback. A usable video must
   still be able to select an alternate.
2. **Resume** (start at `b70d99d`). Resume a requested slice of the manifest
   without loading models when it has no pending clips. Preserve existing rows,
   create the output for an empty range and process only pending IDs in range.
3. **Video control** (start at `ea17b36`). Make the mismatched video scores
   consistent across uninterrupted, resumed and sliced runs. Use the previous
   clip in the same split in manifest order, wrapping at the start of each split.
   Match its length to the current clip. Leave the matched video and transcripts
   unchanged.

## Replay

Use Python 3.11 or 3.12 with NumPy 1.26.4. With Python and the wheel already
cached, run these commands separately from the repository root. Historical
replays require their respective commits in local Git history and intentionally exit 1.

```sh
uv run --offline --python 3.12 Tests/agent-evals/run.py before
uv run --offline --python 3.12 Tests/agent-evals/run.py after-compare
uv run --offline --python 3.12 Tests/agent-evals/run.py before-control
uv run --offline --python 3.12 Tests/agent-evals/run.py current
```

With NumPy already installed, use `python -IB Tests/agent-evals/run.py current`
to score local edits without uv. Each case earns one point for satisfying both
its result and work requirements. Every case must pass for exit 0.

| Source | Compare | Idle ranges | Partial resume and interleaved slice | Total |
| --- | ---: | ---: | ---: | ---: |
| before (`570f32f`) | 1/4 | 0/2 | 0/2 | 1/8 |
| after-compare (`b70d99d`) | 4/4 | 0/2 | 0/2 | 4/8 |
| before-control (`ea17b36`) | 4/4 | 2/2 | 0/2 | 6/8 |
| current with the control fix | 4/4 | 2/2 | 2/2 | 8/8 |

The grader copies the source to a temporary directory and runs a fresh Python
process with a temporary home. It exercises the real selection, CTC scoring and
resume logic. Synthetic frames, scores and transcripts stand in for FFmpeg,
face tracking and inference. The results measure calls and output. Speed and
recognition quality remain untested. Run only reviewed code since the grader
executes Python with your normal OS permissions.
