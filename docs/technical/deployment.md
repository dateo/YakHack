# Deployment

## Runtime Services

YakHack depends on:

- the FastAPI backend (`api_server.py`), which also serves the web app (`web/dist`)
- OpenSearch: transcripts, search, and every other record (see [storage.md](storage.md))
- S3 storage for the audio: SeaweedFS (master, volume, filer and S3), or any other S3 server with `STORAGE_BACKEND=s3`
- Keycloak for sign-in (`AUTH_MODE=oidc`; see [authentication.md](authentication.md))
- a language model behind an OpenAI-compatible API (`LLM_BASE_URL`): FastFlowLM on the NPU, Ollama, or another server; optionally a second one for the support check (`SUPPORT_CHECK_URL`)

## Container Guidance

- Pin storage-related container versions
- Persist master, volume, and filer data directories
- Use health checks for dependent services
- Wait for service readiness before starting dependent processes
- Generate the SeaweedFS secrets for `docker/docker-compose.yml` with `cd docker && ./generate-config.sh`: it writes random credentials to `docker/.env` and creates `docker/seaweed/seaweedfs-config/s3.json` and `security.toml`. These files are ignored by Git and must never be committed.

## Startup Requirements

At startup the system should verify:

- OpenSearch connectivity
- audio storage (S3, with the SeaweedFS filer as a fallback)
- the language model server; with Ollama (`LLM_USES_OLLAMA`), that the models are pulled
- environment configuration

## Failure Policy

The application should fail early for hard dependencies that are required for processing or storage integrity.

Soft failures may be reported through degraded health endpoints when the system can still operate in a limited mode.

## Setup wizard

`python3 scripts/setup.py` looks at the machine and recommends a configuration, with a reason for each choice. It then starts YakHack in that mode. It needs only the system's Python 3.10+.

**1. Detect** (read-only):
- **Hardware:** CPU (threads, AVX-512, RAM), NVIDIA GPUs (`nvidia-smi`), AMD GPUs (`rocminfo`), the AMD NPU (driver, firmware, memlock, FastFlowLM, `flm validate`).
- **Tools:** ffmpeg, Docker with Compose, the venv, Node.
- **Hugging Face token:** only whether it is set, never its value.
- **Ports:** which are already in use.

