# Getting started

YakHack turns recordings (interviews, focus groups, lectures, podcasts) into transcripts you can read, summaries you can check, and answers to your questions with their sources. It also codes recordings for a scientific analysis and collects feedback through questionnaires.

## Sign in

Open YakHack in the browser and sign in with your account. The menu on the left shows what your role allows:

| Page | Who | What for |
|---|---|---|
| [Ask](ask.md) | everyone | questions over the transcripts, answered with their passages |
| [Projects](projects-and-recordings.md) | everyone | projects, recordings, transcripts and summaries; editors upload |
| [Analysis](analysis.md) | everyone; editors run it | a codebook, AI coding, review and exports for a thesis or study |
| [Questionnaires](questionnaires.md) | everyone; editors write them | questions about a project, answers and results |
| [Processing](processing-and-access-log.md) | editors | service health, the upload queue, the live log |
| [Access log](processing-and-access-log.md#access-log-admins) | admins | who changed or asked what |

Roles, from least to most: **viewer** (reads and asks), **reviewer** (also reviews summaries and AI codings, sees questionnaire results), **editor** (also uploads, edits and runs analyses), **admin** (everything, every project). You see the projects of your teams; admins see all of them. Your administrator assigns roles and teams in Keycloak.

## A first round

1. **An editor creates a project** for the team: Projects → **Create project**.
2. **Upload recordings**: open the project → **Upload recordings**.
3. **Follow processing** on the Processing page (editors). The recording appears in the project when it is done.
4. **Read** the transcript and the summary on the recording page. Check a summary statement by clicking its time.
5. **Ask** a question about the project or the recording.

![Ask: an answer with its passages](images/ask-answer.png)

## What processing produces

For each recording:

- the transcript, in segments with time and speaker; the project's regular speakers are named, everyone else is marked as a guest;
- a summary whose statements each name their passages, checked automatically against them;
- topics and a genre;
- how each result was made (model, prompt, settings), for citing it.

If something does not work, see [troubleshooting](troubleshooting.md).
