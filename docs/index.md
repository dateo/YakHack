---
okf_version: "0.2"
---

# YakHack documentation

Documentation of YakHack, a dateo project that transcribes podcast episodes, separates the
speakers and summarizes them with WhisperX, pyannote and Ollama, and indexes the results in
OpenSearch; the audio is kept in SeaweedFS. Start with [How do I install and run
YakHack?](install.md) or the [architecture](architecture.md).

* [How do I install and run YakHack?](install.md) - Prerequisites, the Python install, generated secrets, the Docker Compose stack, processing episodes, podcast entries and a local development setup.
* [Architecture](architecture.md) - How YakHack turns a podcast episode into a searchable document: SeaweedFS for audio, WhisperX and pyannote for words and speakers, Ollama for summaries and OpenSearch for the results.
* [API reference](api.md) - The HTTP API of the YakHack API server on port 8000: health checks, hardware, processing and scanning, status and logs, configuration, models and errors.
* [How do I prepare OpenSearch ML for embeddings?](opensearch-ml.md) - Register the all-MiniLM-L6-v2 sentence transformer in OpenSearch ML Commons, wait for the task and deploy the model on the ML node.
* [Web interface](web-interface.md) - What the earlier YakHack web interface on port 3000 showed: podcasts, episode tables and charts, and an episode view with audio, summary, transcript and charts.
* [Roadmap](roadmap.md) - What version 1.3.0 delivered and what 1.4.0 to 1.6.0 plan: guest speaker detection, cross-podcast citation tracking and advanced analytics.
* [Change log](log.md) - What changed in this documentation, newest first.
