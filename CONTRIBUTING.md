# Contributing to YakHack

Thank you for helping. Bug reports, fixes, better prompts, support for more
hardware and documentation are all welcome.

## Reporting a bug

Open an issue with the **Bug report** template
(<https://github.com/dateo/YakHack/issues/new?template=bug_report.yml>). It
asks for what makes a report useful:

- the YakHack commit or release, and how you run it: the Docker Compose
  profile (`cpu` or `gpu`), or `python api_server.py` / `python main.py`;
- the hardware: CPU or GPU (`GET /hardware` shows what YakHack detected);
- the request or command you ran, what happened and what you expected;
- the error and the log lines (`GET /logs`, or `logs/app.json`).

Remove tokens, passwords, keys and host names you do not want public before
you paste anything. Do not attach audio or transcripts you have no right to
share.

Security problems are not reported in public issues: see
[SECURITY.md](SECURITY.md). They go to a private GitHub security advisory.

## Proposing a change

1. For anything larger than a fix, open an issue first and describe the
   problem and the approach; that saves work on both sides.
2. Fork the repository and work on a branch. `main` only changes through
   pull requests.
3. Set up YakHack as described in [docs/install.md](docs/install.md) and run
   the API server against your change; check `GET /health` and process at
   least one short audio file you are allowed to use.
4. Update the documentation the change affects (`README.md`, `docs/`), and
   add a line to [docs/log.md](docs/log.md) when you change the docs.
5. Open a pull request against `main`. The maintainer reviews every pull
   request before it is merged.

## Rules for changes

- **Commit messages**: a short subject `type(area): what changed`, for
  example `added(feat): …`, `fixed(bug): …`, `changed(docs): …`, then why and
  how in plain sentences.
- **No secrets** in the repository: credentials come from the environment
  and from the files `docker/generate-config.sh` writes, which `.gitignore`
  keeps out.
- **No audio, transcripts or model files** in the repository, unless their
  licence allows it and the pull request says so.
- **No new dependencies** without discussing them in an issue first; pin new
  Python packages in `requirements.txt`.
