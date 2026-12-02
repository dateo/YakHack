# Analysis projects and codebooks

Scientific analysis 3/5 (#52). An analysis project starts from a research question and a category system that its users own. The AI applies the categories and proposes new ones (later slices); it never changes them on its own. The model follows qualitative content analysis (Mayring, Kuckartz).

## Project

| Field | Meaning |
|---|---|
| `title`, `research_question` | Required. |
| `corpus` | `podcasts` (at least one), optional `episode_ids`, optional period `from` / `to` (dates). |
| `unit` | Unit of analysis: `segment` (a transcript segment), `passage` (a run of segments) or `turn` (one speaker's turn). |
| `context_unit` | How many units around a unit the coder reads, 0–10 (default 1). |
| `model` | Language model for coding; empty = the configured one. |

**Access** follows the podcasts' teams. A project is visible to whoever may see every podcast in its corpus; to anyone else it answers like an unknown project (404). Viewers read projects; editors create and change them, and only with podcasts they can see.

## Codebook: draft and versions

Each category has a `name` (unique in the codebook), a `definition`, an `anchor_example`, a `coding_rule` and an `origin`: `deductive` (from theory) or `inductive` (from the material). A category keeps its `id` across edits, so a rename is a changed name, not a removed and an added category.

- **Draft:** freely editable. Each save replaces the draft's categories.
- **Version:** freezing makes the draft the next numbered version (1, 2, …), with who froze it, when, and an optional note. Versions never change. Freezing needs at least one category, a definition for every category, and a change since the last version.
- Codings (next slice) always name the version they used.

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
- **Stored per unit**, also when no category applies, since agreement needs the absences: categories with quote (marked when the words are not in the unit), confidence, speaker, time, episode, codebook version, model and prompt version (`coding-2`). An unreadable answer is stored as `failed`, not as "no category".
- **One active run per project.** A run that a restart interrupted reads as `interrupted` and can be resumed: units already coded are skipped. Runs can be cancelled.
- Coding shares the language model with summaries and chat; one run codes at a time per process. On the NPU a unit takes a few seconds, so an hour-long episode coded by segment takes roughly half an hour.

Storage: OpenSearch index `yakhack-codings`, one document per run and per coded unit.

## Inductive suggestions

Material that fits no category leads to proposed categories (`runner/suggestions.py`). The AI proposes; people decide.

1. After a run is done, `POST …/runs/{run}/suggestions` takes the run's residual notes (what each unit said about the research question that no category covered), numbered, in batches that fit the context. The model groups notes about the same thing and proposes a category per group: name, definition, coding rule, the notes it covers and the best example. Notes about introductions or filler are to be left out. With several batches, one more request merges the proposals.
2. YakHack keeps a proposal only with **at least two units** behind it and a name the codebook does not have yet, and takes the **anchor example from the transcript** (the chosen unit's own words), never from the model. Each suggestion lists its units with their notes and times.
3. **Accept** puts the category into the codebook draft as `inductive`, as proposed or with edited fields. **Discard** keeps it out, with an optional reason. Both are recorded in the project's history (`suggestion.accept`, `suggestion.discard`), and an accepted suggestion names the category it became.
4. **Recoding:** freezing a new version with `"start_run": true` codes the corpus again with it.

Asking again replaces the open suggestions of that run and keeps the decided ones. Suggestions use the coding model and server. Stored with the run in `yakhack-codings` (`doc_type` `suggestions`, prompt `suggest-1`).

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

Storage: OpenSearch index `yakhack-analysis`, one document per project (`runner/analysis.py`).

End-to-end against the running stack and model: `YAKHACK_E2E_ANALYSIS=1 scripts/e2e.sh -k analysis` (`tests/e2e/test_analysis_flow.py`) uploads the German test conversation and takes a project through codebook, two coded versions, suggestions and history, then deletes it.

Check with a real model, without the stack: `benchmarks/coding_check.py` codes the Swiss test talk with a small codebook and writes every unit's codes for reading.
