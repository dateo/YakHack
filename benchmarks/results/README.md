# Speech-to-text comparison results (#13)

Produced with `benchmarks/asr_compare.py` on the reference recordings in `tests/fixtures/audio/`. Machine: AMD Ryzen AI 7 PRO 350, CPU only, 30 GB RAM, 2026-11-30.

| File | Contents |
|---|---|
| `2026-11-30-cpu-r1x` | Whisper large-v2 (int8, batch 8) and Parakeet TDT 0.6B v3 (fp32): original clips (36 s and 39 s) |
| `2026-11-30-cpu-r5x` | The same, each clip strung together 5× (178 s and 194 s) |
| `2026-11-30-cpu-p8-1x`, `-p8-5x` | Parakeet v3 int8 |
| `2026-12-01-cpu-swiss`, `-swiss-p8` | 36C3 talk "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn", minutes 5–15, 3 speakers, German (CC BY 4.0); reference: c3subtitles' released human subtitles |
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

## Spontaneous German: 36C3 talk, 3 speakers (10 min)

Reference: the released human-made subtitles (c3subtitles). They have no speaker labels, so the turn start error doesn't apply; fillers may be left out.

| | WER | WER without fillers | Speed | Peak memory |
|---|---|---|---|---|
| Whisper large-v2 int8 | **15.1%** (51 sub, 44 del, 87 ins / 1204) | **15.1%** | 2.3× | 7.6 GB |
| Parakeet v3 fp32 | 27.2% (148 sub, 56 del, 124 ins) | 25.5% | 7.9× | 3.8 GB |
| Parakeet v3 int8 | 28.6% | 27.1% | **11.7×** | **2.4 GB** |

## Conclusion so far

- **German:** Whisper large-v2 is clearly more accurate, both on read speech (3.9% vs 9–10%) and on spontaneous speech (15% vs 26–27%).
- **English:** Parakeet v3 is at least as accurate on read speech and clearly better on a spontaneous meeting (24% vs 35%), at 3–4× the speed and half the memory.
- **Recommendation:** choose the engine by podcast language: German → Whisper large-v2, English → Parakeet v3 (int8), selectable per podcast.

## Speaker detection (diarization), 2026-12-01

`scripts/diarization_check.py`, pyannote `speaker-diarization-community-1` on the CPU with the production setting (2–4 speakers). Details are in #30.

| Recording | Speakers found | Speech on the right label (raw pyannote) | Words with the right speaker (full pipeline) |
|---|---|---|---|
| AMI ES2002a, first 10 min (4 speakers) | 4 of 4 | 86 % | 99 % with Parakeet, 99 % with Whisper |
| Test conversations de/en (3 speakers, 35 s) | 2 of 3 | – | – |

- **Real speech works.** The test conversations are too short for pyannote: each turn is a separate 2–5 s Common Voice clip, about 10 s per voice. Labels change from turn to turn with both models (`3.1` too) and with "exactly 3 speakers", so the e2e test allows one speaker too few.
- **Words:** "words with the right speaker" counts words spoken by exactly one person and checks their label. Measured over time spans instead, segments reach only 64–66 %, because a segment also covers pauses and other people's short interjections.
- **Segment split:** segments are split where their words change speaker (`split_segments_at_speaker_changes`), so a Whisper segment spanning a turn no longer gives all its words to the majority speaker.

## AMD NPU (XDNA2) through FastFlowLM, 2026-12-01

`benchmarks/flm_asr_check.py` against a FastFlowLM server (v1.0.14) on the Ryzen AI 7 PRO 350's NPU (firmware 1.1.2.64, in-kernel `amdxdna` on Linux 7.0). Times are warm, the best of two runs. Details are in #31.

| Recording | Whisper large-v3-turbo (NPU) | r2t2 1.7B (NPU) | Whisper large-v2 (CPU) | Parakeet v3 int8 (CPU) |
|---|---|---|---|---|
| German conversation (36 s) | 5.2 % | 11.7 % | 7.8 % | – |
| English conversation (39 s) | 5.6 % | 3.7 % | 4.6 % | – |
| swiss-36c3 (German, spontaneous, 10 min) | **16.4 %**, 9.4–10.7× | 17.6 %, 9.7× | 15.1 %, 2–4× | 27.2 %, 11–14× |
| AMI ES2002a (English meeting, 10 min), WER / without fillers | 31.0 % / 25.7 %, 13.6× | 29.6 % / 24.0 %, 13.7× | 35.2 % / 30.7 % | **24.2 % / 23.6 %**, 11–14× |

