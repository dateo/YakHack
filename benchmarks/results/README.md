# Speech-to-text comparison results (#13)

Produced with `benchmarks/asr_compare.py` on the reference recordings in `tests/fixtures/audio/`. Machine: AMD Ryzen AI 7 PRO 350, CPU only, 30 GB RAM, 2026-11-30.

| File | Contents |
|---|---|
| `2026-11-30-cpu-r1x` | Whisper large-v2 (int8, batch 8) and Parakeet TDT 0.6B v3 (fp32): original clips (36 s and 39 s) |
| `2026-11-30-cpu-r5x` | The same, each clip strung together 5× (178 s and 194 s) |
| `2026-11-30-cpu-p8-1x`, `-p8-5x` | Parakeet v3 int8 |
| `2026-11-30-cpu-ami2`, `-ami2-p8` | AMI meeting ES2002a, first 10 minutes, 4 speakers, spontaneous English (CC BY 4.0), with WER without fillers |

## Summary

| | Whisper large-v2 int8 | Parakeet v3 fp32 | Parakeet v3 int8 |
|---|---|---|---|
| WER German | **3.9%** | 10.4% (9.1% at 5×) | 9.1% |
| WER English | 5.6% (4.8% at 5×) | **4.6%** (5.0% at 5×) | 8.3% (5.4% at 5×) |
| Speed | 1.9–3.0× real time | 7.5–10.8× | **13–14.5×** |
| Peak memory | 3.1–6.7 GB | 2.8–3.1 GB | **1.2–1.8 GB** |
| Turn start error de / en | 0.2 s / 0.05 s | 0.3 s / **0.03 s** | 0.2 s / 0.09 s |

- Whisper German at 5× (22.6%, 63 deleted words) is an artefact of repeating identical audio in the batched pipeline. Without repetition it's 3.9%.
- Both engines cover YakHack's podcast languages (de, en, fr, es, it, nl) and punctuate like the reference.
- **Limit:** two short read-speech clips, not podcasts. #13 asks for 10-minute excerpts of our own episodes with hand-corrected references before deciding.

## Real meeting: AMI ES2002a (10 min, 4 speakers)

| | WER | WER without fillers | Speed | Peak memory |
|---|---|---|---|---|
| Whisper large-v2 int8 | 35.2% (59 sub, **293 del**, 71 ins / 1200) | 30.7% | 4.2× | 7.0 GB |
| Parakeet v3 fp32 | **24.2%** (86 sub, 133 del, 72 ins) | **23.6%** | 6.8× | 3.5 GB |
| Parakeet v3 int8 | 25.4% | 24.8% | **11.8×** | **2.6 GB** |

- **Spontaneous speech:** Whisper leaves out far more words. About 80 of its deletions are hesitations (um, uh) that the reference transcribes; even without them Parakeet is 7 points better.
- **Short clips:** on the read-speech clips Whisper was ahead in German. Spontaneous German still needs measuring (Logbuch:Netzpolitik excerpt, CC BY 4.0).
