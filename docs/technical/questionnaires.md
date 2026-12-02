# Questionnaires (#85)

`runner/questionnaires.py` stores one document per questionnaire in the OpenSearch index `yakhack-questionnaires`. Its routes are in `api_server.py`, and the web page is `web/src/pages/questionnaires.tsx`.

## Document

| Field | Meaning |
|---|---|
| `questionnaire_id` | `qn` + 12 hex characters |
| `podcast_name` | The owning podcast. Access follows its teams (`runner/access.py`). It never changes. |
| `episode_ids` | Optional. Limits the questionnaire to some of the podcast's episodes; the API checks that each one belongs to the podcast. |
| `title`, `description` | Up to 200 and 4,000 characters |
| `questions` | The current version's questions: `question_id`, `text`, `kind` (`text`, `single`, `multiple`, `scale`), `required`; `options` (2–20) for choices; `low_label` and `high_label` for the 1–5 scale |
| `version`, `versions` | The current version number, and the earlier, answered versions with their questions |
| `answers` | Answers per version (`{"1": 12}`). Slice 2 maintains these counts. |
| `revision`, `history` | Optimistic locking (409 on an outdated revision), plus who changed what and when |

Changing the questions keeps the version number while the current version has no answers. Once it has answers, the old questions are archived in `versions` and `version` goes up by one. `question_id` survives edits, so answers stay attached to their question.

## API

| Method and path | Role | |
|---|---|---|
| `GET /questionnaires?podcast=` | viewer | Summaries of visible questionnaires, newest change first |
| `POST /questionnaires` | editor | `podcast_name`, `title`, `description`, `episode_ids`, `questions` |
| `GET /questionnaires/{id}` | viewer | The whole document |
| `PUT /questionnaires/{id}` | editor | Fields left out stay. `revision` is checked. `podcast_name` cannot change. |
| `DELETE /questionnaires/{id}` | editor | |

Questionnaires of other teams' podcasts answer 404, the same as unknown ones. Changes are written to the access log as `questionnaire.create`, `questionnaire.update` and `questionnaire.delete`.
