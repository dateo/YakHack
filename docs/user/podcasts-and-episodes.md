# Podcasts and episodes

**Podcasts** lists every podcast you may see, with its number of episodes, its last episode, language, genre and teams.

![The Podcasts page: two podcasts with their episodes, language, genre and teams](images/podcasts-list.png)

## Who may do what

- **Everyone** sees the podcasts of their teams, their episodes, transcripts and summaries.
- **Reviewers** also review the statements of a summary (see below).
- **Editors** create podcasts, change their settings, upload episodes, process them again and delete them.
- **Admins** choose a podcast's teams and delete whole podcasts. Admins see every podcast.

A podcast belongs to one or more teams. Only members of those teams see it, in the library and in the answers of [Ask](ask.md). Teams are groups in Keycloak, below `/teams/`; your administrator adds people to them.

## Create a podcast (editors)

Click **Create podcast** and fill in:

- **Name** and **Language**: the language most episodes are spoken in; transcription uses it.
- **Speech recognition**: leave it at **By language (recommended)** unless you know better. Whisper is more accurate for German, Parakeet for English and three to four times faster.
- **Several speakers**: tells the voices apart. Turn it off for shows with one speaker: processing is faster.
- **Teams**: who may see the podcast. With no team, only admins see it.
- **Regular speakers**: the hosts who appear in most episodes. YakHack uses them to name voices; anyone else is marked as a guest.

![The Create podcast form](images/podcast-create.png)

## Upload episodes (editors)

Open the podcast and click **Upload episodes**. Drop audio files on the form or click **Choose files** (MP3, M4A, WAV, FLAC, OGG, Opus or AAC), then **Upload**.

- **Name speakers from the regular speakers** matches voices to the podcast's regular speakers. Off: speakers are still told apart, as Speaker 1, Speaker 2 and so on.
- **Write a summary** adds a summary, topics and genre from the language model. It takes longer.

Each file is stored, then transcribed in turn. [Processing](processing-and-access-log.md) shows the progress; the episode appears in the list when it is done.

![The Upload episodes form](images/upload-episodes.png)

The podcast page lists its episodes, newest first, with the beginning of each summary, the date, the length and the speakers. **Ask about this podcast** opens Ask with this podcast chosen.

![A podcast's page with its episodes](images/podcast-episodes.png)

## Settings and teams

- **Settings** (editors) changes the speech recognition and **Several speakers** for episodes processed from now on. Episodes already transcribed keep their transcript; process one again to use the new settings.
- **Teams** (admins) changes who sees the podcast. It applies at once.
- **Delete podcast** (admins) removes the podcast with all its episodes.

| Settings | Teams |
|---|---|
| ![The podcast settings](images/podcast-settings.png) | ![The podcast's teams](images/podcast-teams.png) |

## The episode page

Click an episode to open it. It shows:

- **Summary**: written by the language model. Every statement in it carries the times of the passages it rests on; click a time to jump to it in the transcript. Above the summary, the automatic check counts how many statements are supported by their passages. A statement the check doubts is marked: hover over the mark to see why.
- **How this was made**: which model, prompt and settings produced the transcript, the summary, the topics and the check, and when.
- Topics, and the **Speakers** with guests marked.
- **Transcript**: every segment with its time and speaker.

![An episode: the summary with its statements, topics, speakers and the transcript](images/episode-page.png)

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

- **Process again** transcribes and summarises the episode again, with the podcast's current settings.
- **Delete** removes the episode; you can also delete its audio file.

The transcript cannot be edited in YakHack yet; see [transcript editing](transcript-editing.md).
