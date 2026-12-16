# Analysis projects and codebooks

Scientific analysis 3/5 (#52). An analysis project starts from a research question and a category system that its users own. The AI applies the categories and proposes new ones (later slices); it never changes them on its own. The model follows qualitative content analysis (Mayring, Kuckartz).

## Project

| Field | Meaning |
|---|---|
| `title`, `research_question` | Required. |
| `citation_style` | `apa` (APA 7, default) or `de` (German author-date), for exports. |
| `corpus` | `podcasts` (at least one), optional `episode_ids`, optional period `from` / `to` (dates). |
| `unit` | Unit of analysis: `segment` (a transcript segment), `passage` (a run of segments) or `turn` (one speaker's turn). |
| `context_unit` | How many units around a unit the coder reads, 0–10 (default 1). |
| `model` | Language model for coding; empty = the configured one. |

**Access** follows the podcasts' teams. A project is visible to whoever may see every podcast in its corpus; to anyone else it answers like an unknown project (404). Viewers read projects; editors create and change them, and only with podcasts they can see.

## Codebook: draft and versions

Each category has a `name` (unique in the codebook), a `definition`, an `anchor_example`, a `coding_rule` and an `origin`: `deductive` (from theory) or `inductive` (from the material). A category keeps its `id` across edits, so a rename is a changed name, not a removed and an added category.

- **Draft:** freely editable. Each save replaces the draft's categories.
- **Version:** freezing makes the draft the next numbered version (1, 2, …), with who froze it, when, and an optional note. Versions never change. Freezing needs at least one category, a definition for every category, and a change since the last version.
- Codings always name the version they used.

## Change history and diffs

Every change is recorded in the project's `history`: when, who, the action (`project.create`, `project.settings`, `codebook.draft`, `codebook.freeze`), a one-line summary, and the changes with their values before and after:

- settings: `{field, before, after}` per changed field;
- codebook: per category `added`, `changed` (with the changed fields before and after) or `removed`.

`GET …/diff?before=1&after=2` compares any two codebook states (version numbers or `draft`) category by category. The access log (`/audit`) also records each change, with the project's id.

**Concurrent edits:** every save may carry the `revision` the editor started from. If someone else saved in between, the save is refused with 409 instead of overwriting their change.

## AI coding (runs)

A coding run codes the whole corpus against one **frozen** codebook version, in the background (`runner/coding.py`):

- **Units** come from the transcripts as the project defines them: `segment`, `turn` (consecutive segments of one speaker) or `passage` (consecutive segments up to about 120 words). Episodes outside the corpus period, or not among its `episode_ids`, are left out; undated episodes count only when no period is set.
- **The coding model** runs where the support check's judge runs (`SUPPORT_CHECK_URL`, else the summary server), with the judge's model (`SUPPORT_CHECK_MODEL`) unless the project names a model on that server. Coding is careful classification like the check, and the setup wizard already picks the stronger model there (Gemma 3 12B where memory allows).
- **One request per unit**, at temperature 0, with the research question, every category (definition, anchor example, coding rule), the unit and `context_unit` units before and after as context. Several categories may apply. The model answers in JSON: per category the exact words of the unit that show it, and a confidence; plus a short `residual` when relevant material fits no category (the basis for inductive suggestions).
- **Stored per unit**, also when no category applies, since agreement needs the absences: categories with quote (marked when the words are not in the unit), confidence, speaker, time, episode, codebook version, model and prompt version (`coding-4`). An unreadable answer is stored as `failed`, not as "no category".
- **A model that does not answer stops the run:** when the first three units fail and none was coded, the run stops as `failed` with the model's error instead of failing every unit; resume it once the model answers again.
- **One active run per project.** A run that a restart interrupted reads as `interrupted` and can be resumed: units already coded are skipped. Runs can be cancelled.
- Coding shares the language model with summaries and chat; one run codes at a time per process. On the NPU a unit takes a few seconds, so an hour-long episode coded by segment takes roughly half an hour.

Storage: OpenSearch index `yakhack-codings`, one document per run and per coded unit.

## Inductive suggestions

Material that fits no category leads to proposed categories (`runner/suggestions.py`). The AI proposes; people decide.

1. After a run is done, `POST …/runs/{run}/suggestions` takes the run's residual notes (what each unit said about the research question that no category covered), numbered, in batches that fit the context. The model groups notes about the same thing and proposes a category per group: name, definition, coding rule, the notes it covers and the best example. Notes about introductions or filler are to be left out. With several batches, one more request merges the proposals.
2. YakHack keeps a proposal only with **at least two units** behind it and a name the codebook does not have yet, and takes the **anchor example from the transcript** (the chosen unit's own words), never from the model. Each suggestion lists its units with their notes and times.
3. **Accept** puts the category into the codebook draft as `inductive`, as proposed or with edited fields. **Discard** keeps it out, with an optional reason. Both are recorded in the project's history (`suggestion.accept`, `suggestion.discard`), and an accepted suggestion names the category it became.
4. **Recoding:** freezing a new version with `"start_run": true` codes the corpus again with it.

Asking again replaces the open suggestions of that run and keeps the decided ones. Suggestions use the coding model and server. Stored with the run in `yakhack-codings` (`doc_type` `suggestions`, prompt `suggest-2`).

## Agreement with people

How well the AI codes is measured against people (`runner/agreement.py`):

1. **Sample:** from a finished run, an editor draws a simple random sample of its coded units (default 50). The seed is stored, so the same sample can be drawn again.
2. **Blind coding:** reviewers and editors code the sample against the same codebook version, unit by unit, with each category's definition and coding rule beside the text, and without seeing the AI's codes. Several categories may apply; none is a valid answer. A sample can be coded in parts; the coding view continues where one stopped.
3. **CSV:** the sample downloads as a CSV file to fill in (one row per unit, one column per category, `1` or `x` where it applies). Importing it stores the codings under one's own name; editors can import a colleague's file under their name. Every row in the file counts as coded. A file with units outside the sample, columns that are not categories, or unclear marks is refused as a whole.
4. **Agreement:** per category, each person against the AI and, with several people, the people against each other, unit by unit as "applies / does not apply": Cohen's kappa with the counts behind it (both, only the first, only the second, neither) and Landis and Koch's words (above 0.6 substantial, above 0.8 almost perfect). Kappa is undefined when both say the same for every unit, e.g. a category nobody applied; few units with a category make it unstable. Units the AI could not code are left out of the comparisons with it. Every kappa carries a 95 % interval (`kappa_low`, `kappa_high`): a percentile bootstrap over the units, 2,000 draws of the four cell counts from a multinomial with a fixed seed, so the same codings give the same interval; draws where kappa is undefined are left out, and with more than a tenth of them undefined there is no interval. Next to it Krippendorff's alpha (`alpha`, nominal, two coders, no missing values), undefined when every value is the same. Run comparisons carry the same fields.

Categories whose kappa against any person is below **0.7** (#53's target) are flagged, with a note to sharpen the definition or coding rule, or add examples. Undefined kappas are not flagged. Reaching the target with the pilot project's people is phase 4's gate (#53).

## Review queue

People decide on the AI's codings (`runner/review.py`; "Review codings" under a finished run in the Coding tab). Per unit and category:

- **accepted:** the AI's code is right;
- **rejected:** it is wrong; a reason is required (why the category does not fit);
- **added:** the AI missed a category that applies; a reason helps.

A correction to another category is one rejection plus one addition. Each decision is stored with who made it and when. A new decision on the same unit replaces it, and the earlier one stays in the unit's review history. The unit's final categories are the AI's minus the rejected plus the added ones. The queue filters by category, episode and state (not reviewed, reviewed, accepted, corrected, rejected). "Lowest self-rating first" sorts by the lowest code confidence, and "also units without codes" shows units where a category may have been missed. Reviewers and editors decide; viewers see the decisions. Accepted codes and rejections with their reasons feed the next codebook version (see below). The web app shows each code's confidence as the model's self-rating with a band ("0.80 (high) self-rating"; high from 0.8, medium from 0.6), never as a percentage.

## Learning from decisions

A reviewed coding can teach the codebook (editors, in the review card: "use as example" / "use as counter-example"):

- an **accepted or added** category becomes an **example** of it: the AI's quote, or the unit's words when the AI did not code it;
- a **rejected** category becomes a **counter-example**, with the reviewer's reason.

Both go into the codebook draft (`examples`, `counter_examples` per category, with their source unit, reviewer and who added them; at most 50 each), are recorded in the history (`codebook.example`, `codebook.counter_example`), and can be removed in the codebook editor. Freezing the draft carries them into the version, and the coding prompt (`coding-4`) shows the newest three of each per category: "Also this category (confirmed by a reviewer)" and "NOT this category (rejected by a reviewer) … (because: …)". A unit is taken once per category and kind.

## Prompt templates

The Prompts tab shows what the AI is told, part by part: **fixed** (the rules on evidence and the answer format), **your guidance** and **from the project** (research question, codebook with its examples, the unit and its context). Editors can set:

- guidance for coding (e.g. how strict to be), up to 2,000 characters;
- guidance for suggested categories;
- the language of the AI's notes and suggestions.

The editors' guidance comes before the fixed rules, which close the prompt, so guidance cannot switch the evidence rules off; other fields are refused. The settings live in the codebook draft (`PUT …/prompt`), are recorded in the history (`prompt.settings`), are frozen with the next version (a prompt change alone is reason enough for a new version), and every run records the settings it used (`prompt_settings`, with prompt versions `coding-4`, `suggest-2`). `GET …/prompts?version=draft|n` returns the parts. The summary and fact-check prompts run per episode, not per project; they are shown read-only.

## Review of summary statements

The statements of an episode's AI summary (#51) can be reviewed on the episode page by reviewers and editors ("review" after each statement; `runner/statement_review.py`):

- **accepted:** its passages say this (a ✓ after the statement);
- **corrected:** right, but other passages show it: the reviewer picks 1–10 passages, which appear as green time chips;
- **rejected:** wrong or not supported, with a required reason. It **stays in the summary**, struck through and marked "rejected", so the record stays visible.

Each decision is kept with who and when; a new one replaces it, the earlier stays in the history. Each review stores the statement's wording: when the summary is written again, a review of an earlier wording is shown as such and marks nothing. API: `PUT /episodes/{episode}/statements/{n}/review` with `verdict`, `reason`, `segment_indices`; `GET /episodes/{episode}` returns each statement's `review`. Stored in the OpenSearch index `yakhack-statement-reviews`.

## Comparing runs

`GET …/compare?a={run}&b={run}` puts two finished runs side by side: which settings differ (codebook version, model, prompt version, unit, context), kappa per category between them over the units both coded (categories matched by id; one added or removed between versions shows on one side only), the share of units coded identically, and the units whose codes changed. Two runs with the same settings measure how stable the coding is: #53's target is kappa ≥ 0.8 per category. The web app compares any two finished runs in the Coding tab.


## Exports and citations

Two CSV files per project (`runner/export.py`), UTF-8 with a byte order mark; `delimiter=semicolon` for Excel with German settings:

- **Codings of a run** (`…/runs/{run}/export.csv`, "Codings as CSV" under a run): one row per coding with category, quote, speaker, episode, time, confidence and its band (`confidence_band`: high ≥ 0.8, medium ≥ 0.6, low; the model's rating of itself, not a probability), review state and reason, reviewer, whether it counts after review, codebook version, model, prompt version, the temperature the run recorded, and a citation. Categories a reviewer added are rows of their own (`origin` reviewer). Codes without evidence in their unit are left out, as they never counted.
- **Summary statements** (`…/statements.csv`, on the project page): one row per statement of the corpus' episodes, with its automatic check (`check`; `check_confidence` and `check_band`, the checking model's rating of itself; `quote_check` passed, failed or none; `invented_citations`, citation numbers that named no passage; `found_nearby`, passages within three of the cited ones that the check read and accepted; `judge_model` and `judge_prompt_version` from the episode's provenance), cited passages and quotes, its review, and a citation.

`quote_current` (codings) and `quotes_current` (statements) say whether the quoted passages are still in the current transcript word for word, near their time (`runner/current_quotes.py`). `no` means the recording was transcribed again since. For the quote audit of #51, export the statements and count the `no` rows.

**Citations** follow the project's `citation_style` (`runner/citations.py`): APA 7 (default; the project as author: "(Netzpolitik Podcast, 2019, 12:34)", reference "Netzpolitik Podcast. (2019, December 28). Title [Audio recording].") or a German author-date style ("(Netzpolitik Podcast 2019, Min. 12:34)", "Netzpolitik Podcast (28.12.2019): Title. Audioaufnahme."). Without a date: "n.d." or "o. J.". The date comes from the audio file's tags, or else the processing date, so check citations against the source's own listing before submission.

## REFI-QDA export

`GET …/runs/{run}/export.qdpx` ("For MAXQDA / ATLAS.ti (.qdpx)" under a finished run) exports the run as a REFI-QDA project (QDA-XML 1.0, the exchange format of MAXQDA, ATLAS.ti, NVivo and QualCoder; `runner/refi_qda.py`):

- one plain-text source per episode: a header with podcast and episode, then one line per segment, `[12:34] Speaker: text`;
- the run's codebook version: one code per category, with definition, coding rule, anchor example and origin in its description;
- one text selection per coded unit, spanning its segments' text, with one coding per category that **counts after review**: the AI's codes minus the rejected ones, plus the categories reviewers added. The selection's description keeps the AI's quotes and confidences. Units are placed by their words; one whose words a new transcription no longer has is left out, and the project description says how many;
- the AI (with its model) and the reviewers as the users who made the codings; the research question, codebook version, run, model and prompt in the project description.

GUIDs are derived from YakHack's ids, so exporting again gives the same ones. The file is validated against the REFI-QDA project schema in the tests (`tests/fixtures/refi_qda/Project-mrt2019.xsd`, MIT). Opening it in MAXQDA or ATLAS.ti has not been tried yet; QualCoder (free, open source) also imports REFI-QDA projects.

## Hypothesis checks

The Hypotheses tab tests a statement against the project's corpus (`runner/hypothesis.py`). YakHack never answers from the model's own knowledge, only from passages:

1. **Search:** the model writes up to five short search queries for both sides of the statement; the statement and each query search the corpus' segments (semantic search), and the results are pooled in turn (each search's best first) without duplicates, restricted to the project's episodes and period, up to 100 passages.
2. **Judge:** each passage on its own: supports, contradicts, neutral (on the topic, no side) or irrelevant, with the exact words that show it and a short reason. A judgement whose words are not in the passage counts as `no_evidence` and is not counted.
3. **Count:** supports / contradicts / neutral in all, per episode and per speaker.
4. **Summarise:** both sides, every sentence citing its passages; the sentences are checked against their passages like a summary's statements. **No verdict**: the counts and passages are the result.

Checks run in the background with the coding model and server, at temperature 0, prompt `hypothesis-3`. #54's target: the search finds at least 80 % of the passages people marked as relevant; passages the search does not return cannot be judged. The web app shows each side's share of the relevant passages found with a 95 % Wilson interval; it covers chance among the passages found, not what the search missed.

## Method appendix

`GET …/appendix.md?lang=en|de` ("Method appendix" on the project page) generates the project's method appendix as Markdown, in English or German, from what YakHack recorded; no language model writes it (`runner/appendix.py`):

- research question, corpus (podcasts, episodes, period), unit and context, and the approach (qualitative content analysis, evidence rule);
- every codebook version (date, who froze it, note) and the categories of the latest with definition, coding rule, anchor example and the number of examples and counter-examples from reviews, plus its prompt settings;
- every coding run with model, prompt version, units, failed units, date and YakHack version, and the temperature the runs recorded ("not recorded" for a run without it);
- the reviews per run and category (accepted, rejected, added);
- the agreement with people per sample and category (kappa with its 95 % interval, Krippendorff's alpha, counts), and the stability between the two newest runs with the same settings;
- **reliability of the automatic steps**: the transcription engines and languages of the corpus' recordings with YakHack's measured word error rates (read and spontaneous speech, with the material), speaker detection, the statements' check results and each checking model's negative control (true statements kept, planted false statements caught), the hypothesis checks with the note that their recall is not measured, and the limits of these figures. The figures come from `runner/quality.py`, a registry of measurements in `benchmarks/results/`; an engine or model without a measurement is "not measured", never estimated;
- the quality targets (kappa ≥ 0.7 with people, ≥ 0.8 between runs, evidence for every code) as met, missed (naming the categories) or not measured;
- references (Cohen 1960, Kuckartz 2018, Landis & Koch 1977, Mayring 2015).

Paste it into the thesis or convert it, e.g. `pandoc method-appendix.md -o method-appendix.docx`.

## API

| Method and path | Role | Purpose |
|---|---|---|
| `GET /analysis/projects` | viewer | Visible projects, most recently changed first |
| `POST /analysis/projects` | editor | Create (settings, optional first `categories`) |
| `GET /analysis/projects/{id}` | viewer | Project with draft, versions and history |
| `DELETE /analysis/projects/{id}` | editor | Delete the project with its runs, codings and suggestions (409 while a run is active) |
| `PATCH /analysis/projects/{id}` | editor | Change settings (`revision` optional) |
| `PUT /analysis/projects/{id}/codebook` | editor | Replace the draft's `categories` |
| `POST /analysis/projects/{id}/versions` | editor | Freeze the draft (`note` optional; `start_run: true` recodes with it) |
| `GET /analysis/projects/{id}/versions/{n}` | viewer | One frozen version |
| `GET /analysis/projects/{id}/diff?before=&after=` | viewer | Category changes between two states |
| `POST /analysis/projects/{id}/runs` | editor | Start coding with `{"version": n}` (202; 409 while another run is active) |
| `GET /analysis/projects/{id}/runs` | viewer | Runs, newest first |
| `GET /analysis/projects/{id}/runs/{run}` | viewer | Progress and units per category |
| `GET /analysis/projects/{id}/runs/{run}/units?category_id=&size=&offset=` | viewer | Coded units in transcript order |
| `POST /analysis/projects/{id}/runs/{run}/cancel` | editor | Stop a run |
| `POST /analysis/projects/{id}/runs/{run}/resume` | editor | Continue an interrupted or failed run |
| `POST /analysis/projects/{id}/runs/{run}/suggestions` | editor | Propose categories from the run's residual notes (202) |
| `GET /analysis/projects/{id}/runs/{run}/suggestions` | viewer | The suggestions and their status |
| `POST …/suggestions/{s}/accept` | editor | Into the draft, optionally with edited `name`, `definition`, `anchor_example`, `coding_rule` |
| `POST …/suggestions/{s}/discard` | editor | Leave out, with an optional `reason` |
| `POST …/runs/{run}/samples` | editor | Draw a sample: `{"size": 50, "seed": …}` |
| `GET …/runs/{run}/samples` | viewer | The run's samples |
| `GET …/samples/{m}` | viewer | Units (without the AI's codes), codebook version, your codings |
| `PUT …/samples/{m}/codings/{unit}` | reviewer | Your coding of one unit: `{"category_ids": […]}` |
| `GET …/samples/{m}/export.csv` | viewer | The sample to fill in, with your codings |
| `POST …/samples/{m}/import` | reviewer | A filled-in CSV (`file`; `coder` for someone else's, editor) |
| `GET …/samples/{m}/agreement` | viewer | Kappa per category with its 95 % interval (`kappa_low`, `kappa_high`) and Krippendorff's alpha (`alpha`), person against AI and people against each other |
| `GET …/runs/{run}/review?category_id=&episode_id=&state=&max_confidence=&include_uncoded=` | viewer | The review queue with decisions and a summary |
| `PUT …/runs/{run}/review/{unit}` | reviewer | Decide: `{"decisions": [{"category_id", "verdict": "accepted"/"rejected"/"added", "reason"}]}` |
| `POST …/runs/{run}/review/{unit}/learn` | editor | `{"category_id", "kind": "example"/"counter_example"}` into the draft |
| `GET /analysis/projects/{id}/compare?a={run}&b={run}` | viewer | Two runs side by side |
| `PUT /analysis/projects/{id}/prompt` | editor | `coding_guidance`, `suggestion_guidance`, `language` into the draft |
| `GET /analysis/projects/{id}/prompts?version=` | viewer | The prompts in parts: fixed, guidance, material; summary and check read-only |
| `GET …/runs/{run}/export.csv?delimiter=comma|semicolon` | viewer | The run's codings with review and citation |
| `GET /analysis/projects/{id}/statements.csv?delimiter=` | viewer | The corpus' summary statements with check, review and citation |
| `POST /analysis/projects/{id}/hypotheses` | editor | Check `{"statement"}` against the corpus (202) |
| `GET /analysis/projects/{id}/hypotheses` | viewer | The project's checks with their counts |
| `GET /analysis/projects/{id}/hypotheses/{h}` | viewer | One check: queries, judged passages, counts, summary |
| `GET …/runs/{run}/export.qdpx` | viewer | The run as a REFI-QDA project for MAXQDA, ATLAS.ti, NVivo, QualCoder |
| `GET /analysis/projects/{id}/appendix.md?lang=en\|de` | viewer | The method appendix as Markdown |

Storage: OpenSearch index `yakhack-analysis`, one document per project (`runner/analysis.py`).

End-to-end against the running stack and model: `YAKHACK_E2E_ANALYSIS=1 scripts/e2e.sh -k analysis` (`tests/e2e/test_analysis_flow.py`) uploads the German test conversation and takes a project through codebook, two coded versions, suggestions and history, then deletes it.

Check with a real model, without the stack: `benchmarks/coding_check.py` codes the Swiss test talk with a small codebook and writes every unit's codes for reading.
