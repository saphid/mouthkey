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

Report the failed cases before the edit and the score afterward. A reduction
in model calls alone cannot establish a wall-clock speedup.
