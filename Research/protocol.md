# Does a visual model help ordinary speech recognition?

This pilot tests a **selector**. It uses an unmodified speech recognizer to generate text and the camera model to choose among candidates. The desktop app runs the visual model alone.

## Plan

Use paired clips of spoken English. Choose up to three clips per speaker by a stable SHA-256 sort of recording IDs. Sort the 37 normalized speaker labels by SHA-256 and use the first nine for development. Reserve the remaining 28 for comparison. Separate by speaker label, including all examples and blank outputs. No weights are trained. Earlier lipreading experiments used the underlying talk pool. This is an exploratory split.

For each take generate three transcripts using faster-whisper with CPU int8 inference, language English, temperature zero, no previous context. Use base.en beam 5, small.en beam 5 and base.en greedy. Compare against small.en beam 5 as the main audio baseline and majority vote with ties going to small.en. Compare original audio with the same audio plus deterministic white noise at 0 dB signal-to-noise ratio over the clip. Apply the same gain to the mixture to avoid clipping.

Use the English Auto-AVSR INT8 CTC model to score each normalized candidate over the full sequence of mouth crops. Sum the probabilities of all valid CTC paths across possible tokenizations. Use log probability per video frame. A competing transcript can replace small.en only if it scores more than a chosen margin higher. Select one margin on the pooled development errors across both conditions, in decreasing order, breaking ties toward fewer changes. Include turning the visual correction off. Report unconditional selection separately. As a negative control, substitute the previous clip within that split, resampled to the same number of frames. The best candidate given the answer key estimates the limit of selection.

Calculate word edits per reference word after case and punctuation normalization. Keep internal apostrophes. Leave digits and contractions as written. Report paired 95% percentile intervals for the change in WER by resampling held-out speaker labels 10,000 times. The interval does not account for model selection or earlier use of this corpus. A small improvement with an interval crossing zero remains inconclusive.

Two exploratory ASR calls that directly requested eight alternatives generated repeated text on early development clips. They were abandoned before this comparison. The final version uses standard transcription calls. The comparison is about spoken video and audio. It cannot estimate accuracy during silent mouthing.
