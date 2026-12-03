# Security policy

## Reporting a vulnerability

Please report security problems **privately** through GitHub's security
advisories, not in a public issue, pull request or discussion:

**<https://github.com/dateo/YakHack/security/advisories/new>**
(the repository's *Security* tab → *Report a vulnerability*)

If you cannot use GitHub, e-mail **<info+security@dateo.io>** instead.

Only the maintainers see the report. Please include:

- the YakHack version or commit, and how it runs: the API server
  (`api_server.py`), `main.py`, or the Docker Compose stack;
- what an attacker can do, and what they need for it (network access to the
  API on port 8000, to OpenSearch, SeaweedFS or Ollama, a crafted audio file,
  a crafted `podcast.json`);
- the steps or a proof of concept, and anything you know about a fix.

## Security contacts

| Who | Role | Contact |
|---|---|---|
| dateo security | security contact | <info+security@dateo.io>, or a GitHub security advisory (above) |

## What happens next

The maintainer aims to acknowledge a report within 7 days, agrees on a
disclosure date with you, fixes the problem on `main` and publishes the
advisory with the fix (GitHub can assign a CVE). You are credited in the
advisory unless you prefer not to be.

## Supported versions

| Version | Security fixes |
|---|---|
| `main` and the latest release | yes |
| older releases | no: update to the latest release |

## Scope

YakHack processes audio files and stores the results in OpenSearch and
SeaweedFS, so these matter most:

- anything that lets a remote party run code, read or write files, or reach
  the internal services through the API server;
- the processing endpoints (`/process/…`, `/scan/…`, `/debug/…`), which read
  paths and start long-running work;
- credentials YakHack handles: the Hugging Face token, the OpenSearch admin
  password, the SeaweedFS S3 keys and JWT signing key. They come from
  `docker/generate-config.sh` and the environment, and must never reach the
  repository, logs or API responses;
- the Docker images and the Compose stack in `docker/`.

Problems in the tools YakHack uses (WhisperX, pyannote, Ollama, OpenSearch,
SeaweedFS, FFmpeg …) belong to their projects; tell us too if YakHack uses
them unsafely.
