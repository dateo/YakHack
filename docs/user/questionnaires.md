# Questionnaires

A questionnaire asks the people who work with a project about the project, or about some of its recordings. Open **Questionnaires** in the sidebar.

![The Questionnaires page with one questionnaire, its project, questions, version and answers](images/questionnaires-list.png)

## Who can do what

- **Editors and admins** create, change and delete questionnaires for the projects of their teams.
- **Everyone** who may see the project reads and answers the questionnaire. Only signed-in YakHack users answer; there is no public link.
- **Reviewers, editors and admins** see the results and every single answer, and download the answers as CSV.
- **Viewers** see the results once an editor has published them: counts and free-text answers, without names.
- **Ask** uses free-text answers for the same people who may see the results (see below).

## Create a questionnaire

**New questionnaire** opens a wizard. **Next** goes on once a step is complete; **Back** and the step names at the top go back.

1. **Purpose:** choose the project and give a title. The description is shown above the questions: say why you ask and how long it takes.
2. **Scope:** the whole project, or **single recordings**: then respondents answer once for each ticked recording.
3. **Start from:** a blank questionnaire, a starter template, or a copy of the questions of an existing questionnaire. The templates are *Feedback after an interview or focus group*, *Short course evaluation* and *Transcript quality check*. Choosing another start replaces the questions you have so far.
4. **Questions:** change, add, reorder or remove them (see below).
5. **Try it:** the questionnaire as respondents see it. Nothing you enter there is saved.
6. **Create:** a summary. **Create questionnaire** makes it available at once to everyone who may see the project.

| Step 3, Start from | Step 5, Try it |
|---|---|
| ![The wizard's Start from step: blank, a starter template or a copy of an existing questionnaire](images/questionnaire-wizard-start.png) | ![The wizard's Try it step: the questionnaire as respondents see it](images/questionnaire-wizard-try.png) |

Questions come in four kinds:

- **Free text:** any answer in words.
- **Single choice:** one of 2 to 20 options.
- **Multiple choice:** any number of the options.
- **Scale 1–5:** say what 1 and 5 mean, e.g. "not at all" and "very much".

Mark a question as **Answer required** if it must be answered. Use the arrows to change the order.

To change a questionnaire later, click its title in the list: that opens the editor, with the same question fields.

![Editing the questions: a 1–5 scale and a multiple-choice question](images/questionnaire-questions.png)

## Change it later

Until the first answer arrives, you can change everything. After that, changing the questions starts a **new version**: the answered version is kept as it was, so every answer stays with the questions it answered. The form tells you before you save. Title, description and recordings can be changed at any time without a new version.

If two editors change the same questionnaire at the same time, the second save is refused: reload it and make the change again.

## Answer a questionnaire

Click **Answer** next to a questionnaire. If it asks about single recordings, choose the recording first; you answer for one recording at a time. Questions marked with * need an answer.

- You have **one answer per version** (and per recording). Sending again replaces it; **Withdraw my answer** deletes it.
- Your answer is stored with your name, the time and the version of the questions you answered.
- If an editor changes the questionnaire while you answer, sending is refused: reload it and answer again.

![Answering a questionnaire: a scale, multiple and single choice, and free text](images/questionnaire-answer.png)

## Results

Click **Results** next to a questionnaire that has answers. For each question you see how many answered it, and:

- for choices: how often each option was chosen;
- for the scale: the mean and how often each value from 1 to 5 was chosen;
- for free text: every answer, without the name.

![The results: answers per question, the scale's mean and distribution, and the CSV export](images/questionnaire-results.png)

Each version has its own results; choose the version at the top. For a questionnaire about single recordings, you can show one recording at a time.

**Answers as CSV** (reviewers and up) has one row per answer, with who answered, when, the recording, and one column per question. **(Excel ;)** is for Excel with German settings. An answer that a spreadsheet would run as a formula (one starting with `=`, for example) is written with a leading `'`, so it is shown as text.

**Viewers see these results** (editors) publishes the results to everyone who may see the project. Free-text answers are shown to them too, so check that they name nobody before publishing.

## Answers in Ask

Ask also searches free-text answers to questionnaires about the projects you may see. It uses only questionnaires whose results you may see: for reviewers, editors and admins, every questionnaire; for viewers, only those with published results. The scope applies too: asked about one recording, Ask uses only answers about that recording.

A passage from a questionnaire is shown as **Questionnaire answer**, with the questionnaire and the question, and without a name. It links to the questionnaires of the project, not into the audio. The model is told to say so when it uses one, but small models often do not; so when the answer cites a questionnaire answer, YakHack adds a note under it, for example "Note: [2] is a questionnaire answer, not something said in a recording." (in German for a German question). Choices and scales are not used in Ask; see them under Results. See [Ask](ask.md#answers-from-questionnaires) for a picture.