- **Whisper turbo on the NPU, German:** about as accurate as large-v2 on the CPU (16.4 % vs 15.1 %), 3–5× faster, with the CPU left free.
- **English:** Parakeet on the CPU stays slightly more accurate at about the same speed.
- **Timestamps:**
  - **Whisper turbo** returns Whisper's segments with start and end (0.7–16.7 s), but no word timestamps, even with `timestamp_granularities[]=word`. Word times would come from `whisperx.align` on the CPU, as in today's Whisper path.
  - **r2t2** returns one segment for the whole file, which can't carry speakers. Its model licence also requires a separate licence for very large organizations.

## Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py` runs YakHack's own prompts (`summarization.py`) on the Swiss talk (10 min and in full) and the AMI meeting. Answers are in full in `2026-12-01-llm-compare.md`; the quality notes come from reading them, on two transcripts only.

| | Gemma 3 4B, NPU (FastFlowLM) | Qwen3 4B Instruct, NPU (FastFlowLM) | Mistral 7B, CPU (Ollama) |
|---|---|---|---|
| German summary (10 min) | 47 s, 522 words, good German | 108 s, 836 words, most complete, too long | 142 s, 176 words, grammar errors |
| English summary (10 min) | 32 s; ends with a chatbot question | 35 s | 68 s |
| Categories | 4–5 s, JSON ok | 5–7 s, JSON ok | 31–43 s, JSON ok |
| Factual slips | invented details (e.g. an "Agile … AMI format") | one contradiction | wrong number (125 instead of 12.50 €), off-topic categories |

- **NPU vs CPU:** both NPU models write better German than Mistral and are 1.3–3× faster. Gemma 3 is the best balance, and the setup wizard's default. Every model makes factual slips.
- **Long episodes do not fit (8,192-token context):**
  - **FastFlowLM** rejects the full talk, about 10,000–11,600 tokens, with HTTP 400. YakHack would store an empty summary.
  - **Ollama** silently keeps only 8,192 tokens, apparently from the end. Mistral's summary of the full talk misses the first half (e-voting) and invents speaker names.
- **Categories** see only the first 3,000 characters: for the full talk, the speaker introductions.
- **Prompt adherence:** answers ignore "prägnant" (Qwen3: 836 words). Gemma adds a follow-up question. Meeting participants and organisations are listed as "public persons".

### With sections and a 16k context (2026-12-01, PR #47)

Same transcripts, now through YakHack's sections (`runner/chunking.py`): gemma3/qwen3 with `--ctx-len 16384`, Mistral with 8,192. Reports: `2026-12-01-llm-compare-16k.md`, `2026-12-01-llm-compare-mistral-8k.md`.

| Full talk (~6,700 words) | Gemma 3 4B, NPU | Qwen3 4B Instruct, NPU | Mistral 7B, CPU |
|---|---|---|---|
| Summary | 81 s, 3 requests, 236 words, both halves covered | 63 s, 3 requests, 144 words, broadest | 560 s, 4 requests, 108 words; mentions its "sections" |
| Categories | 294 s (one runaway reply), 2 persons incl. Ruedi Noser | 45 s, Ruedi Noser and Sarah Jamie Lewis | 517 s; lists the speakers as persons |

- **Long episodes:** no more rejections or silent cuts, and every summary covers the whole talk. Before, there was no summary on the NPU, and Mistral only had the end of the talk.
- **Lengths** now stay near the 150–300-word target, where they used to run to 836 words.
- **Fixed after this run:**
  - output caps (1,200 tokens for summaries, 500 for categories) against runaway replies;
  - the combining prompt forbids mentioning sections;
  - the no-introduction rule also names "Here is …".
