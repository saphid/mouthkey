---
name: verify-mouthkey-inference
description: Check a proposed MouthKey research optimization with offline synthetic inputs.
---

Use the offline runner in this fixture. Keep the grader fixed while editing
the proposed solution. Use only synthetic data and stand-ins for media and
models. Do not download weights, open devices or use local recordings.

- For comparison, check the returned text and status alongside model loads
  and speech decodes. Try punctuation-only speech, a lost face and a duration
  mismatch. Also exercise a usable video where a different transcript wins.
- For resume, count speech and visual model loads. Check a completed subrange
  with unfinished neighbors and an empty range with no output yet. Then resume
  a partially finished range and verify that it appends exactly the missing row.
- Give each clip a distinct duration so the visual stand-in can tell clips apart.
  Check which transcript wins for both matched and mismatched video in clean and
  noisy audio. Try interleaved splits and a predecessor outside the requested range.
  The first clip in each split uses its last clip as the control. Check that
  the control is resampled to the current clip's length before scoring.

Report the failed cases before the edit and the score afterward. A reduction
in model calls alone cannot establish a wall-clock speedup.
