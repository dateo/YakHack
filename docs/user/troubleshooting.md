# Troubleshooting

## Start with Processing

Editors: open **Processing**. Its three cards say whether the search index, the language model and the audio storage answer, and what is wrong when one does not. See [Processing and the access log](processing-and-access-log.md).

## An upload is not processed

- Check the **Queue** on Processing: a job may still be waiting behind others (one recording is processed at a time), or have **Failed** with a reason.
- **Audio storage** unavailable: uploads cannot be stored or read. Ask your administrator.
- After a restart of YakHack the queue's history is gone. An upload that was still waiting is not lost: its audio stays in storage, and an admin can process it again.

## A recording has no summary

- **Write a summary** was off when it was uploaded, or the **language model** was unavailable. Use **Process again** on the recording page once the language model answers.

## The transcript looks wrong

- Speakers mixed up or all one speaker: check **Several speakers** in the project's **Settings**, and that its regular speakers are entered. Then **Process again**.
- Words misheard: try the other **Speech recognition** in Settings (Whisper is more accurate for German, Parakeet for English), then **Process again**. Poor audio and people talking over each other also cost accuracy.

## Ask does not find something

- Check **About**: the question may be limited to one project or recording.
- You only get passages from projects your teams may see.
- Try other words, or ask about what was said rather than about the conversation as a whole.
- A recording that is still processing is not searchable yet.

## A project is missing

You see a project only if one of your teams is assigned to it. An admin can check its **Teams**.