- **Still open:** public persons. Qwen3 lists institutions on the 10-minute excerpt; Gemma and Mistral list meeting participants or speakers.
- **Public persons filter** (`runner/public_persons.py`), applied to the categories in the three reports above:
  - **Dropped:** every institution (Bundeskanzlei, Post, Nationalrat, Ständerat, Open Privacy Research Society), every meeting participant (Laura, David, Andrew, Craig), and nicknames (Kire, Packi, Ganti).
  - **Kept:** Sarah Jamie Lewis and Ruedi Noser.
  - **Remaining:** the talk's speakers named in full (Simon Gantenbein, Packi Stählin). The benchmark passes no speaker names; in YakHack, named speakers are filtered too.

## Statements with proof (#51), 2026-12-01

Summaries with cited passages and the support check, on gemma3:4b and qwen3-it:4b on the NPU (16k context). Every verdict was read against its passages. Reports: `2026-12-01-llm-compare-statements-detail.md` (first check, one passage at a time) and `2026-12-01-llm-compare-statements-v2.md` (one check per statement, cited passages together with neighbours).

| Summary · model | Supported, first check | Supported, check v2 |
|---|---|---|
| Swiss 10 min · Gemma 3 | 8 of 14 | 9 of 11 |
| AMI 10 min · Gemma 3 | 9 of 12 | 11 of 14 |
| Swiss 10 min · Qwen3 | 2 of 9 | 5 of 13 (6 "contradicted") |
| AMI 10 min · Qwen3 | 3 of 7 | 6 of 15 (8 "contradicted") |

- **Citing works:** 81 of 83 statements in the first full run had passages, and none cited a non-existent passage.
- **Check v2 is better and twice as fast** for Gemma: one request per statement instead of up to three.
- **Qwen3 4B is unusable as a judge.** It marks plainly correct statements as contradicted with 0.90–0.95 confidence ("Burn it with fire", "43 Prozent der Befragten …"). Use Gemma 3, or a larger model.
- **Gemma 3 as a judge:** about 70 % of its verdicts were right when read on the Swiss excerpt. It waves through 2–3 loosely related statements, and rejects one true statement whose citations were two passages off.
- **Mis-citation:** the model often cites one to three passages next to the right one. Check v2's neighbour window catches one passage off, but not more.
- **#51's gate is not met yet** (≥ 90 % supported, ≥ 80 % of unsupported caught). The Swiss reference makes this harder than real use: its passages are 6–10-word subtitle lines, while YakHack's segments are sentences or speaker turns. On AMI, with speaker turns, Gemma reached 11 of 14.
- **Not deterministic:** the same input gave 12 and 14 statements. *Correction (later on 2026-12-01):* `llm_compare.py` did not send `temperature` or `max_tokens` until then, so these runs used the server's default temperature, not YakHack's 0. At temperature 0 FastFlowLM gave word-for-word identical summaries (2026-12-02, below).

### Citation snapping and YakHack's own transcript, 2026-12-01

Gemma 3 4B on the NPU writes and judges, with citation snapping on (passages up to 3 away that match better join the check). New case `swiss-10min-asr`: the same 10 minutes transcribed by YakHack (`benchmarks/transcribe_reference.py`; Whisper on the CPU, 33 segments, median 41 words, 2 of the 3 speakers). Report: `2026-12-01-llm-compare-snapping.md`. Every verdict was read against its passages.

| Summary | Check result | Verdicts right when read |
|---|---|---|
| Swiss 10 min, subtitle cues | 10 supported, 1 quote not found | about 10 of 11 |
| Swiss 10 min, YakHack transcript | 12 of 12 supported | about 10 of 12 |
| AMI 10 min, reference turns | 11 of 11 supported | about 9 of 11 |

- **Snapping fixes mis-citation.** No true statement was rejected for citations a few passages off (before: one per summary). On the subtitle cues the passages found nearby were mostly the right ones (the "Swisser-Konsortium" line, the Open Privacy Research Society, the leak).
- **But it added noise on AMI:** "'Kay", "Sure", "A beagle", "I don't know" became sources "found nearby". Short texts score by chance against the embeddings, and the AMI summary came out in German (below), so the English search model compared across languages. Since then a passage needs at least 5 words and must beat the cited ones by a margin.
- **Real segments are easier to cite and check.** With 40-word segments the model cited the right passage nearly every time; nothing needed snapping except two survey passages.
- **The judge is now too lenient.** It rejected none of 34 statements. The wrong verdicts all wave something through: a referendum said to stop e-voting (it was against the e-ID law), a garbled clause about the parliament, a wholesale/retail claim backed only by "Sure" and "All together". The remaining gap to #51's gate is catching unsupported statements, and this run cannot measure that: it needs statements known to be false.
- **AMI summary in German:** this run's AMI summary was German although the prompt asks for English (the previous run: 98 % English). The prompts are German and named the language only as "auf English" (in the app: "auf En"); fixed in #60. The benchmark also ran without temperature 0 (see the correction above).
- **AMI through YakHack not measured:** Parakeet on the CPU was killed (out of memory) on the 10-minute meeting.