**2. Recommend:**
- **Run mode:** on this machine (venv, stack in Docker) or fully in Docker (CPU or NVIDIA image).
- **Speech:** German on an NVIDIA GPU with 8 GB+, else on the AMD NPU, else on the CPU. English on Parakeet. Integrated AMD GPUs are not used (#31).
- **Language model:** on the NPU through FastFlowLM, or with Ollama on the CPU or NVIDIA GPU. The Ollama model comes from [llmfit](https://github.com/AlexsJones/llmfit), run as `uvx llmfit@1.1.20` if it isn't installed. Reasoning models are left out.
- **Missing pieces** come with the commands to add them. Nothing is installed without asking.

**3. Apply and start:**
- **Settings:** writes `docker/setup.env`, which `scripts/dev-api.sh` loads after `docker/local.env`, and, for Docker or Ollama on an NVIDIA GPU, `docker/setup.compose.yml`. Both are git-ignored and rewritten on every run, and a re-run lists what changed. `.env` with its secrets is never touched.
- **Order:** starts the stack, shows the license of each missing model and downloads it after a yes (Ollama, FastFlowLM, then speech and search), then starts the API and the web app, and waits until each answers.
- **While it runs:** the wizard stays in the foreground. Ctrl-C stops FastFlowLM, the host API and the web app. Containers keep running.
- **Later starts without the wizard:** `docker/setup.env` also records FastFlowLM's arguments (`FLM_SERVE_ARGS`). `scripts/dev-api.sh`, and with it `scripts/e2e.sh`, starts FastFlowLM when it does not answer, asks about the license of a model FastFlowLM does not have yet, and stops it together with the API. A FastFlowLM that already runs is used as it is and left running. In Docker mode, the wizard has to start it, because a container cannot start programs on the host.
- **FastFlowLM in Docker mode:** it has no authentication, so it listens only on the Docker bridge (`docker0`). Containers reach it as `host.docker.internal`; the local network can't.

**Options:**
- `--detect`: show findings and the recommendation only.
- `--yes`: take every recommendation without asking. Model licenses are not included.
- `--accept-licenses`, `--accept MODEL`: accept model licenses, as in `scripts/models.py` (see Models).
- `--mode host|docker`: choose the run mode.
- `--no-start`: write the settings, start nothing.
- `--no-llmfit`, `--no-web`: skip the language model search, or the web app.
- `--json`: print the findings and plan as JSON.

## Running YakHack: one command

```
scripts/yakhack.sh                  # sign-in as configured
scripts/yakhack.sh AUTH_MODE=off    # no sign-in: local use and tests
```

then open **http://localhost:8000**. The script:

1. starts the Docker services YakHack needs (OpenSearch, SeaweedFS, Keycloak; Ollama when the settings use it) unless they run, and waits for them (`YAKHACK_WAIT_FOR` lists other URLs to wait for, e.g. only OpenSearch when storage is on a NAS);
2. builds the web app when its sources changed (`scripts/build-web.sh`; installs its packages on first use, needs Node.js 22+);
3. starts FastFlowLM with the models in `docker/setup.env` (`FLM_SERVE_ARGS`, written by the setup wizard) unless it already answers, through `scripts/dev-api.sh`;
4. runs the API, which also serves the web app on the same port: the app's calls go to `/api/…`, page loads get the app, and other clients keep using the API's paths as before (`runner/web_ui.py`). `YAKHACK_SERVE_WEB=off` serves the API alone.

Ctrl-C stops the API and the FastFlowLM it started; the Docker services keep running. With YakHack running (`AUTH_MODE=off`), `scripts/e2e.sh` tests against it instead of starting its own.

A FastFlowLM that was started by hand is used as it is. Started without its speech model (`--asr`), German transcription falls back to Whisper on the CPU; stop it and let the script start it with the right models.

The setup wizard starts YakHack the same way. For work on the web app itself, `cd web && npm run dev` still gives a dev server with live reload on :5173.

## Local development stack

The API itself runs on the host, in `venv` (Python 3.12, from `requirements.txt`), and needs the **`ffmpeg` program** on the `PATH`: YakHack converts uploads to WAV and reads audio for transcription with it (`sudo apt install ffmpeg`, `brew install ffmpeg`). Any recent version works. FFmpeg's shared libraries are not needed (see "torchcodec" under troubleshooting).

For work on a laptop, `docker/docker-compose.local.yml` runs only what the API needs, bound to localhost: a single-node OpenSearch (security off, plain HTTP), SeaweedFS (master, volume, filer and S3 in one container) and Keycloak (dev mode on :8180 with the `yakhack` realm imported). Ollama is an optional profile.

```
docker compose -f docker/docker-compose.local.yml up -d                  # OpenSearch, SeaweedFS, Keycloak
docker compose -f docker/docker-compose.local.yml --profile llm up -d    # also Ollama
docker exec yakhack-ollama ollama pull mistral                           # once, if you use the profile (Apache-2.0)

scripts/dev-api.sh                       # API on :8000; loads .env, docker/local.env, docker/setup.env, docker/storage.env (each overrides the one before)
# roughly the same by hand: set -a; . .env; . docker/local.env; . docker/setup.env; . docker/storage.env; set +a; venv/bin/python api_server.py
scripts/build-web.sh                     # the API then serves the web app on :8000 too
cd web && npm run dev                    # or: web dev server with live reload on :5173
```

The local stack starts empty. Add podcasts and process episodes into it; data stays in Docker volumes until `docker compose -f docker/docker-compose.local.yml down -v`. The S3 keys in `docker/local/s3.json` and `docker/local.env` are fixed development values: never use this stack on a shared or reachable host.

Sign in at http://localhost:8000 (or :5173 with the dev server) with one of the realm's test users. A Keycloak started before port 8000 was allowed keeps the old realm: allow `http://localhost:8000/*` for the `yakhack-web` client in its console, or recreate it (`docker compose -f docker/docker-compose.local.yml rm -sf keycloak`).

| User | Password | Role | Team |
|---|---|---|---|
| `admin` | `admin-local` | admin | – (sees everything) |
| `editor` | `editor-local` | editor | newsroom |
| `researcher` | `researcher-local` | editor | research |
| `viewer` | `viewer-local` | viewer | newsroom |
| `newcomer` | `newcomer-local` | none (shows "no access yet") | – |

There is no test user with the reviewer role. The realm has the `yakhack-reviewers` group, but nobody is in it. To try reviewer flows locally, add a user to that group and a team (e.g. `/teams/newsroom`) in the Keycloak console; the change is lost when Keycloak restarts.

Keycloak's console is at http://localhost:8180/admin (`admin` / `keycloak-local`). Keycloak runs in dev mode with an in-memory database: the realm is imported again on every start, so changes made in the console are lost. To work without Keycloak, set `AUTH_MODE=off` before starting the API; every request then acts as an admin. See `authentication.md`.

If SeaweedFS is not reachable, the API still starts: browsing transcripts and asking questions work, and uploads and audio playback fail until storage is back (Processing shows "Audio storage: Unavailable").

## Audio storage on an external S3 server (e.g. a Synology NAS)

YakHack can keep episode audio on any S3-compatible server instead of SeaweedFS. Set `STORAGE_BACKEND=s3`; then only the S3 API is used and no filer is needed.

1. **Run an S3 server on the NAS.** For a Synology, `docker/synology/` has a ready project: SeaweedFS with only its S3 API, the same version as the local stack, plus a step-by-step guide (key, Container Manager, HTTPS reverse proxy, backups).
2. **Create a bucket for YakHack** (`yakhack`) and an access key that can only use that bucket.
3. **Use HTTPS.** If the NAS has its own certificate, point `S3_CA_BUNDLE` at its CA file instead of turning the check off.
4. **Configure YakHack.** Copy `docker/storage.env.example` to `docker/storage.env` (git-ignored) and fill it in. `scripts/dev-api.sh` loads it last, after `.env`, `docker/local.env` and `docker/setup.env`:

```
docker compose -f docker/docker-compose.local.yml up -d opensearch keycloak   # local SeaweedFS not needed
scripts/dev-api.sh
```

| Variable | Default | Meaning |
|---|---|---|
| `STORAGE_BACKEND` | `seaweedfs` | `s3` for any S3-compatible server |
| `S3_ENDPOINT` | `SEAWEED_S3_ENDPOINT` | URL of the S3 API |
| `S3_BUCKET` | `SEAWEED_BUCKET` (`yakhack`) | bucket for the audio |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | the `SEAWEED_S3_*` keys | credentials |
| `S3_REGION` | `us-east-1` | some servers expect their own (Garage: `garage`) |
| `S3_ADDRESSING_STYLE` | `path` | `path` for most self-hosted servers, `virtual` otherwise |
| `S3_CA_BUNDLE` | – | CA file for the server's certificate |
| `S3_VERIFY_TLS` | `true` | `false` skips the certificate check (last resort) |

- **Uploads:** large uploads go to the server in parts (multipart), streamed from disk.
- **When the NAS is unreachable:** browsing and questions keep working, while uploads and re-processing fail. Processing shows "S3 storage could not be reached" with the reason. Storage recovers on its own when the NAS is back; no restart needed.
- **Moving existing audio:** audio already in a local SeaweedFS is not moved. Copy the bucket with any S3 tool (for example `rclone sync` or `aws s3 sync`), keeping the object keys (`<podcast>/<file>`), because episodes refer to them.

**Large downloads (Common Voice test data)** don't go through YakHack's storage. Mount a share of the NAS (SMB or NFS), download the archives there, and point the build script at the mounted file: `--archive /mnt/nas/…/cv-corpus-…-en.tar.gz`. Use `--work /mnt/nas/…` too if the clips should stay on the NAS.


## Models: you provide them

YakHack ships no AI models and downloads none by itself. Whoever runs YakHack chooses the models and accepts their licenses. If you host YakHack for customers, that is you.

```
venv/bin/python scripts/models.py                            # what is needed, what is there
venv/bin/python scripts/models.py download                   # shows each license, downloads after a yes
venv/bin/python scripts/models.py download --languages de,fr # for recordings in these languages (default de,en)
```

In a container: `docker compose -f docker/docker-compose.local.yml --profile api run --rm --no-deps api python scripts/models.py download`. The models go to the `/models` volume.

- **Without a terminal:** `--accept-licenses` accepts licenses that allow commercial use (Apache-2.0, MIT, BSD, CC0, CC BY 4.0). Anything else, such as a non-commercial license, Gemma's terms or no stated license, needs `--accept <model>`.
- **At run time:** the Hugging Face libraries are offline (`HF_HUB_OFFLINE=1`, set in `config.py`). A missing model stops the job before the work starts and names the command that gets it.
- **Upgrading:** models already in the cache are used. German, French, Spanish and Italian need a new word-time model: run `scripts/models.py download --languages de` once.

| Setting | Used for | Suggested model | License |
|---|---|---|---|
| `WHISPER_MODEL` | speech | `Systran/faster-whisper-large-v2` | MIT |
| `PARAKEET_MODEL` | speech, English | `istupakov/parakeet-tdt-0.6b-v3-onnx` | CC BY 4.0 |
| `ALIGN_MODEL_<LANG>` | word times | `jonatasgrosman/wav2vec2-large-xlsr-53-german` and others | Apache-2.0 for most |
| `DIARIZATION_MODEL` | speakers | `pyannote/speaker-diarization-community-1` | CC BY 4.0, gated |
| `EMBEDDING_MODEL` | search | `sentence-transformers/all-MiniLM-L6-v2` | Apache-2.0 |
| `LLM_MODEL` | summaries, chat | `mistral` (Ollama) | Apache-2.0 |
| `SUPPORT_CHECK_MODEL` | checking statements | `gemma3:4b` (Ollama) | Gemma Terms of Use |

Each of the first five takes a Hugging Face id or a folder with the model's files. `scripts/models.py` shows the license the model's page states today, which counts over this table.

- **Word times:** WhisperX's own models for German, French, Spanish and Italian (VoxPopuli) are CC BY-NC 4.0, so YakHack never uses them by default. Hebrew, Hindi, Croatian, Galician and Danish have no suggested model, because WhisperX's choices state no license or their own terms. Their transcripts get times per segment only, unless you set `ALIGN_MODEL_<LANG>`.
- **`punkt_tab`:** NLTK's sentence splitter, needed for word times. NLTK states no license for it.
- **Error rates:** the figures shown next to transcripts were measured with the suggested speech models. With another model, YakHack shows "not measured".
- **`EMBEDDING_MODEL`:** vectors of two models cannot be compared. After a change, recreate the index and process every recording again.

## Speech recognition engines

Two engines transcribe episodes. Each podcast chooses one under **Settings** on the podcast page (editors), or with `PATCH /podcasts/{name}` and `{"asr_engine": "auto" | "whisper" | "parakeet"}`. The older `PUT /podcasts/{name}/asr-engine` still works. The same settings have **Several speakers** (`separate_speakers`): turn it off for single-speaker shows. Speaker separation is then skipped, which saves time. The whole episode is one speaker: the podcast's regular speaker when exactly one is defined and naming is on, otherwise "Speaker 1". The choice applies to episodes transcribed afterwards; process an episode again to switch its transcript.

| Engine | Strength | Measured on the CPU (benchmarks/results/) |
|---|---|---|
| `whisper`: WhisperX, faster-whisper large-v2 | German | WER 3.9 % read, 15 % spontaneous; 2-4x real time; 3-7.6 GB |
| `parakeet`: NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0) via onnx-asr | English | WER 4.6-5 % read, 24 % in a meeting (Whisper 35 %); 11-14x real time; 1.2-2.6 GB |

`auto` (the default) picks Parakeet for the languages in `ASR_PARAKEET_LANGUAGES` (default `en`) and Whisper for everything else, **on the NPU** when a FastFlowLM server is reachable, otherwise on the CPU.

**Whisper on the AMD NPU (`whisper-npu`).** On a Ryzen AI 300 machine (XDNA2), FastFlowLM runs Whisper large-v3-turbo on the NPU. In the measurements, German spontaneous speech came out at 16.4 % WER at about 10× real time, against 15.1 % at 2–4× on the CPU, with the CPU left free. FastFlowLM returns segments; word times come from `whisperx.align` on the CPU, and speaker separation also runs on the CPU. If the server is unreachable or fails, the episode is transcribed with Whisper on the CPU, and `asr_engine` in the transcript says which engine ran. Setup:
- **NPU stack:** Linux 7.0+ (built-in `amdxdna`), NPU firmware 1.1.0.0+, `libxrt-npu2` (Ubuntu: `ppa:lemonade-team/stable`), memlock unlimited.
- **FastFlowLM:** the `.deb` from https://github.com/ROCm/FastFlowLM/releases; `flm validate` must find the NPU. Runtime MIT; NPU binaries free for commercial use, redistributed unmodified.
- **Server:** `flm serve --asr whisper-v3:turbo` (port 52625), then `FLM_URL=http://127.0.0.1:52625/v1` for the API. From the Docker API, use the host's address instead of 127.0.0.1.
- `FLM_ASR_MODEL` (default `whisper-v3`) and `FLM_TIMEOUT` (seconds per episode, default 3600) are optional. Parakeet runs on the CPU with int8 weights (`PARAKEET_QUANTIZATION=fp32` for full precision); speaker diarization then runs on the CPU too. `ASR_ENGINE=whisper` or `parakeet` overrides every podcast, for example while testing. Each transcript records the engine used in `asr_engine`. The Parakeet model is about 700 MB (see Models).
- **Memory:** each engine frees the models the others loaded before it runs: Parakeet frees Whisper and its alignment model, Whisper frees Parakeet, and only the current language's alignment model stays. Keeping them all got a 10-minute English recording killed after a German one on a 30 GB machine (#59); Parakeet alone peaks at about 2.5 GB on 10 minutes. Switching engines then costs a reload (seconds from the local model cache). `ASR_KEEP_MODELS=on` keeps every loaded model where memory is plentiful.

## Long episodes and the language model's context

The language model reads the whole transcript for the summary, the categories (genre, topics, public persons) and the per-speaker summaries. A server only accepts as much as its context window: FastFlowLM's `--ctx-len`, Ollama's `OLLAMA_CONTEXT_LENGTH`. Set `LLM_CONTEXT_TOKENS` to the same value (default 8192).
- **Fits:** one request, as before.
- **Doesn't fit:** YakHack splits the transcript at sentence ends into sections that fit (`runner/chunking.py`) and summarizes each one, then combines the results into one summary of the whole episode. Categories collect topics and people section by section, then choose from those findings.
- **Before this:** an hour-long episode (10–15k tokens) failed on FastFlowLM with an 8k context (HTTP 400, empty summary). Ollama silently kept only part of it, and categories saw only the first 3,000 characters.
- **The setup wizard** sets 16,384 tokens with 24 GB RAM or more (an hour-long episode then fits one request), otherwise 8,192. It writes the value for YakHack, FastFlowLM and Ollama alike.

## How results came about (provenance)

Every AI result records what produced it (#50), shown under "How this was made" on the episode page and returned in `GET /episodes/{id}` as `provenance`:
- **Language model results** (summary, categories, speaker summaries, chat answers): model, server address without credentials, prompt version, temperature, output cap, context, transcript version, YakHack version, time.
- **Transcript:** the speech recognition engine and language.

Details:
- **Temperature 0:** analysis tasks run at temperature 0, so the same transcript, prompt version and model give comparable results. Chat answers keep 0.2.
- **Prompt versions:** recorded per result and bumped in `summarization.py` and `runner/chat_context.py` when a prompt's wording changes.
- **Transcript version:** a fingerprint of the segments' text, times and speakers, so an edited transcript is told apart.
- **YakHack version:** taken from `YAKHACK_VERSION`, else from the git checkout. Images set it at build time: `docker build --build-arg YAKHACK_VERSION=$(git describe --always) …`.
- **Uncertain words:** each segment stores the words whose score is below `TRANSCRIPT_UNCERTAIN_SCORE` (default 0.5), and the transcript marks them. The score is WhisperX's alignment confidence (Whisper on the CPU or the NPU), a proxy for how sure the transcript is. Parakeet gives no word scores; its segments show no marks and count as unknown, not as certain.

## Statements with proof

Summaries and chat answers are made of statements, each with the passages it rests on (#51):
1. **Numbered passages:** the model reads the transcript as `[12] Anna: …` and must cite after every sentence, e.g. `[12, 15]`.
2. **Quotes cut by YakHack:** the quote of each source is cut from the transcript by its number, never taken from the model, so it cannot be invented. Numbers that point to no passage are dropped and listed as invented.
3. **Quote check:** words the model puts in quotation marks must occur in the cited passages and their neighbours, read as one text. Quoted episode and podcast titles are not checked.
4. **Support check:** one request per statement, at temperature 0, reads its cited passages together, in transcript order and with context on each side: one neighbouring passage, or with `SUPPORT_CONTEXT_WORDS` set, more until there are that many words on each side (at most six passages). Parakeet's segments are a median of four words, so one neighbour can cut a sentence in half. Default 0 (one neighbour): 20 words helped Gemma 3 12B (4 of 5 true statements supported instead of 3, all false ones still caught) but not Gemma 3 4B, so the setup wizard writes 20 only when it picks the 12B judge. It asks whether they support the statement, contradict it or do not address it. Chat answers keep one neighbour, since their passages are separate search hits. Passages are often half sentences, so judging them one by one rejected well-supported statements (comparison of 2026-12-01).

What you see:
- **Episode page:** the summary sentence by sentence, with a source chip per passage that jumps to the moment and shows the quote. Every sentence carries a badge with its result and how sure the judge rated itself ("supported · high"; see `web/src/lib/evidence.ts`), **How to read the checks** explains them, and a line counts how many statements their passages support.
- **Chat:** under the answer, **Checked sentence by sentence** shows the same badges, and the last step says how many sentences their passages support. Saved answers keep them (`CHAT_SAVE`).
- **API:** `GET /episodes/{id}` returns the statements as `summary_statements`. Chat answers carry `statements`, in the stream as `/statements`.

Settings:
- `SUPPORT_CHECK=off` skips the support check everywhere; statements are then listed as unchecked.
- `CHAT_SUPPORT_CHECK=off` skips it for chat answers only.
- `CHAT_SAVE=off` stops saving chat answers. By default every answer with passages is kept in the OpenSearch index `yakhack-chat-answers` with the question, scope, cited passages, checked statements, judge and provenance (`runner/chat_answers.py`). Everyone who may see every project an answer quotes can read it; the asker and those projects' editors can delete it (decided 2026-12-04). API: `GET /chat/answers` (`podcast_name`, `mine=true`), `GET /chat/answers/{id}`, `DELETE /chat/answers/{id}`; the stream sends the new id as `/answerId`, `POST /chat` as `answer_id`. Saving never fails an answer.
- `SUPPORT_CHECK_CHARS` caps the passage text per check (default 3,000 characters).
- **Judge model:** `SUPPORT_CHECK_MODEL`, default `gemma3:4b`, whatever model writes the summary. In the comparison, Qwen3 4B marked plainly correct statements as contradicted, so a Qwen judge logs a warning; Gemma 3 judged usefully (about 70 % of verdicts right on subtitle fragments). A larger model can be set here: with 106 planted statements, Gemma 3 4B caught 76 % of the false ones and kept all 55 true ones, Gemma 3 12B caught 98 % and rejected one true one (about 10 s per statement for 12B on the CPU with Ollama; `benchmarks/judge_control.py`). With Ollama, the setup wizard downloads Gemma 3 too. **Use Gemma 3 12B wherever it fits** (24 GB RAM or 12 GB GPU memory): the setup wizard picks it there, and a server set up by hand that still judges with 4B on such a machine says so in its start-up log.
- **Judge server:** `SUPPORT_CHECK_URL` sends the check to another OpenAI-compatible server than the summary's, e.g. Ollama with Gemma 3 12B while summaries run on the NPU. `SUPPORT_CHECK_API_KEY` is its key; the summary server's `LLM_API_KEY` is not sent there. The setup wizard picks Gemma 3 12B with Ollama when the machine has 24 GB RAM or an NVIDIA GPU with 12 GB, else Gemma 3 4B on the summary's server, and downloads it. The episode's "How this was made" names the judge's model and server.
- **Citations a few passages off:** models often cite a passage one to three places before or after the one that says it. The check therefore also reads uncited passages up to `SUPPORT_SNAP_WINDOW` places away (default 3, `0` = off) when they match the sentence better than every cited one (by YakHack's search embeddings plus word overlap; `SUPPORT_SNAP_EMBEDDINGS=off` uses word overlap only). Only passages of at least five words count, and they must beat the cited ones by a margin; at most two are added. If the check then supports the sentence, they appear as sources marked "found nearby"; the model's own citations stay as they were.
- **The marks are hints, not verdicts.** The web app labels them "Automatic check: …", with the judge's self-rating as a band (high from 0.8, medium from 0.6, low below; the number on click), and asks to check the sources before relying on a sentence.

The check uses the configured language model. A larger model, or a stronger machine, can be configured instead.

## Troubleshooting transcription

- **"cannot enable executable stack as shared object requires: Invalid argument"** (`libctranslate2-….so.4.4.0`): an environment still on the old requirements (whisperx 3.3.4 with CTranslate2 4.4.0) on glibc 2.41 or newer. Reinstall from the current `requirements.txt`; CTranslate2 4.6 and later load normally.
- **Speaker diarization fails with a 401, 403 or "gated" error:** pyannote's `speaker-diarization-community-1` model is gated. Accept its terms once at https://huggingface.co/pyannote/speaker-diarization-community-1, with the Hugging Face account whose token is in `HUGGING_FACE_TOKEN`. Then run `scripts/models.py download`; only that script uses the token. `DIARIZATION_MODEL` selects another pyannote pipeline.
- **"Processing finished without storing the episode" with `[FILER] Failed to read file: 404`:** fixed in #35. Before it, an API started while SeaweedFS was still booting stayed on the filer API and looked for audio in `/<bucket>/` instead of `/buckets/<bucket>/`, where S3 keeps it. The storage now retries S3 every 30 s and reads both folders. `SEAWEED_BUCKETS_FOLDER` (default `/buckets`) must match the filer's `buckets_folder` if that was changed.
- **"torchcodec is not installed correctly … libavutil.so.59: cannot open shared object file":** harmless, and YakHack hides it (`runner/third_party_noise.py`, together with pyannote's "std(): degrees of freedom", webrtcvad's "pkg_resources is deprecated" and Lightning's checkpoint upgrade note). torchcodec supports FFmpeg 4–7 and would only be used to decode audio *files*. YakHack hands pyannote the audio in memory, already decoded by the `ffmpeg` program, so nothing more needs installing. The Docker images ship FFmpeg 6 anyway.
- **NPU or other accelerators:** faster-whisper runs only on NVIDIA CUDA or the CPU. On other hardware, transcription, alignment and speaker diarization run on the CPU: `int8` first, then `float32`.

## Dependencies

- **`requirements.in`** lists the direct dependencies. **`requirements.txt`** pins the whole set for Python 3.12: the local venv and the Docker images (Ubuntu 24.04).
- **Test tools:** `requirements-dev.in` and `requirements-dev.txt`. Install them into the venv with `uv pip install --python venv/bin/python -r requirements-dev.txt` (a venv made by uv has no pip of its own).
- **Updating:** resolve again with uv, accepting only releases at least two weeks old:

```
uv pip compile requirements.in -o requirements.txt --python-version 3.12 \
    --python-platform x86_64-manylinux_2_28 --exclude-newer <date two weeks ago> --no-header \
    --no-emit-package typing      # Resemblyzer lists the old typing backport; pip refuses it
uv pip compile requirements-dev.in -o requirements-dev.txt --python-version 3.12 \
    --python-platform x86_64-manylinux_2_28 --exclude-newer <same date> --no-header
```

- **Web:** `npm install --before <date two weeks ago>` in `web/`.

## API images

`docker/Dockerfile.cpu` and `docker/Dockerfile.gpu` build the API (Ubuntu 24.04, Python 3.12). The build context is the repository root, and `.dockerignore` is an allowlist: only the Python sources, `runner/`, `migrations/`, `scripts/`, `shared/` and `requirements.txt` go in.

```
docker build -f docker/Dockerfile.cpu -t yakhack-api:cpu .
docker build -f docker/Dockerfile.gpu -t yakhack-api:gpu .      # host driver must support CUDA 12.8
```

- **User:** the API runs as an ordinary user (`app`, uid 10001).
- **Models:** the image holds none. They go to `/models`: mount a volume there and fill it once (see Models).
- **Health check:** `HEALTHCHECK` asks `/health`.

To check the CPU image against the local stack (sign-in off):

```
docker compose -f docker/docker-compose.local.yml --profile llm --profile api up -d --build
docker compose -f docker/docker-compose.local.yml ps api          # wait for "healthy"
YAKHACK_E2E_API=http://localhost:8000 YAKHACK_E2E_CHAT=1 venv/bin/python -m pytest -q tests/e2e -s
```

Stop a locally started API first: the container publishes port 8000.

## Troubleshooting the search index

- **"cluster_block_exception … disk usage exceeded flood-stage watermark, index has read-only-allow-delete block"** (HTTP 429 when saving): the disk under Docker is almost full, and OpenSearch made its indices read-only. `docker/docker-compose.local.yml` sets the limits as free space (OpenSearch stops creating indices below 10 GB free and turns read-only below 5 GB) instead of the default percentages, which on a large disk stop it with tens of GB still free. Free some space (`docker system df`, `docker image prune`), then lift the block once:

  ```
  curl -X PUT localhost:9200/_all/_settings -H 'Content-Type: application/json' \
    -d '{"index.blocks.read_only_allow_delete": null}'
  ```

  Limits set earlier through the cluster settings API take precedence over the compose file.
