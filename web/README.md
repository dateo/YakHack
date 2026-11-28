# YakHack web app

The YakHack interface for the dateo product family: podcasts, transcripts, questions with cited passages, and processing status. It replaces the OpenSearch Dashboards plugin. Built with React, shadcn/ui-style components and Lucide icons, themed only by dateo tokens.

## Run

```
npm install
YAKHACK_API=http://localhost:8000 npm run dev    # http://localhost:5173
```

The app calls `/api/*`. In development Vite forwards that to the FastAPI server (`YAKHACK_API`, default `http://localhost:8000`) without the `/api` prefix. In production, serve `dist/` behind a reverse proxy that does the same.

```
npm run build       # tokens, typecheck, production build into dist/
npm test            # unit tests (vitest)
```

## Design system

- `design/dateo-tokens.json` is copied from the dateo design system. To update it, replace the file; `npm run tokens` regenerates `src/styles/tokens.css`. Never edit the generated CSS.
- `src/styles/index.css` maps the dateo tokens to shadcn/ui's colour names (`primary` = `brand`, `background` = `bg-page`, …) and adds the dateo text styles as utilities (`type-page-title`, `type-label`, …).
- Logos come from `docs/brand/logo/` (see `docs/brand/README.md`); the sidebar uses the dark horizontal lockup and the favicon the app icon.
- Interface words follow the dateo voice and the YakHack vocabulary: podcasts, episodes, transcripts, segments, speakers, questions, sources, processing. Never embeddings, vectors, indexes or runners.

## Pages

| Route | Page | API |
| --- | --- | --- |
| `/ask` | Questions over the transcripts; scope in the URL (`?podcast=`, `&episode=`) | `POST /chat`, `GET /podcasts` |
| `/podcasts` | Podcast list | `GET /podcasts` |
| `/podcasts/:podcast` | A podcast's episodes | `GET /podcasts/{name}/episodes` |
| `/episodes/:id` | Summary, speakers and transcript; `?t=` jumps to a second | `GET /episodes/{id}` |
| `/processing` | Service health and current work | `GET /health/{opensearch,llm,seaweedfs}`, `GET /status` |

Not built yet: sign-in (Keycloak), upload, transcript editing, speakers, and answers rendered as A2UI surfaces.