### Negative control for the judge

`benchmarks/judge_control.py` plants statements of known truth (6 true and 8 false on the Swiss talk, 5 and 7 on AMI; since 2026-12-04 26 and 27 on the Swiss talk, 29 and 24 on AMI, see the calibration section) and cites the passages they are about, found by phrase. The false ones are typical summary errors: swapped or changed numbers, the wrong actor, a negation, the wrong purpose, status or source. They go through YakHack's check with citation snapping; a false statement counts as caught when it ends up unsupported or contradicted. This measures #51's second gate (≥ 80 % of unsupported statements caught). Report: `2026-12-01-judge-control.md`.

| Judge · transcript | True statements supported | False statements caught |
|---|---|---|
| Gemma 3 4B (NPU) · Swiss, subtitle cues | 6 of 6 | 4 of 8 |
| Gemma 3 4B (NPU) · Swiss, YakHack transcript | 6 of 6 | **8 of 8** |
| Gemma 3 4B (NPU) · AMI, reference turns | 5 of 5 | 5 of 7 |
| **Gemma 3 4B, all** | **17 of 17** | **17 of 23 (74 %)** |
| Gemma 3 12B (Ollama, CPU) · Swiss, subtitle cues | 6 of 6 | 7 of 8 |
| Gemma 3 12B (Ollama, CPU) · Swiss, YakHack transcript | 6 of 6 | 7 of 8 |
| Gemma 3 12B (Ollama, CPU) · AMI, reference turns | 5 of 5 | 7 of 7 |
| **Gemma 3 12B, all** | **17 of 17** | **21 of 23 (91 %)** |

- **No true statement was rejected,** so the earlier rejections were mis-citation, which snapping now handles.
- **On YakHack's own transcript the 4B judge caught every planted error,** including swapped survey numbers and the referendum's wrong purpose. On the 6–10-word subtitle cues it caught half: it passed swapped and changed numbers, the wrong actor ("die Post" found the errors) and the wrong purpose. When a fact is spread over two cue lines, the judge seems to match words instead of reading the claim.
- **On AMI it missed swapped prices** (12.50 sold, 25 cost) **and a changed detail** (the dog chases its tail in the morning, not after dinner), both in long, rambling turns.
- **Gemma 3 12B meets the gate: 91 % caught,** with no true statement rejected. It caught everything the 4B judge missed, including the numbers on subtitle cues and on AMI. It missed only the referendum's purpose, on both Swiss transcripts. The cited passage just says "Man ergreift das Referendum"; that it was against the e-ID law follows only from the passages before it, so this control is the hardest.
- **Cost:** on the CPU with Ollama, the 12B judge took about 10 s per statement (105–156 s per 12–14 statements), the 4B on the NPU about 3 s. A summary of 12 statements gets about two minutes longer.
- **Against the gate:** the 4B judge reaches 74 % overall and 100 % on the realistic transcript; the 12B judge 91 % overall. The sample is small (23 planted errors), and AMI through YakHack's own transcript is not measured yet (#59).

From now on `llm_compare.py` sends temperature and output limits as YakHack does.

### The meeting as YakHack transcribes it, and context by words, 2026-12-02

`ami-10min-asr`: the AMI meeting through YakHack (Parakeet on the CPU, 158 segments, median **4 words**, 4 speakers). Measured once with one neighbouring segment around a citation (`support-3`), once with at least 20 words on each side (`support-4`, `SUPPORT_CONTEXT_WORDS`). Reports: `2026-12-02-judge-control-ami-asr*.md` and `2026-12-02-llm-compare-ami-asr*.md` (`-context` = 20 words).

Negative control (5 true and 7 false statements):

