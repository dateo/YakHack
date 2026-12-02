# Getting started

YakHack turns podcast episodes into transcripts you can read, summaries you can check, and answers to your questions with their sources. It also codes episodes for a scientific analysis and collects feedback through questionnaires.

## Sign in

Open YakHack in the browser and sign in with your account. The menu on the left shows what your role allows:

| Page | Who | What for |
|---|---|---|
| [Ask](ask.md) | everyone | questions over the transcripts, answered with their passages |
| [Podcasts](podcasts-and-episodes.md) | everyone | podcasts, episodes, transcripts and summaries; editors upload |
| [Analysis](analysis.md) | everyone; editors run it | a codebook, AI coding, review and exports for a thesis or study |
| [Questionnaires](questionnaires.md) | everyone; editors write them | questions about a podcast, answers and results |
| [Processing](processing-and-access-log.md) | editors | service health, the upload queue, the live log |
| [Access log](processing-and-access-log.md#access-log-admins) | admins | who changed or asked what |

Roles, from least to most: **viewer** (reads and asks), **reviewer** (also reviews summaries and AI codings, sees questionnaire results), **editor** (also uploads, edits and runs analyses), **admin** (everything, every podcast). You see the podcasts of your teams; admins see all of them. Your administrator assigns roles and teams in Keycloak.

## A first round

1. **An editor creates a podcast** for the team: Podcasts → **Create podcast**.
2. **Upload episodes**: open the podcast → **Upload episodes**.
3. **Follow processing** on the Processing page (editors). The episode appears in the podcast when it is done.
4. **Read** the transcript and the summary on the episode page. Check a summary statement by clicking its time.
5. **Ask** a question about the podcast or the episode.

![Ask: an answer with its passages](images/ask-answer.png)

## What processing produces

For each episode:

- the transcript, in segments with time and speaker; the podcast's regular speakers are named, everyone else is marked as a guest;
- a summary whose statements each name their passages, checked automatically against them;
- topics and a genre;
- how each result was made (model, prompt, settings), for citing it.

If something does not work, see [troubleshooting](troubleshooting.md).
