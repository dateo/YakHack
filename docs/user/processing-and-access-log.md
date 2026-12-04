# Processing and the access log

Two pages are for the people who run YakHack: **Processing** for editors and admins, **Access log** for admins.

## Processing (editors)

Processing shows whether YakHack can work, and what it is working on.

![The Processing page: three health cards, the current state, the queue and the live log](images/processing.png)

- **Search index**, **Language model** and **Audio storage**: whether each service answers. Each card says what is wrong when it does not; the round arrow checks again, **Refresh** checks all three.
  - Without the search index, nothing can be read or asked.
  - Without the language model, there are no summaries, Ask cannot answer, and analysis runs fail.
  - Without audio storage, uploads and processing fail; existing transcripts can still be read and asked about.
- **Now**: whether a recording is being processed right now.
- **Queue**: the uploads and re-processing jobs, newest first, with their state (**Queued**, **Processing**, **Done** or **Failed**) and how long they took. **Open recording** opens a finished one; a failed job says why.
- **Live log**: the server's log as it is written. **Pause** stops it scrolling while you read.

Recordings are processed one after another, because a transcription uses the whole machine. The queue lives in memory: after a restart of YakHack, its history is gone, but the recordings stay.

## Access log (admins)

The access log lists every change, every refused request and every question asked, newest first: who, what, on which project or recording, whether it was allowed, and from which address.

![The Access log with the changes made in a session](images/access-log.png)

- Filter by **Outcome** (**Allowed**, **Denied**, **Failed**) or by **Person** (username or name), then click **Filter**.
- The texts of questions are not stored, only that someone asked.
- Sign-ins and sign-outs are recorded in Keycloak, not here (Keycloak console → Events).