| Judge | One neighbour: true supported | false caught | 20 words: true supported | false caught |
|---|---|---|---|---|
| Gemma 3 4B (NPU) | 3 of 5 | 6 of 7 | 2 of 5 | 5 of 7 |
| Gemma 3 12B (Ollama) | 3 of 5 | 7 of 7 | **4 of 5** | **7 of 7** |

- **Wider context helps the 12B judge:** "sold for 25 euro … aiming to make fifty million" is spread over three Parakeet segments ("Um and we're | Aiming to make | Fifte million euro."). With one neighbour it was rejected; with 20 words it is supported.
- **It does not help the 4B judge:** with more text it also rejected the "Craig" statement and passed swapped prices. The small model seems to lose the claim in a longer passage.
- **One control is unfair on unnamed transcripts:** "Craig's favourite animal is a monkey". The passage says "SPEAKER_01: my favorite animal would be a monkey", and Craig names himself 45 segments earlier. Both judges rejected it, and the 4B summary check rejected "Craig selected a monkey" on the reference transcript (labelled "Speaker C") too. In YakHack, named speakers avoid this; statements about who said what need speaker names to be checkable.
- **Speech recognition errors count against true statements:** Parakeet wrote "allergic to animal **for**", and the 4B judge then contradicted "allergic to animal fur" in both runs.
- **English summaries work now** (#60): 98–99 % English function words on both AMI cases, against 6 % in the run before.
- **FastFlowLM is deterministic at temperature 0:** the two runs produced word-for-word identical summaries, now that the benchmark sends temperature 0. This corrects the earlier note.
- **Summary checks (4B judge):** on the reference turns, 12 supported and 2 rejected with one neighbour; 12 supported and 2 rejected with 20 words, but different ones. On YakHack's transcript, 12 supported and 1 rejected in both runs. Too few to tell the settings apart.
- **Decision:** `SUPPORT_CONTEXT_WORDS` defaults to 0 (one neighbour, as before); the setup wizard writes 20 when it picks the 12B judge.

## AI coding against a codebook (#52), 2026-12-02

`benchmarks/coding_check.py`: the Swiss talk as YakHack transcribed it (33 segments) coded with a four-category test codebook (security flaws of e-voting, civil society pressure, trust in the state for the e-ID, parliamentary decision). Every code was read against its unit. Reports: `2026-12-02-coding-check-*-coding-1.md` and `*-coding-2.md`.

| Model · prompt | Codes counted | Right when read | Quote not in the unit | Units with a residual |
|---|---|---|---|---|
| Gemma 3 4B (NPU) · coding-1 | 61 | — | 36 (counted then) | 0 |
| Gemma 3 12B (Ollama) · coding-1 | 22 | about 12 | 2 | 30 |
| Gemma 3 4B (NPU) · coding-2 | 22 | about 10 | 18 (rejected) | 4 |
| Gemma 3 12B (Ollama) · coding-2 | 15 | **about 11** | 2 (rejected) | 17 |

- **coding-1** let the 4B model code the context and quote the codebook's anchor example as evidence; the 12B model wrote a residual for almost every unit, as a summary.
- **coding-2** counts a code only with words from the unit (others are kept as "rejected"), forbids coding the context or the anchor examples, and limits the residual to material that fits no category.
- **Gemma 3 12B is usable, 4B is not:** 12B's codes were mostly right (the Zero-Knowledge-Proof flaws, the pressure on the Federal Chancellery, the National Council's decision, the 87 % survey, the referendum). Its errors break coding rules: "we tried to make our voice heard in the committee" coded as a parliamentary decision, a failed e-ID project as an e-voting flaw. 4B over-applies "trust in the state" to anything about the e-ID (11 units, most wrong).
- **Misses:** the e-voting moratorium initiative, the campaign after the referendum, and one unit each model could not answer readably (stored as failed).
- **Residuals point at real gaps** in the test codebook, useful for the inductive suggestions: the e-ID as a login versus for political participation, the state handing an official task to a consortium, requirements (secure and trustworthy). Some are still noise ("introduction to a topic").
- **Decision:** coding runs where the support check's judge runs, with its model, so the setup wizard's choice (12B where memory allows) applies to coding too.
- One run on one talk with a codebook written for the test: indicative only. Agreement with people (slice 5) is the real measure.

### Inductive suggestions (slice 3), 2026-12-02

