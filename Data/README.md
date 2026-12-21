# Data for testing lipreading and dictation

[Download 48 English prompts](prompts.csv). The first 24 are for practice. Reserve the last 24 until you have chosen the camera setup and model. These original prompts are released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). They contain no recordings.

## Make a small paired test

1. Ask the speaker to agree to the recordings and their intended use. Set the camera at eye level in steady light. Keep distance and camera settings fixed.
2. Randomize the prompt order. Record a voiced take and a silently mouthed take of each prompt. Alternate which mode comes first. Use a separate recorder if you need the files. MouthKey keeps its working frames in memory.
3. To test reading mistakes, leave the words on screen for half the prompts. Hide them before the other takes. Ask the speaker to flag any skipped words or restarts immediately. Keep the original prompt and the spoken transcript in separate fields.
4. Evaluate camera-only on both takes. On the voiced take compare microphone only and microphone plus camera with exactly the same waveform. Never treat the voice from a different take as a synchronous microphone.
5. Measure final word edits, whole sentences correct, blank results, time to stable text, and errors on the final correction. Reserve another day for personal testing. Prompted results can overstate spontaneous dictation quality.

## Get existing data

| Source | What it gives you | Access and limitations |
|---|---|---|
| [SoniSpeech](https://doi.org/10.7298/xjjr-9m85) | 9,000 English prompts recorded silently and aloud by one person, video and wearable echoes | Follow the [Cornell README](https://ecommons.cornell.edu/server/api/core/bitstreams/2a42bd4c-dfc8-4326-88a5-a2242052d8b1/content). Join IDs across modes and check timing separately. The README specifies CC BY-NC 4.0 while [DataCite](https://api.datacite.org/dois/10.7298/xjjr-9m85) lists CC BY 4.0. Resolve this before commercial use. |
| [TaL](https://ultrasuite.github.io/data/tal_corpus/) | Lip video, tongue ultrasound, and speech recordings | Start with [UltraSuite samples](https://ultrasuite.github.io/download/). Use the supplied prompt and modality flags. |
| [GRID](https://zenodo.org/records/3625687) | Spoken six-word commands with alignments | Download one speaker archive and verify the checksum. Keep speakers separate and compare against a language-only control. |
| [WildVSR](https://github.com/YasserdahouML/VSR_test_set) | A visual speech benchmark outside curated talks | Check the release instructions and crop format. |
| [LRS3](https://arxiv.org/abs/1809.00496) | Spoken TED footage used by many recognizers | The original download route has changed. Verify availability and usage rights. |
| [YODAS](https://huggingface.co/datasets/espnet/yodas) | Online speech metadata for studying weak labels | Check media permissions independently. Exclude dubbing, off-screen speakers and cuts. |
| [Noise and room responses](https://www.openslr.org/28/) | Recorded noise and room responses for robustness tests | Preserve the original speech and record each noise condition. |
| [LibriSpeech](https://www.openslr.org/12/) | A reproducible English audio baseline | Use the dev and test splits. No lip video is included. |

See the [larger dataset index](https://github.com/saphid/awesome-speech-and-lipreading/blob/main/datasets.md) and [model catalogue](https://github.com/saphid/awesome-speech-and-lipreading/blob/main/models.md). Third-party corpora and checkpoints retain their own terms. This repository includes no recordings.

## Paired error counts

[Download the 100 paired measurements](paired-errors.csv). This is an earlier, offline diagnostic with a larger visual decoder. The downloadable app uses a different, lightweight greedy CTC decoder. These numbers do **not** measure the app.

The same person recorded 100 prompts twice, in sessions 001 and 020 of SoniSpeech. No microphone or echo input reached either recognizer. Both knew the clip boundaries. The first 50 prompted a replication on the last 50. This is one speaker, two session pairs and 1,445 reference words per condition.

| Method | Speaking aloud, audio muted | Silently mouthing |
|---|---:|---:|
| Classic, five candidates | 491 edits | 1,011 edits |
| Twelve guesses ranked by Qwen3.5 4B | 456 edits | 997 edits |
| Closest of twelve given the correct answer | 372 edits | 883 edits |

Each column after the word count contains word edits. Text was lowercased and punctuation split into word boundaries, keeping internal apostrophes. Sum edits and divide by total words. The last two columns are an answer-key calculation. The original candidate list bounds what reranking can recover. Run `node Scripts/verify-data.mjs` to check the totals.

A separate motion check tracked the inner lips, normalized the distance by outer-eye spacing, then measured the 90th minus 10th percentile within each take. In 94 pairs the silent opening range was smaller. The median ratio was 0.675. A reduction in visible movement cannot tell us whether a word was skipped. The speaker, camera and recording protocol limit generalization.

Source for the paired measurements is [SoniSpeech](https://doi.org/10.7298/xjjr-9m85), Ruidong Zhang, Jiacheng Liu, François Guimbretière and Cheng Zhang, Cornell University Library, 2026. The CSV contains prompt IDs, counts and new model error measurements. It excludes sentences and recordings. Treat this file under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) per the release README. No endorsement is implied.
