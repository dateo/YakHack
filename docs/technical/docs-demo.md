# Docs demo and screenshots

The screenshots in `docs/user/images` come from YakHack running with made-up demo data, so they show no real podcasts, people or third-party audio. `scripts/docs_demo/` starts that demo without Docker.

## What it is

`scripts/docs_demo/run.py` runs the real API and web app (`api_server.server`, serving `web/dist`) with sign-in off, and replaces four services:

| Real | In the demo |
|---|---|
| OpenSearch | `fake_opensearch.py`: in memory; answers the queries YakHack sends (term, terms, ids, range, exists, bool, knn with filter; sort, `search_after`, `_source`; the aggregations terms, composite, top_hits, max) |
| all-MiniLM-L6-v2 | a bag-of-words embedding (`FakeEmbeddingModel`): similar words give similar vectors, but it is not semantic |
| the language model | `fake_llm.py`, an OpenAI-compatible server on port+1 that recognises YakHack's prompts (chat answer, follow-ups, support check, summary, coding) and answers from `demo_data.py` |
| SeaweedFS | `DemoStorage` in `run.py`: knows the demo files' names, holds no audio |

`demo_data.py` holds the content: two podcasts (*Stadtfunk*, German; *Lab Notes*, English), three episodes with transcripts and summaries, a questionnaire with three answers, and an analysis project with a three-category codebook. Every person and quote in it is invented.

On start, `run.py` stores the episodes the way processing does (`summarize_episode_with_statements` with the fake model, so the summaries carry real checked statements; `insert_segment` and `index_result_segments_logged`), and creates the podcasts, the questionnaire and the project through the API. Uploads run through the real job queue, whose processor here only names the stored episode.

Not for real data: everything is in memory and gone when the process ends. Playing audio and processing new uploads do not work.

## Run it

```
scripts/build-web.sh                       # or: cd web && npx vite build
venv/bin/python scripts/docs_demo/run.py   # http://localhost:8010; --port to change
```

It needs the API's Python packages (the `venv`) and uvicorn. `DEMO_SITE` adds further site-packages folders, separated by `:`, for an environment that lacks some. It prints `YakHack demo on …` when the data is in.

## Retake the screenshots

The screenshots are 1440 × 900, taken with Playwright in a browser that can reach the demo. Before each one, hide the yellow "Sign-in is off" banner (it belongs to the demo, not to the page being shown) and move the mouse out of the way.

| Image | Page and state |
|---|---|
| `ask-answer.png` | Ask, about Stadtfunk: "Was kosten die neuen Radwege, und was fällt dafür weg?" |
| `ask-questionnaire-answer.png` | Ask, about Stadtfunk, new conversation: "Über welche Themen sollen wir mehr Folgen machen?" |
| `podcasts-list.png`, `podcast-create.png` | Podcasts; Create podcast filled in (Wirtschaft vor Ort, team newsroom), not saved |
| `podcast-episodes.png`, `upload-episodes.png`, `podcast-settings.png`, `podcast-teams.png` | Stadtfunk's page and its three forms |
| `episode-page.png`, `statement-review.png`, `how-this-was-made.png` | Folge 12; review of the fourth statement; How this was made opened |
| `processing.png`, `access-log.png` | Processing after start; Access log after the steps above and below |
| `questionnaires-list.png`, `questionnaire-questions.png` | Questionnaires; the questionnaire opened, scrolled to question 1 |
| `questionnaire-answer.png`, `questionnaire-results.png` | the local admin's seeded answer withdrawn, the form filled anew; then Send answer and Results |
| `analysis-projects.png`, `analysis-codebook.png` | Analysis; the project's codebook |
| `analysis-coding.png`, `analysis-review.png` | after Freeze version 1 and Code the corpus; Review codings |

The bag-of-words embedding finds passages by shared words, so a question finds what it shares words with: keep the questions above, or add an entry to `CHAT_ANSWERS` in `demo_data.py` for a new one.