The same 12B run's 17 residual notes gave five suggested categories in 148 s (report `2026-12-02-coding-check-ollama-gemma3-12b-segment-suggest-1.md`). Read against the talk:

- **Right on target:** "Outsourcing & State Function" (the state handing the e-ID to the Swiss Sign consortium), with a fitting anchor example, and "Government Action & Design" (what the federal government wants the e-ID to be, and the dispute about it).
- **Defensible:** "Parliamentary Process Details" (a predicted Council of States vote, how committees work); it overlaps with the existing "Parliamentary decision".
- **Weak:** "E-ID Functionality & History" mixes the e-ID for political participation with its history, and "Public & Political Support" rests on two thin notes. Its anchor example was the fragment "Wir hatten auch einige"; anchors under eight words now give way to the longest unit behind the suggestion.
- **Noise left out:** notes like "Introduction to a topic" did not become categories.
- Two of five clearly useful and one more worth a look: good as proposals for people to accept, edit or discard, which is all they are.

## Coding stability and the first end-to-end numbers (#53), 2026-12-02

From the analysis end-to-end test (`YAKHACK_E2E_ANALYSIS=1 scripts/e2e.sh -k analysis`): the German test conversation (9 short Common Voice sentences, YakHack transcript), Gemma 3 4B on the NPU, two test categories ("Frage", "Ärger über Technik") plus one added by hand.

