<p align="center">
  <a href="https://github.com/dateo/YakHack">
    <img src="docs/brand/logo/yakhack-horizontal-by-dateo-light.svg" alt="YakHack by dateo" width="360">
  </a>
</p>

# YakHack

YakHack transcribes podcast episodes, separates the speakers and summarizes them with WhisperX, pyannote and Ollama, and indexes the results in OpenSearch. The audio stays in SeaweedFS, and an HTTP API on port 8000 finds new episodes, processes them and reports the state of every service. It is built for researchers, podcast producers and anyone who needs to search what was said, and by whom, across many hours of audio.

## What does it do?

- **Transcription**: WhisperX turns the audio into text with word timings.
- **Speaker separation**: pyannote separates the speakers; voice samples of a podcast's regular speakers put names on them.
- **Summaries and categories**: a language model in Ollama (Mistral by default) writes an episode summary and per-speaker summaries, and picks genre, topics and public figures.
- **Search**: each episode becomes one document in OpenSearch, ready for full-text search and dashboards.
- **Storage**: the audio files and media stay in SeaweedFS.
- **Hardware detection**: YakHack picks CPU or CUDA and sizes the batches for it.

The [architecture](docs/architecture.md) shows how the parts fit together.

## What does the name mean?

**Yak** as in yapping, endless chatter, and **Hack** as in hacking through it: YakHack cuts through hours of talk to the parts worth reading.

## Quick start

You need Docker, a Hugging Face token with access to [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1), and for speed an NVIDIA GPU.

```bash
git clone https://github.com/dateo/YakHack.git
cd YakHack
pip install -r requirements.txt
cp .env.example .env            # add your Hugging Face token and the service endpoints
(cd docker && ./generate-config.sh)   # random secrets for SeaweedFS and OpenSearch, never committed
docker compose -f docker/docker-compose.yml up -d
python api_server.py --host 0.0.0.0 --port 8000
curl http://localhost:8000/health
```

Then upload MP3 files into the SeaweedFS bucket `yakhack`, one folder per podcast, and start a scan with `curl -X POST http://localhost:8000/scan`. The full guide, with the GPU setup, is [How do I install and run YakHack?](docs/install.md).

## Documentation

The [documentation](docs/index.md) covers:

- [How do I install and run YakHack?](docs/install.md): prerequisites, installation, Docker Compose, processing episodes, podcast entries, local development.
- [Architecture](docs/architecture.md): the parts and what happens to one episode.
- [API reference](docs/api.md): every request of the API server.
- [OpenSearch ML](docs/opensearch-ml.md): registering and deploying the embedding model.
- [Web interface](docs/web-interface.md) and [Roadmap](docs/roadmap.md).

## Where is the web interface?

Everything on `main` is in this repository: the processing pipeline, the API server, the Docker setup and the documentation. The web interface that earlier versions of this README showed on port 3000 is not published in any repository. A new web app is developed on the [`dev` branch](https://github.com/dateo/YakHack/tree/dev) of this repository, in `web/`.

## Reporting bugs and security problems

- **Bugs**: open an issue with the [bug report template](https://github.com/dateo/YakHack/issues/new?template=bug_report.yml).
- **Security problems**: report them privately, see [SECURITY.md](SECURITY.md).
- **Contributing**: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Acknowledgments

- [WhisperX](https://github.com/m-bain/whisperX) for speech recognition
- [pyannote](https://huggingface.co/pyannote/speaker-diarization-3.1) for speaker diarization
- [Ollama](https://ollama.com) for summaries
- [OpenSearch](https://opensearch.org) for storage and search
- [SeaweedFS](https://github.com/seaweedfs/seaweedfs) for file storage
- [FFmpeg](https://ffmpeg.org) for audio decoding

## License

YakHack is licensed under the [Apache License, Version 2.0](LICENSE).
Copyright 2025-2026 Noah Zeumer; see [NOTICE](NOTICE).

Third-party dependencies (see `requirements.txt` and the Docker images) keep their own licences.
