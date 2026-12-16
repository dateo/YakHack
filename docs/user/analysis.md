# Analysing recordings for a thesis

YakHack supports a qualitative content analysis (after Mayring or Kuckartz) of recordings such as interviews, focus groups or podcasts: you own the category system, the AI applies it and proposes new categories, and you decide. Everything the AI claims comes with the words it rests on, and everything you decide is recorded for your method chapter.

This guide follows one analysis from the research question to the files you hand in. Open **Analysis** in the sidebar.

![The Analysis page with one analysis, its research question, projects and codebook state](images/analysis-projects.png)

## 1. Before you start

- **Recordings:** the projects you analyse must be in YakHack and transcribed (Projects → upload). Check a few transcripts for speaker names and obvious recognition errors. Transcripts cannot be corrected in YakHack yet; note the errors and keep them in mind when you review codings.
- **Time:** coding takes the language model a few seconds per unit. As a rule of thumb, an hour-long recording coded by segment (about 700 units) takes about half an hour with Gemma 3 4B on the NPU and well over an hour with Gemma 3 12B on the processor. Plan runs overnight for a whole corpus.
- **Which model codes:** YakHack codes with the model the setup wizard chose for checking (Gemma 3 12B where the computer has the memory). The 4B model codes noticeably worse and reacts strongly to small changes of wording; prefer 12B for a thesis.

## 2. Create the analysis

**New analysis:** a title, your **research question** (the AI reads it with every unit), the **projects**, optionally a **period**, and the **unit of analysis**:

- *Segment:* one transcript segment, usually a sentence or two. Fine-grained; the default.
- *Speaker turn:* everything one person says until someone else speaks.
- *Passage:* about 120 words.

**Context** is how many units before and after the AI reads to understand a unit (it never codes them). Choose the **citation style** for your exports on the analysis page: APA 7 or a German author-date style.

## 3. Build the codebook

In the **Codebook** tab, add your categories from theory (*deductive*). For each:

- **Definition:** what the category means, in one or two sentences.
- **Coding rule:** when it applies, and how to tell it from neighbouring categories. This is where most disagreements are settled.
- **Anchor example:** a typical passage, word for word.

**Save draft**, then **Freeze version 1**. A frozen version never changes; every coding names the version it used. Tick "Code the corpus with it right away" to start coding, or start it later with **Code the corpus** in the Coding tab.

![The codebook: the research question, and a category with definition, coding rule and anchor example](images/analysis-codebook.png)

The **History** tab lists every change to the analysis and its codebook, with who made it and when.

The **Prompts** tab shows what the AI is told. You can add guidance (e.g. "code only explicit statements") and the language of its notes; the rules on evidence stay fixed.

## 4. Let the AI code, and check it

The **Coding** tab shows the run's progress and how many units each category got. Each coded unit shows the words the AI took as evidence (marked) and links to the moment in the recording. A code whose words are not in the unit is struck through: it does not count.

![A finished run: codes per category and the coded units with the words the AI took as evidence](images/analysis-coding.png)

Then **review** ("Review codings"): accept codes that fit, reject the ones that do not (say why), and add categories the AI missed. "Lowest self-rating first" puts the codes the model rated lowest on top. Each AI code shows the model's rating of itself as **rated high, medium or low** (high from 0.8, medium from 0.6); the review card shows the number. It is not a probability and is not used to count anything: how far the codes can be trusted is measured by the agreement with people (step 6). Every decision is kept with your name and the time.

![Reviewing codings: accept or reject each code, or add a category the AI missed](images/analysis-review.png)

**Learn from it:** turn an accepted code into an example, and a rejected one into a counter-example, with one click ("<category>: use as example" or "use as counter-example"). They go into the codebook draft and, with the next frozen version, into what the AI is told.

## 5. Let the material speak: new categories

Under a finished run, **Suggest categories** reads what the AI noted as relevant but not covered by any category, and proposes new (*inductive*) categories with a definition and an anchor example from the transcript. Accept them (edit first if you like) or discard them with a reason. Then freeze a new version and code again.

## 6. Measure agreement

A thesis needs to show that the coding is reliable. Under a finished run, **draw a sample** (e.g. 50 units). Two people code it **without seeing the AI's codes**: in YakHack ("Code"), or in a spreadsheet ("Download CSV to fill in", mark with 1 or x, then import). YakHack shows **Cohen's kappa per category**, AI against each person and the people against each other, and flags categories below 0.7: sharpen their definition or rule, freeze a new version and code again. Each kappa comes with its **95 % interval**: how far it could move with another sample of the same size. A wide interval means few units carry the category; report it with the kappa. **Krippendorff's alpha** stands next to it, for journals that ask for alpha.

**Compare two runs** in the Coding tab to see what a new codebook version or prompt changed, and how stable the coding is with the same settings.

## 7. Test hypotheses

In the **Hypotheses** tab, enter a statement such as "Die Sprecher argumentieren eher mit Datenschutz als mit Sicherheit." YakHack searches about 100 passages, judges each (supports, contradicts, neutral) with the words that show it, counts them per recording and speaker, and summarises both sides with the passages cited. It gives no verdict: read the passages. Statements about what is *said* work better than statements about the conversation as a whole.

Under the counts, YakHack gives the share of the relevant passages found on each side with a 95 % interval (Wilson). The interval covers only chance among the passages found, not what the search missed.

The summary of both sides carries the same badges as a recording's summary (see [What the checks mean](projects-and-recordings.md#what-the-checks-mean)). A box headed **Completeness not measured** states the limit: the counts are not shares of the corpus, because the search looks at up to 100 passages and can miss relevant ones, and how many it misses (its recall) has not been measured yet. A passage it did not find is no evidence against the statement.

## 8. Take it into your thesis

- **Codings as CSV** (under a run): one row per coding with quote, speaker, time, review and a citation. "(Excel ;)" for Excel with German settings.
- **Summary statements as CSV** (analysis page): the AI summaries' statements with their checks and reviews, how sure the check is (band and number), which model checked them, and passages the check found nearby.
- **For MAXQDA / ATLAS.ti (.qdpx):** the transcripts, codebook and codings after review, for further work in a QDA program.
- **Method appendix** (English or German): models, prompt and codebook versions, runs, reviews, agreement figures, how reliable the automatic steps are as far as YakHack measured them (transcription error rates, how many false statements the checking model catches, what was not measured), and which quality targets were met. Paste it into your appendix or convert it: `pandoc method-appendix.md -o method-appendix.docx`.

Transcribing a recording again after coding can change the words a coding rests on. The CSV files mark such rows (`quote_current`, `quotes_current`: no), and the `.qdpx` export leaves them out and says how many.

Check citation dates against the source's own listing: YakHack takes them from the audio file and may use the processing date instead.

## What to write in the method chapter

- That a language model applied your codebook and proposed categories, and **which model and versions** (from the method appendix).
- That **people decided** every change to the codebook, and reviewed the codings (how many, with which results).
- That the AI's codes needed **evidence from the unit** and were discarded otherwise.
- The **agreement** between the AI and people per category (kappa), and how you handled categories below the target.
- How accurate the **transcripts and checks** are, with the figures and their material from the appendix's reliability section, and what was not measured. A model's rating of itself is not a probability: don't report it as one.
