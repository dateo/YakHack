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

`scripts/docs_demo/screenshots.py` takes every screenshot with Playwright, at 1440 × 900, from a fresh demo, and writes them into `docs/user/images`. It hides the yellow "Sign-in is off" banner (it belongs to the demo, not to the page being shown) and moves the mouse out of the way.

```
pip install playwright && playwright install chromium
python scripts/docs_demo/screenshots.py                  # all steps; --base, --out, or step names to limit it
```

The steps change the demo's data (two questions asked, an answer replaced, codebook version 1 frozen and coded), so start each full run from a freshly started demo. The access log is taken last, so it shows those steps.

| Image | Page and state |
|---|---|
| `projects-list.png`, `project-create.png` | Projects; Create project filled in (Wirtschaft vor Ort, team newsroom), not saved |
| `project-recordings.png`, `upload-recordings.png`, `project-settings.png`, `project-teams.png` | Stadtfunk's page and its three forms |
| `recording-page.png`, `statement-review.png`, `how-this-was-made.png` | Folge 12 with How to read the checks opened; review of the fourth statement; How this was made opened |
| `ask-answer.png` | Ask, about Stadtfunk: "Was kosten die neuen Radwege, und was fällt dafür weg?" |
| `ask-questionnaire-answer.png` | Ask, about Stadtfunk, new conversation: "Über welche Themen sollen wir mehr Folgen machen?" |
| `saved-answers.png`, `saved-answer.png` | Saved answers after the two questions; the first question opened |
| `questionnaires-list.png`, `questionnaire-questions.png` | Questionnaires; the questionnaire opened for editing |
| `questionnaire-answer.png`, `questionnaire-results.png` | the local admin's seeded answer withdrawn, the form filled anew; then Send answer and Results |
| `questionnaire-wizard-start.png`, `questionnaire-wizard-try.png` | New questionnaire for Stadtfunk ("Nach dem Interview"): step Start from; step Try it with the session feedback template |
| `analysis-projects.png`, `analysis-codebook.png` | Analysis; the analysis's codebook |
| `analysis-coding.png`, `analysis-review.png` | after Freeze version 1 with Code the corpus ticked: the Coding tab; Review codings |
| `processing.png`, `access-log.png` | Processing; Access log after all the steps above |

The bag-of-words embedding finds passages by shared words, so a question finds what it shares words with: keep the questions above, or add an entry to `CHAT_ANSWERS` in `demo_data.py` for a new one.
