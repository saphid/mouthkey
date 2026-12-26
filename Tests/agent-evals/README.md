# Can a patch skip unnecessary inference and still do the work that matters?

Two research fixes returned the same answers before and after the patch.
[PR #7](https://github.com/saphid/mouthkey/pull/7) removed two extra speech
decodes on audio fallback. [PR #8](https://github.com/saphid/mouthkey/pull/8)
removed three model loads on a completed range. A reviewer checking only
answers would have accepted both old implementations. Even the seven output
checks here passed on the old code when we omitted the call checks.

These tasks reconstruct the failure from public changes and verification notes.
There is no evidence here about which agent introduced it or how often agents
make this mistake. The score measures a proposed patch. No agent runs.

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

## Replay

Use Python 3.11 or 3.12 with NumPy 1.26.4. With Python and the wheel already
cached, run these commands separately from the repository root. Historical
replays require both commits in local Git history and intentionally exit 1.

```sh
uv run --offline --python 3.12 Tests/agent-evals/run.py before
uv run --offline --python 3.12 Tests/agent-evals/run.py after-compare
uv run --offline --python 3.12 Tests/agent-evals/run.py current
```

With NumPy already installed, use `python -IB Tests/agent-evals/run.py current`
to score local edits without uv. Each case earns one point for satisfying both
its result and work requirements. Every case must pass for exit 0.

| Source | Compare | Resume | Total |
| --- | ---: | ---: | ---: |
| before (`570f32f`) | 1/4 | 1/3 | 2/7 |
| after-compare (`b70d99d`) | 4/4 | 1/3 | 5/7 |
| current at `1a8976f` | 4/4 | 3/3 | 7/7 |

The grader copies the source to a temporary directory and runs a fresh Python
process with a temporary home. It exercises the real selection, CTC scoring and
resume logic. Synthetic frames, scores and transcripts stand in for FFmpeg,
face tracking and inference. The results measure calls and output. Speed and
recognition quality remain untested. Run only reviewed code since the grader
executes Python with your normal OS permissions.
