# Student pilot: what it needs to deliver

The scientific analysis series (#50–#54) is built. Four of its quality targets can only be measured with real material and real people. A thesis-size student pilot project supplies them (decided 2026-12-01). This page lists what the pilot has to produce, so the measurements come out of the work the students do anyway.

## The project

- **One research question** that a thesis would ask, on **10–20 recordings** (5–15 hours of audio), coded by **segment** or **speaker turn**.
- **A codebook** of 5–10 deductive categories with definitions, coding rules and anchor examples, frozen as version 1 before the AI codes.
- **Coding with Gemma 3 12B** (the setup wizard's choice on a computer with enough memory). Plan the runs overnight.
- Run the whole path once: question → codebook → coding → review → suggestions → new version → hypotheses → export (guide: [analysis.md](./analysis.md)).

## Measurements and what to hand in

| Target | Issue | What the pilot does | What YakHack shows |
|---|---|---|---|
| AI and people agree: kappa ≥ 0.7 per category | #53 | Two students code the same **sample of 50–100 units** blind (web or CSV), each on their own | Kappa per category on the run, flags below 0.7; the method appendix states it |
| Coding is stable: kappa ≥ 0.8 between runs | #53 | Code the same frozen version **twice** with unchanged settings | Compare runs in the Coding tab; the method appendix states it |
| Hypothesis search finds ≥ 80 % of the relevant passages | #54 | For **one hypothesis**, the students list the relevant passages in 2–3 recordings *before* running the check (recording, time) | `benchmarks/hypothesis_recall.py` compares the list with what the check found |
| The REFI-QDA export opens in MAXQDA | #54 | Someone with MAXQDA (or ATLAS.ti) imports the `.qdpx` of a finished, reviewed run | Codes, coded passages and transcripts intact? A screenshot is enough |

**Blind** means: the students code the sample before they look at the AI's codes of those units, and on their own, not together. Disagreements between the two students are part of the result (people against people), not something to settle before.

### The list of relevant passages (recall)

Write it as a CSV with one row per passage that bears on the hypothesis, for or against, in the recordings you chose:

```
episode_id,time
3f9a…,12:34
3f9a…,15:02
```

`episode_id` is in the recording's address in YakHack (`/episodes/<episode_id>`); `time` as shown in the transcript (`mm:ss` or `h:mm:ss`). Make the list from the transcripts **before** running the hypothesis check, so the check cannot influence it. Then, with YakHack running and sign-in off (or a token in `YAKHACK_E2E_TOKEN`):

```
venv/bin/python benchmarks/hypothesis_recall.py --project <project id> --hypothesis <check id> --list relevant.csv
```

It prints how many listed passages the search returned (the 80 % target) and how many were also judged relevant.

## Afterwards

- The kappa figures and the method appendix go into #53 and #54; categories below a target are reported with the reason (#53 allows that).
- What did not work for the students goes into new issues.
