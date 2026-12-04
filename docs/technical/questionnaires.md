# Questionnaires (#85)

`runner/questionnaires.py` stores one document per questionnaire in the OpenSearch index `yakhack-questionnaires`. Its routes are in `api_server.py`, and the web page is `web/src/pages/questionnaires.tsx`. New questionnaires are made in a six-step wizard, `web/src/pages/questionnaire-wizard.tsx`, whose steps, starter templates and checks are in `web/src/lib/questionnaire-wizard.ts`.

## Document

| Field | Meaning |
|---|---|
| `questionnaire_id` | `qn` + 12 hex characters |
| `podcast_name` | The owning podcast. Access follows its teams (`runner/access.py`). It never changes. |
| `episode_ids` | Optional. Limits the questionnaire to some of the podcast's episodes; the API checks that each one belongs to the podcast. |
| `title`, `description` | Up to 200 and 4,000 characters |
| `questions` | The current version's questions: `question_id`, `text`, `kind` (`text`, `single`, `multiple`, `scale`), `required`; `options` (2–20) for choices; `low_label` and `high_label` for the 1–5 scale |
| `version`, `versions` | The current version number, and the earlier, answered versions with their questions |
| `answers` | Answers per version (`{"1": 12}`), counted from the answer index on every read |
| `results_published` | Viewers see the results only when this is true; editors set it with `PUT` |
| `revision`, `history` | Optimistic locking (409 on an outdated revision), plus who changed what and when |

Changing the questions keeps the version number while the current version has no answers. Once it has answers, the old questions are archived in `versions` and `version` goes up by one. `question_id` survives edits, so answers stay attached to their question.

## API

| Method and path | Role | |
|---|---|---|
| `GET /questionnaires?podcast=` | viewer | Summaries of visible questionnaires, newest change first |
| `POST /questionnaires` | editor | `podcast_name`, `title`, `description`, `episode_ids`, `questions` |
| `GET /questionnaires/{id}` | viewer | The whole document |
| `PUT /questionnaires/{id}` | editor | Fields left out stay. `revision` is checked. `podcast_name` cannot change. |
| `DELETE /questionnaires/{id}` | editor | Deletes its answers too |
| `POST /questionnaires/feedback/rebuild` | admin | Indexes every free-text answer for the chat again (see below) |
| `PUT /questionnaires/{id}/answer` | viewer | Your answer to the current version: `revision` (409 if the questionnaire changed since), `episode_id`, `values` |
| `GET /questionnaires/{id}/answer?episode_id=` | viewer | Your answer to the current version, or `null` |
| `DELETE /questionnaires/{id}/answer?episode_id=` | viewer | Withdraw your answer |
| `GET /questionnaires/{id}/results?version=&episode_id=` | viewer (once published), reviewer | Counts per question for one version (default: current); names nobody |
| `GET /questionnaires/{id}/answers?version=&episode_id=` | reviewer | Every answer with respondent and time |
| `GET /questionnaires/{id}/answers.csv?version=&episode_id=&delimiter=` | reviewer | One row per answer, one column per question; `comma` or `semicolon` |

Questionnaires of other teams' podcasts answer 404, the same as unknown ones. Changes are written to the access log as `questionnaire.create`, `.update`, `.delete`, `.answer`, `.withdraw` and `.feedback_rebuild`.

## Answers (slice 2)

`runner/questionnaire_answers.py` keeps answers in the index `yakhack-questionnaire-answers`. Only signed-in users who may see the podcast answer (decided 2026-12-02).

- **Document:** `answer_id`, `questionnaire_id`, `podcast_name`, `version`, `episode_id`, `respondent` (username), `answered_at`, and `values` (question_id to answer).
- **One answer per person, version and episode.** The `answer_id` is a hash of these four, so answering again replaces the earlier answer.
- **Values are checked against the current version's questions:**
  - text: up to 4,000 characters;
  - single choice: one of the options;
  - multiple choice: a subset, stored in the questionnaire's order;
  - scale: an integer from 1 to 5.

  Empty answers are left out, required questions must be answered, and an answer that is empty overall is refused.
- **Episodes:** a questionnaire limited to episodes needs one of them; one about the whole podcast takes none.
- **Counts:** a terms aggregation on `questionnaire_id` and `version`. `Questionnaires` fills them into `answers`, so a change to answered questions starts a new version.

## Results (slice 3)

`runner/questionnaire_results.py` builds both outputs from the answers of one version, which `QuestionnaireAnswers.answers_of` reads (at most 10,000 per request):

- **`results()`:** for each question, how many answered it, plus option counts, the scale distribution and mean, or the free texts. It names nobody.
- **`answers_csv()`:** UTF-8 with a byte order mark. A cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading `'` (CSV formula injection), because answers come from other people.

## Answers in the chat (slice 4)

`runner/questionnaire_feedback.py` keeps a copy of every free-text answer in the index `yakhack-questionnaire-feedback`.

- **Document:** one per answered free-text question, with the question, the questionnaire, its version, the podcast and the episode. It stores no respondent.
- **Embedding:** "question\nanswer", with the transcripts' model (`all-MiniLM-L6-v2`, normalised; `knn_vector` with inner product), so its scores compare with transcript segments.
- **Kept in step by the answer routes:** answering replaces the answer's documents, and withdrawing or deleting the questionnaire removes them. If this copy fails, the failure is logged; the answer itself is kept.

The chat (`POST /chat`, `/chat/stream`) passes `questionnaire_ids` to `ChatRetriever.retrieve`: the questionnaires with answers that the person may see results of (`_chat_questionnaires`). The feedback search takes up to 3 answers within the chat's podcast or episode scope. `merge()` ranks them with the transcript segments by score and keeps the best transcript segment.

- **Labelling:** passages from questionnaires carry `kind: "questionnaire_answer"`, `question`, `questionnaire_id` and `questionnaire_title`. The prompt (`chat-3`) heads them "Questionnaire answer" and tells the model to say so when it uses one. The web Passage component shows them without an audio link.
- **Note in code:** the model does not reliably say so (seen with Gemma 3 4B), so `questionnaire_note()` (runner/chat_context.py) adds a line under the answer naming the cited [n] that are questionnaire answers, in German for a German question (a stop-word heuristic), else in English. `ChatAnswerer.answer()` and `ChatService.ask_stream` append it after the model has answered; the support check (#51) still runs on the model's own words.
- **Rebuild:** `POST /questionnaires/feedback/rebuild` (admin) indexes every stored free-text answer again, each with the questions of the version it answered (`rebuild()`), and returns `{"questionnaires", "answers", "indexed"}`. It replaces what is there, so running it twice is safe. Run it once for answers stored before this slice, or after the index was lost:

  ```
  curl -X POST http://localhost:8000/questionnaires/feedback/rebuild   # with AUTH_MODE=off; else add an admin's bearer token
  ```