- **Stability:** the same codebook version coded twice gave identical codes on every unit (kappa 1.0 for both categories that occurred; undefined for the one nobody applied). FastFlowLM at temperature 0 is deterministic, so with unchanged settings the run-to-run target (kappa ≥ 0.8) is met here; on real material it should be measured again.
- **Version 1 over-coded:** "Frage" on 7 of 9 sentences, statements included ("Den beiden Helden wehte ein bestialischer Gestank entgegen").
- **Version 2** (only a category added) coded 3 real questions and the complaint about updates and crashes as "Ärger über Technik"; it still missed "Wie viel sind die Dinger wert?". Too little material to say why the coding changed this much.
- The test's "people" are scripted, so its kappa against the AI means nothing; it checks that the CSV round trip keeps the codings (the two coders agree fully).
- **Prompt wording moves the 4B model a lot.** With prompt `coding-4` (the same rules, now after the editors' guidance and at the end of the prompt), version 1 coded "Frage" on 1 of 9 sentences instead of 7; three real questions were missed. Version 2, with the guidance "Nur eindeutige Fälle kodieren", coded no question at all, the complaint about updates correctly, and "Den beiden Helden wehte ein bestialischer Gestank entgegen" wrongly as "Alltag". The language setting worked: the AI's note came in German ("Alltagssituation mit Müllentsorgung."). Stability with unchanged settings stayed at 1.0. For real projects: compare runs before and after a prompt change (run comparison), and prefer the 12B judge model for coding.

## Calibration of self-ratings (accuracy plan, slice 6), 2026-12-04

Is a self-rating of 0.9 right 90 % of the time? `benchmarks/calibration.py` collects pairs of (self-rating, was the result right) from the negative control (run now with `--target`, or read from earlier reports with `--reports`) and from a project's exports with people's reviews (`--statements`, `--codings`). A rating may be shown as a probability only when, on at least 100 pairs, the expected calibration error (ECE) is at most 0.05 and every bin with 20 or more pairs has its mean rating inside the 95 % Wilson interval of its share right. Reports: `2026-12-04-calibration-reports.md` (from earlier reports) and `2026-12-04-calibration-npu.md`, `2026-12-04-calibration-12b.md` (run now on the reference transcripts).

First result, from the negative-control reports of 2026-12-01 (Swiss talk, AMI, Swiss talk through YakHack) and 2026-12-02 (AMI through YakHack, 20 words of context), 52 verdicts per judge:

| Judge | Ratings 0.9 or higher | Right among them (95 % CI) | Mean rating there | Brier | ECE | Gate |
|---|---|---|---|---|---|---|
| Gemma 3 4B (NPU) | 42 of 52 | 32, 76 % (61–87 %) | 0.92 | 0.190 | 0.182 | too few pairs |
| Gemma 3 12B (Ollama) | 51 of 52 | 49, 96 % (87–99 %) | 0.93 | 0.049 | 0.041 | too few pairs |

- **The 4B judge is overconfident:** its 0.9 and higher verdicts are right about three times in four, and 0.92 is outside their interval. Its number must not be read as a probability. A fresh run on the reference transcripts (26 planted statements) gave the same picture: 16 of 22 right at 0.9 or higher (73 %, 52–87 %), mean rating 0.92, ECE 0.219.
- **The 12B judge fits so far,** but 52 pairs are too few for the gate, and nearly all of its ratings are 0.9 or higher, so the rating barely separates good from bad verdicts. The fresh run (26 planted statements): 25 of 25 right at 0.9 or higher (mean rating 0.94, 95 % CI 87–100 %), its one lower rating (0.80) wrong; ECE 0.092 comes from that one verdict and from rating a little below its hit rate.
- **The planted set is too small for the gate on its own:** 26 statements on at most four transcripts give 52 pairs per judge, and the model is deterministic at temperature 0, so repeated runs add nothing. Reaching 100 pairs needs more planted statements or reviewed statements and codings from real projects.
- **Since then: 80 more planted statements** (2026-12-04), 106 in all (55 true, 51 false), so one run on the two reference transcripts gives 106 pairs per judge. The YakHack transcripts of the same recordings repeat the same statements, so their pairs are not independent of these. The figures in `runner/quality.py` stay those of the 26-statement runs until a new run is reported.
- Decision unchanged: self-ratings stay bands, never a probability.

### With 106 planted statements, 2026-12-04

Both judges on the two reference transcripts, 106 pairs each. Report: `2026-12-04-calibration-106.md`.

| Judge | Right | Ratings 0.9 or higher: right (95 % CI), mean rating | Lower ratings: right | Brier | ECE | Gate |
|---|---|---|---|---|---|---|
| Gemma 3 4B (NPU) | 94 of 106 | 73 of 84, 87 % (78–93 %), 0.91 | 21 of 22 (mean 0.68) | 0.120 | 0.093 | not calibrated |
| Gemma 3 12B (Ollama) | 104 of 106 | 103 of 104, 99 % (95–100 %), 0.92 | 1 of 2 (0.80) | 0.021 | 0.071 | not calibrated |

- **Neither judge's rating is a probability.** Both fail the gate on 106 pairs, so self-ratings stay bands.
- **The 12B judge understates itself:** at 0.92 it is right 99 % of the time, and 0.92 is below the interval. Its high band is safe to trust more than the number says, not less.
- **The 4B judge's high band fits on this larger set** (0.91 against 87 %), unlike on the first 26 statements (0.92 against 73 %), but its lower ratings say nothing: 21 of 22 verdicts rated below 0.9 were right, all 7 at 0.5 included. A low self-rating from the 4B judge is not a warning sign.
- **The rating barely separates right from wrong:** 79 % (4B) and 98 % (12B) of all ratings are 0.9 or higher. What tells readers how far to trust a check is the judge's measured accuracy, which the legends and the method appendix already show.
- Planted statements are not real ones; the same run on reviewed statements of a real project (`--statements`) would show whether this holds.

### Negative control with 106 planted statements, 2026-12-04

The same two judges on the reference transcripts with the 106 planted statements (55 true, 51 false). Report: `2026-12-04-judge-control.md`.

| Judge | Case | True supported | False caught |
|---|---|---|---|
| Gemma 3 4B (NPU) | Swiss talk | 26 of 26 | 18 of 27 |
| Gemma 3 4B (NPU) | AMI meeting | 29 of 29 | 21 of 24 |
| Gemma 3 12B (Ollama) | Swiss talk | 25 of 26 | 26 of 27 |
| Gemma 3 12B (Ollama) | AMI meeting | 29 of 29 | 24 of 24 |

- **Gemma 3 4B:** all 55 true statements kept, 39 of 51 false ones caught (76 %, against 74 % on the first 23). Below #51's gate of 80 %.
- **Gemma 3 12B:** 54 of 55 true kept, 50 of 51 false caught (98 %, against 91 %). It meets the gate; its price is one true statement rejected and about 4 to 7 times the time (449 s and 815 s against 123 s and 114 s).
- These figures replace the 26-statement ones in `runner/quality.py` (method appendix, setup wizard); the older ones stay listed there with their date.

