# Projects and recordings

**Projects** lists every project you may see, with its number of recordings, its last recording, language, genre and teams.

![The Projects page: two projects with their recordings, language, genre and teams](images/projects-list.png)

## Who may do what

- **Everyone** sees the projects of their teams, their recordings, transcripts and summaries.
- **Reviewers** also review the statements of a summary (see below).
- **Editors** create projects, change their settings, upload recordings, process them again and delete them.
- **Admins** choose a project's teams and delete whole projects. Admins see every project.

A project belongs to one or more teams. Only members of those teams see it, in the library and in the answers of [Ask](ask.md). Teams are groups in Keycloak, below `/teams/`; your administrator adds people to them.

## Create a project (editors)

Click **Create project** and fill in:

- **Name** and **Language**: the language most recordings are spoken in; transcription uses it.
- **Speech recognition**: leave it at **By language (recommended)** unless you know better. Whisper is more accurate for German, Parakeet for English and three to four times faster.
- **Several speakers**: tells the voices apart. Turn it off for shows with one speaker: processing is faster.
- **Teams**: who may see the project. With no team, only admins see it.
- **Regular speakers**: the people who speak in most recordings. YakHack uses them to name voices; anyone else is marked as a guest.

![The Create project form](images/project-create.png)

## Upload recordings (editors)

Open the project and click **Upload recordings**. Drop audio files on the form or click **Choose files** (MP3, M4A, MP4, WAV, FLAC, OGG, Opus or AAC), then **Upload**.

- **Name speakers from the regular speakers** matches voices to the project's regular speakers. Off: speakers are still told apart, as Speaker 1, Speaker 2 and so on.
- **Write a summary** adds a summary, topics and genre from the language model. It takes longer.

Each file is stored, then transcribed in turn. [Processing](processing-and-access-log.md) shows the progress; the recording appears in the list when it is done.

![The Upload recordings form](images/upload-recordings.png)

The project page lists its recordings, newest first, with the beginning of each summary, the date, the length and the speakers. **Ask about this project** opens Ask with this project chosen.

![A project's page with its recordings](images/project-recordings.png)

## Settings and teams

- **Settings** (editors) changes the speech recognition and **Several speakers** for recordings processed from now on. Recordings already transcribed keep their transcript; process one again to use the new settings.
- **Teams** (admins) changes who sees the project. It applies at once.
- **Delete project** (admins) removes the project with all its recordings.

| Settings | Teams |
|---|---|
| ![The project settings](images/project-settings.png) | ![The project's teams](images/project-teams.png) |

## The recording page

Click a recording to open it. It shows:

- **Summary**: written by the language model. Every statement in it carries the times of the passages it rests on; click a time to jump to it in the transcript. Above the summary, the automatic check counts how many statements are supported by their passages. A badge after each statement says what the check found (see [What the checks mean](#what-the-checks-mean)).
- **How this was made**: which model, prompt and settings produced the transcript, the summary, the topics and the check, and when.
- Topics, and the **Speakers** with guests marked, and how each name came about (see [How sure the transcript is](#how-sure-the-transcript-is)).
- **Transcript**: every segment with its time and speaker, under a **Transcript quality** line.

![A recording: the summary with its statements, topics, speakers and the transcript](images/recording-page.png)

### What the checks mean

After every statement, a badge says what the automatic check found:

| Badge | Meaning |
|---|---|
| **supported** | The check found the statement in its cited passages. |
| **probably not** | The check did not find it in the cited passages. |
| **contradicted** | The cited passages probably say otherwise. |
| **quote not found** | Words the statement quotes are not in its passages. |
| **no source** | No passage cited, so it cannot be checked. |
| **not checked** | The check did not run for it. |

**high**, **medium** or **low** after the word is the checking model's rating of itself: high from 0.8, medium from 0.6, low below. It is **not a probability**: the model is not calibrated, so a "high" can still be wrong. A struck-through source is no longer in the transcript with these words, because the recording was transcribed again. Click a badge for the details: the exact rating, quoted words that are missing, cited passage numbers that do not exist, and passages found next to the cited ones. **How to read the checks** under the count explains the badges on the page.

The check is made by a language model and can be wrong itself. Listen to the sources before you quote a statement in your work. A reviewer's decision (✓, rejected, corrected) outranks the automatic check.

### How sure the transcript is

The **Transcript quality** line above the transcript says:

- which speech recognition engine made the transcript, and in which language;
- the **word error rate** YakHack measured for that engine and language: the share of words it gets wrong, on read speech and on spontaneous speech (a talk or a meeting). These figures come from YakHack's own tests on other recordings, not from this one: expect the same order of magnitude, not the same figure. "Not measured" means there is no test for that engine and language yet;
- how many words the engine was **unsure** of (a word score below 0.5). They are highlighted in the text; listen before quoting them. Words that are not highlighted can still be wrong. Parakeet gives no word scores, so nothing is highlighted in its transcripts: that means unknown, not certain;
- how many segments a person corrected by hand.

**Speaker names** from voice samples carry their voice similarity (0–1). A name is given from 0.75 and counts as sure from 0.85 (both can be changed by the administrator). A name between the two is marked **name uncertain**, on the speaker and in the transcript: check it by listening. For a guest, the closest regular speaker and the similarity are shown. Recordings processed before this was recorded show no similarity.

### Review a statement (reviewers)

Click **review** after a statement and decide:

- **Accept**: its passages say this.
- **Correct**: right, but other passages show it.
- **Reject**: wrong or not supported.

Your decision is kept with your name and the time. A rejected statement stays in the summary, marked.

![Reviewing one statement of the summary](images/statement-review.png)

### How this was made

Open **How this was made** under the summary to see, for each result, the model, the prompt version, the settings, the transcript it was made from and the YakHack version. This is what you cite when you use a summary in your work.

![How this was made, opened](images/how-this-was-made.png)

### Process again and delete (editors)

- **Process again** transcribes and summarises the recording again, with the project's current settings.
- **Delete** removes the recording; you can also delete its audio file.

The transcript cannot be edited in YakHack yet; see [transcript editing](transcript-editing.md).
