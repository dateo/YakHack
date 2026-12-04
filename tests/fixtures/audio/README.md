# Test conversations

Short multi-speaker recordings with a known transcript and known speaker turns, for the end-to-end test in `tests/e2e/`.

Each `conversation-<lang>.mp3` is built from Mozilla Common Voice clips (CC0): a few volunteers' sentences alternated with short pauses. Next to it, `conversation-<lang>.json` holds the reference: speakers, and per segment the speaker, start, end, text and source clip. `LICENSES.md` lists every clip and is regenerated on each build.

## Build them

1. Sign in to the [Mozilla Data Collective](https://mozilladatacollective.com) and download a Common Voice Scripted Speech release for German and for English. Use only datasets whose licence field says CC0 1.0. Extract each, so that a folder with `validated.tsv` and `clips/` exists.
2. From the repo root (needs ffmpeg):

```
venv/bin/python scripts/build_test_conversations.py --cv-dir <path>/cv-corpus-<version>/de
venv/bin/python scripts/build_test_conversations.py --cv-dir <path>/cv-corpus-<version>/en
```

Language and release are detected from the download; `--lang` and `--corpus` override them. The same release and `--seed` always give the same files. Commit the `.mp3`, `.json` and `LICENSES.md`.

## Larger recordings

`scripts/fetch_test_audio.py` downloads an AMI meeting (CC BY 4.0, English, four speakers, with reference) and a scene of the German multi-reader LibriVox "Faust I" (public domain) into `data/test-audio/`, which git ignores.
