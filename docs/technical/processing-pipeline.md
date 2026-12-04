# Processing Pipeline

## Pipeline Stages

An upload is processed by `main.process`; a re-run ("Process again") by `process_file_force` in `api_server.py`, which keeps the recording's id and overwrites it. Both run these steps:

1. **Download**: read the audio from storage into a temporary folder, and extract its metadata (title, date, project from the folder name). `main.process` skips a recording that is already indexed.
2. **Transcription**: the project's engine (`runner/asr_engines.py`): WhisperX, Parakeet, or Whisper on the NPU through FastFlowLM. With `auto`, the language decides. Speakers are separated (pyannote diarization) unless the project has **Several speakers** off.
3. **Speaker naming**: voices are matched to the regular speakers' voice samples (`main.speaker_identities`). Everyone else is a guest. Without naming, speakers are labelled Speaker 1, Speaker 2 and so on.
4. **Post-processing**: cleanup and merging of segments and speaker labels.
5. **Categorisation and summary** (for uploads when **Write a summary** is on; re-runs always write one): genre and topics, the summary with its statements, and a summary per speaker. Each statement is checked against its cited passages (`runner/statements.py`; `SUPPORT_CHECK=off` turns this off).
6. **Provenance**: model, prompt version and settings of each result (`runner/provenance.py`).
7. **Indexing**: the episode document is stored in `yakhack_index`; then the segments are embedded and indexed as segment documents (`runner/segment_index.py`).

## Flow

```mermaid
flowchart LR
    Upload --> API
    API --> Storage[Audio storage]
    API --> Queue[Job queue in memory]
    Queue --> Process[main.process]
    Storage --> Process
    Process --> Transcription
    Transcription --> Speakers[Speaker naming]
    Speakers --> Summary[Categorisation, summary, check]
    Summary --> Provenance
    Provenance --> Episode[Episode document]
    Episode --> Embedding[Segment embeddings]
    Embedding --> OpenSearch
```

## Pipeline Rules

- `text_current` is the source for embeddings
- Embeddings are stored per segment
- Embeddings are made when a recording is processed or processed again; transcripts cannot be edited yet
- Embeddings are generated in batches
- Model loading should happen once per process where possible
- If the segments fail to index, the job still succeeds: the episode document is stored, and `migrations/002_backfill_segment_documents.py` adds the segments later

## Processing States

Uploads and re-runs are jobs in the API's in-memory queue (`runner/jobs.py`). One worker runs them one after another. A job is in one of these states:

- queued
- processing
- done
- failed

The queue lives in memory: queued jobs and their history are lost when the API restarts. The audio stays in storage. `GET /jobs` lists the jobs.

## Implementation Notes

`runner/pipeline.py` holds an older modular pipeline (transcription, embedding, indexing, schema file). The API and `main.py` do not use it.

Transcription, segmentation, embedding, and indexing should remain separate concerns to reduce duplicate logic and allow isolated testing.
