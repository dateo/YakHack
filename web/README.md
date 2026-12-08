# YakHack web app

The YakHack interface for the dateo product family: podcasts, transcripts, questions with cited passages, and processing status. It replaces the OpenSearch Dashboards plugin. Built with React, shadcn/ui-style components and Lucide icons, themed only by dateo tokens.

## Run

```
npm install
YAKHACK_API=http://localhost:8000 npm run dev    # http://localhost:5173
```

The app calls `/api/*`. In development Vite forwards that to the FastAPI server (`YAKHACK_API`, default `http://localhost:8000`) without the `/api` prefix. In production, serve `dist/` behind a reverse proxy that does the same.

```
npm run build       # typecheck, production build into dist/
npm test            # unit tests (vitest)
```

## Design system

- The dateo tokens and the IBM Plex fonts come from the `@dateo/tokens` package (`src/styles/index.css` imports `@dateo/tokens/tokens.css`). To update them, raise its version in `package.json`.
- `src/styles/index.css` maps the dateo tokens to shadcn/ui's colour names (`primary` = `brand`, `background` = `bg-page`, …) and adds the dateo text styles as utilities (`type-page-title`, `type-label`, …).
- Logos come from `docs/brand/logo/` (see `docs/brand/README.md`); the sidebar uses the dark horizontal lockup and the favicon the app icon.
- Interface words follow the dateo voice and the YakHack vocabulary: podcasts, episodes, transcripts, segments, speakers, questions, sources, processing. Never embeddings, vectors, indexes or runners.

## Pages

| Route | Page | API |
| --- | --- | --- |
| `/ask` | Questions over the transcripts; each answer is an A2UI surface; scope in the URL (`?podcast=`, `&episode=`) | `POST /chat/stream`, `GET /podcasts` |
| `/ask/saved` | Saved answers: the readable ones, by project or only your own | `GET /chat/answers?podcast_name=&mine=` |
| `/ask/saved/:answerId` | One saved answer, drawn from the A2UI messages the server rebuilds; Delete for the asker and editors | `GET /chat/answers/{id}`, `DELETE /chat/answers/{id}` |
| `/podcasts` | Projects; Create project | `GET /podcasts`, `POST /podcasts` |
| `/podcasts/:podcast` | A project's recordings; Upload recordings, Settings, Teams | `GET /podcasts/{name}/episodes`, `POST /podcasts/{name}/episodes` |
| `/episodes/:id` | A recording: summary with checked statements, speakers and transcript; `?t=` jumps to a second; Process again, Delete | `GET /episodes/{id}`, `POST /episodes/{id}/reprocess`, `DELETE /episodes/{id}` |
| `/analysis`, `/analysis/:projectId`, `/analysis/:projectId/review/:runId` | Analyses: codebook, prompts, coding, hypotheses, history; the review queue | `/analysis/...` |
| `/questionnaires` | Questionnaires; New questionnaire opens the wizard | `/questionnaires/...` |
| `/processing` | Service health, current work, queue and live log | `GET /health/{opensearch,llm,seaweedfs}`, `GET /jobs`, `GET /logs/stream` |
| `/access-log` | Admins: who changed what, who was refused, who asked | `GET /audit` |

## A2UI answers

Answers arrive as [A2UI 1.0](https://a2ui.org/specification/v1.0-a2ui/) messages over server-sent events from `POST /chat/stream`. The server (`runner/a2ui.py`) lays out each answer from YakHack's answer catalog and binds every value to the data model; the language model only writes the answer text, which streams into `/answer`.

- `src/a2ui/catalog.tsx`: the catalog (`AnswerCard`, `StepLine`, `AnswerText` with citation buttons, `PassageList`, `Passage`, `FollowUpList`, `FollowUp`), styled with dateo tokens. Its id must match `CATALOG_ID` in `runner/a2ui.py`. Only this catalog is registered, so an answer can contain nothing else; messages are validated (`processMessagesWithErrors`) and text is rendered as text.
- `src/a2ui/stream.ts`: reads server-sent events from a POST (EventSource cannot POST).
- `src/a2ui/answer-surface.tsx`: one `MessageProcessor` per page, one surface per answer.
- Renderer: `@a2ui/react` and `@a2ui/web_core` 0.15.0, pinned; the Ask page and the renderer load as their own chunk.

Follow-ups:
- **Suggested questions:** after the answer, the server asks the model for up to three follow-up questions and sends them to `/followUps`. Each `FollowUp` declares the A2UI action `{"event": {"name": "ask", "context": {"question": {"@path": "text"}}}}`. The processor's action handler (`createAnswerProcessor(onAction)`) receives it, and the Ask page asks that question like a typed one. Unknown actions are ignored. If the model gives no usable suggestions, nothing is shown.
- **Conversation history:** each question sends the last three finished answers of the same scope as `history`. The server puts them before the passages in the prompt, without their old citations, and searches for the previous question together with the new one, so "and what did he say next?" finds the right passages. "New conversation" clears it.

To add a component: define its schema and view in the catalog, use it in `answer_layout` in `runner/a2ui.py`, and add it to the test in `src/a2ui/answer.test.tsx`.

## Sign-in

- `src/lib/auth.ts`: the OIDC client (`oidc-client-ts`, code flow with PKCE), the in-memory access token, and the role helpers. The API client (`src/lib/api.ts`), the event streams (`src/a2ui/stream.ts`) and uploads all send the token. A 401 ends the session.
- `src/components/auth.tsx`: `AuthProvider` gates the app (sign-in screen, "no access yet" screen, the callback at `/auth/callback`); `useAuth()` and `<RequireRole role="editor">` hide what a role may not do. The API enforces roles either way.
- The settings come from the API (`GET /api/auth/config`), so there is nothing to configure at build time. Roles and the local test users are described in `docs/technical/authentication.md` and `docs/technical/deployment.md`.

Not built yet: voice samples for speakers, transcript editing.
