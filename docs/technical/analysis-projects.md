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

## API

| Method and path | Role | Purpose |
|---|---|---|
| `GET /analysis/projects` | viewer | Visible projects, most recently changed first |
| `POST /analysis/projects` | editor | Create (settings, optional first `categories`) |
| `GET /analysis/projects/{id}` | viewer | Project with draft, versions and history |
| `PATCH /analysis/projects/{id}` | editor | Change settings (`revision` optional) |
| `PUT /analysis/projects/{id}/codebook` | editor | Replace the draft's `categories` |
| `POST /analysis/projects/{id}/versions` | editor | Freeze the draft (`note` optional) |
| `GET /analysis/projects/{id}/versions/{n}` | viewer | One frozen version |
| `GET /analysis/projects/{id}/diff?before=&after=` | viewer | Category changes between two states |

Storage: OpenSearch index `yakhack-analysis`, one document per project (`runner/analysis.py`).
