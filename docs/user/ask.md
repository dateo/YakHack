# Ask

**Ask** is the start page. You ask a question in your own words, and YakHack answers from the transcripts of the projects you may see. Every answer shows the passages it rests on, with speaker and time.

![An answer in Ask: the text with its passage numbers, the automatic check above it, the passages below and suggested follow-up questions](images/ask-answer.png)

## Ask a question

1. Choose what to ask about under **About**: **All projects** or one project. To ask about a single recording, open the recording and click **Ask about this recording**; the button next to the recording's name switches back to the whole project.
2. Type the question and press Enter (or click the send button). **Stop** ends an answer that is still being written.
3. Read the answer. The numbers in it, such as `4`, are the passages it rests on.

Ask in the language you want the answer in: a German question gets a German answer.

## What an answer shows

- **The line above the answer:** how many passages were read, and the result of the automatic check, for example "automatic check: 3 of 3 sentences supported by their passages". The check is done by a language model. It is a hint where to look, not a verdict: open the passages before you rely on a sentence.
- **Checked sentence by sentence**, under the answer: each sentence with a badge saying what the check found (supported, probably not, contradicted, quote not found, no source, not checked), and the passages it cites. Click a badge for the details, a number to go to its passage. The badges mean the same as on a recording's summary: see [What the checks mean](projects-and-recordings.md#what-the-checks-mean).
- **The passages**, numbered as the answer cites them, with speaker, recording, time and project. Click the recording and time to open the recording at that moment.
- **Ask next:** up to three follow-up questions. Click one to ask it.

**New conversation** starts over. Within a conversation, later questions can build on earlier ones ("And who pays for it?").

If the passages do not contain the answer, the answer says so instead of guessing. Then try other words, or a wider scope.

## Answers from questionnaires

Ask also searches the free-text answers to [questionnaires](questionnaires.md) about the projects you may see. Viewers see only questionnaires whose results are published; reviewers, editors and admins see all of them.

Such a passage is headed **Questionnaire answer**, with the questionnaire and the question, and without a name. When an answer cites one, YakHack adds a note under the answer saying so, because it is not something said in a recording.

![An answer that cites questionnaire answers: the note under it says which passages are questionnaire answers](images/ask-questionnaire-answer.png)

## Good to know

- Ask finds passages by meaning, not by matching exact words, so "Kosten" also finds "6,2 Millionen Euro". A name or a rare term is found when the passage says it in similar words; there is no exact-word search.
- You only get passages from projects your teams may see; admins see everything.
- **Answers are saved** with their question and the checked sentences; see [Saved answers](#saved-answers) below.
- The [access log](processing-and-access-log.md) records that a question was asked, without its text; the saved answer above holds the text.

## Saved answers

Every answer is kept with its question, its passages and its checked sentences, so it can be looked up and cited later like a summary. **Saved answers** at the top of the Ask page lists them, newest first. Choose a project, or tick **Only my questions**; each row shows who asked, when, about what, and how its sentences were checked.

![Saved answers: two questions about Stadtfunk with their checks](images/saved-answers.png)

Click one to open it as it was answered: the answer, the checked sentences and the passages.

![A saved answer opened, with its checks and passages](images/saved-answer.png)

- Everyone who may see every project an answer quotes can read it, together with who asked. Losing access to one of those projects hides the answer.
- A struck-through source, or a note above a passage, means that the recording was transcribed again or deleted since, and the transcript no longer has these words.
- The person who asked and the editors of those projects can **Delete** it; it then disappears for everyone.
- An admin can switch saving off for a server (`CHAT_SAVE=off`); the page then says so.
