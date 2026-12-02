# Language models for summaries and categories, 2026-12-02

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | ami-10min | summary | 98% en function words; statements contradicted 1, supported 12, unsupported 1 | 72 s | 15 | 2629 / 16384 | 239 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Design Meeting', 3 topics, 3 persons | 6 s | 1 | 1591 / 16384 | 17 words |  |
| npu-gemma3 | ami-10min-asr | summary | 99% en function words; statements supported 12, unsupported 1 | 60 s | 14 | 3385 / 16384 | 253 words |  |
| npu-gemma3 | ami-10min-asr | categories | ok: genre 'Design Thinking', 3 topics, 1 persons | 5 s | 1 | 1627 / 16384 | 15 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## ami-10min · summary · npu-gemma3

The podcast episode, titled “ES2002a: remote control design kick-off,” centers around a project team’s initial discussion regarding the design of a new remote control. Laura, the project manager, initiated the meeting to introduce the team members: David as an industrial designer, Andrew as marketing, and Craig as a User Interface expert. The core brief is to create an original, trendy, and user-friendly remote control design.

The team began with a low-pressure icebreaker activity – drawing their favorite animal and describing its key characteristics. David chose a beagle, emphasizing its affectionate nature and robust health. Craig selected a monkey, citing its small size, cuteness, and potential role in an apocalyptic scenario.  David initially struggled to draw accurately, leading to humorous misinterpretations of his sketch by the team. 

The conversation then shifted to the project’s financial aspects. The target selling price is twenty-five Euros, with a goal of generating fifty million Euros in sales.  It's understood that the retail price will likely be determined by individual retailers rather than the design team. 

A significant discussion emerged concerning international considerations for the remote control’s design. David highlighted potential variations in keypad layouts and symbols based on different regional languages and character sets. The team acknowledged that varying market demands across regions could impact both the design complexity and ultimately, its appeal.  The episode concluded with a brief exploration of potential production costs versus retail prices, leaving the project’s overall direction somewhat uncertain.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.95 · The podcast episode, titled “ES2002a: remote control design kick-off,” centers around a project team’s initial discussion regarding the design of a new remote control.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
2. **supported** 1.00 · Laura, the project manager, initiated the meeting to introduce the team members: David as an industrial designer, Andrew as marketing, and Craig as a User Interface expert.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
    - [6] 01:17 Speaker A · “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] 01:21 Speaker D · “And I'm Andrew and I'm uh our marketing”
    - [10] 01:26 Speaker D · “expert”
3. **supported** 0.95 · The core brief is to create an original, trendy, and user-friendly remote control design.
    - [13] 01:48 Speaker B · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
4. **supported** 0.90 · The team began with a low-pressure icebreaker activity – drawing their favorite animal and describing its key characteristics.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
    - [21] 02:46 Speaker D · “I will go That's fine”
5. **supported** 0.90 · David chose a beagle, emphasizing its affectionate nature and robust health.
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
6. **contradicted** 0.90 · Craig selected a monkey, citing its small size, cuteness, and potential role in an apocalyptic scenario.
    - [32] 04:14 Speaker C · “Well my favourite animal would be a monkey”
7. **supported** 0.85 · David initially struggled to draw accurately, leading to humorous misinterpretations of his sketch by the team.
    - [36] 04:40 Speaker A · “There's too much gear”
    - [54] 05:49 Speaker D · “Superb sketch by the way”
    - [55] 05:51 Speaker A · “Tail's a bit big I think”
    - [56] 05:54 Speaker B · “I was gonna choose a dog as well But I'll just draw a different kind of dog M my favourite animal is my own dog at home Um”
    - [57] 05:59 Speaker D · “Yep”
    - [58] 06:06 Speaker B · “That doesn't really look like him actually”
    - [59] 06:12 Speaker B · “He looks more like a pig actually”
    - [60] 06:15 Speaker B · “Ah well”
    - [61] 06:18 Speaker D · “I see a dog in there Yep”
8. **supported** 0.90 · The conversation then shifted to the project’s financial aspects.
    - [79] 07:45 Speaker B · “Okay uh we now need to discuss the project finance Um”
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
    - [81] 08:08 Speaker D · “'Kay”
    - [82] 08:16 Speaker D · “Um can we just go over that again”
9. **supported** 0.90 · The target selling price is twenty-five Euros, with a goal of generating fifty million Euros in sales.
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
10. **supported** 0.90 · It's understood that the retail price will likely be determined by individual retailers rather than the design team.
    - [90] 08:44 Speaker B · “the um the retailer to uh sell it for whatever price they want Um”
11. **supported** 0.85 · A significant discussion emerged concerning international considerations for the remote control’s design.
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
    - [102] 09:24 Speaker B · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
12. **supported** 0.90 · David highlighted potential variations in keypad layouts and symbols based on different regional languages and character sets.
    - [100] (found nearby) 09:08 Speaker D · “Well right away I'm wondering if there's um th th uh like with D_V_D_ players if there are zones Um f frequencies or something um as well as uh characters um different uh keypad styles and s symbols”
    - [103] 09:24 Speaker A · “Hmm”
    - [105] 09:28 Speaker D · “I don't know”
    - [107] (found nearby) 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
13. **supported** 0.90 · The team acknowledged that varying market demands across regions could impact both the design complexity and ultimately, its appeal.
    - [106] 09:31 Speaker D · “Yeah”
    - [107] 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
    - [108] 09:40 Speaker B · “Yeah yeah Okay”
    - [109] 09:40 Speaker D · “Yeah”
    - [110] 09:41 Speaker A · “So possibly”
    - [111] 09:42 Speaker D · “Yeah And then a and then al the other thing international is on top of the price I'm thinking”
    - [112] 09:50 Speaker D · “the price might might appeal to a certain market in one region whereas in another it'll be different so”
14. **unsupported** 0.60 · The episode concluded with a brief exploration of potential production costs versus retail prices, leaving the project’s overall direction somewhat uncertain.
    - [84] 08:19 Speaker D · “Uh so bas at twel Alright yeah Okay”
    - [85] 08:25 Speaker D · “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”
    - [86] 08:28 Speaker B · “All together”
    - [87] 08:34 Speaker B · “Um I dunno I imagine That's a good question”
    - [88] 08:38 Speaker D · “Our sale our sale anyway Yeah okay okay”
    - [89] 08:39 Speaker B · “I imagine it probably is our sale actually because it's probably up to the”
    - [76] 07:28 Speaker B · “Maybe Right um where did you find this Just down here Yeah”

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Design Meeting",
  "topics": ["Product Design", "User Interface", "Marketing"],
  "public_persons": ["Laura", "David", "Andrew"]
}
```

## ami-10min-asr · summary · npu-gemma3

This podcast episode, titled “ES2002a: remote control design kick-off,” focuses on the initial planning stages for a new remote control design project. The meeting is attended by Laura (the project manager), David (the industrial designer), and Greg (the user interface expert). They quickly establish their roles and responsibilities, confirming that they’ve received the initial project announcement.

The core activity of the session is a creative exercise: each participant will draw their favorite animal and describe its key characteristics. David chooses a dog, highlighting its affectionate nature and friendly demeanor. Greg selects a beagle, emphasizing its willingness to accept physical affection and robust health. Laura initially struggles to decide but eventually opts for her own dog, describing it as somewhat pig-like in appearance yet possessing a cheerful personality and amusing tail-chasing habit.

Throughout the discussion, the team explores potential design considerations for international appeal and profitability. They acknowledge that selling prices could vary significantly across different markets and consider factors like language support (keypad styles) and regional preferences. The conversation pivots to financial projections, outlining a target retail price of twenty-five euros with an aim for fifteen million euro in sales. They discuss the production cost of twelve fifty euros, aiming to keep overall expenses below that figure. 

The team briefly touches on potential complexities related to international variations, such as differing button layouts and character support based on language requirements. The session concludes with a brief discussion about the project's scope and timeline, setting the stage for individual work followed by subsequent meetings.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **unsupported** 0.60 · This podcast episode, titled “ES2002a: remote control design kick-off,” focuses on the initial planning stages for a new remote control design project.
    - [3] 00:12 SPEAKER_03 · “Mm.”
2. **supported** 1.00 · The meeting is attended by Laura (the project manager), David (the industrial designer), and Greg (the user interface expert).
    - [17] 01:11 SPEAKER_03 · “Make sure that we all know each other. I'm Laura and I'm the project manager.”
    - [19] 01:17 SPEAKER_02 · “Hi, I'm David, and I'm supposed to be an industrial designer.”
    - [21] 01:22 SPEAKER_00 · “And I'm Andrew and I'm uh our marketing”
    - [22] (found nearby) 01:26 SPEAKER_00 · “Expert. I'm Greg and I'm user interface.”
3. **supported** 0.60 · They quickly establish their roles and responsibilities, confirming that they’ve received the initial project announcement.
    - [34] 02:12 SPEAKER_02 · “Um I just got the project announcement but the project.”
4. **supported** 0.90 · The core activity of the session is a creative exercise: each participant will draw their favorite animal and describe its key characteristics.
    - [37] (found nearby) 02:24 SPEAKER_03 · “So we're gonna have like Individual work and then a meeting about it.”
    - [40] 02:34 SPEAKER_03 · “And at this point we get try out the whiteboard over there.”
    - [43] (found nearby) 02:41 SPEAKER_03 · “You get to draw your favorite animal and”
5. **supported** 0.90 · David chooses a dog, highlighting its affectionate nature and friendly demeanor.
    - [60] 03:45 SPEAKER_00 · “Physical affection.”
6. **supported** 0.95 · Greg selects a beagle, emphasizing its willingness to accept physical affection and robust health.
    - [58] (found nearby) 03:40 SPEAKER_00 · “High priority for any animal for me is that they”
    - [61] 03:47 SPEAKER_00 · “From Their family.”
    - [64] (found nearby) 03:55 SPEAKER_00 · “Be fit, and in robust good health. So this is blue.”
7. **supported** 0.95 · Laura initially struggles to decide but eventually opts for her own dog, describing it as somewhat pig-like in appearance yet possessing a cheerful personality and amusing tail-chasing habit.
    - [93] 05:57 SPEAKER_03 · “But I'll just draw a different kind of dog. Mm my favorite animal is my own dog at home.”
    - [94] 06:04 SPEAKER_03 · “Um”
    - [95] 06:07 SPEAKER_03 · “That doesn't really look like him actually.”
    - [96] 06:13 SPEAKER_03 · “He looks more like a pig, actually.”
    - [97] 06:15 SPEAKER_03 · “Oh well.”
    - [98] 06:18 SPEAKER_00 · “I see a dog in there.”
    - [99] 06:20 SPEAKER_03 · “Oh, that's very good of you.”
    - [100] 06:22 SPEAKER_00 · “Now I see a rooster.”
    - [101] 06:28 SPEAKER_03 · “Mm.”
    - [102] 06:33 SPEAKER_00 · “Kind is it?”
    - [103] 06:34 SPEAKER_03 · “Um He's a mixture. Of uh various things. Um”
    - [104] 06:39 SPEAKER_03 · “And what do I like about him? Um”
    - [105] 06:43 SPEAKER_03 · “That's supposed to suggest that his tail wags. Um he's very friendly and cheery and Always pleased to see you and Very kind of affectionate and”
    - [106] 06:52 SPEAKER_03 · “Um”
    - [107] 06:55 SPEAKER_03 · “Uh”
    - [108] 06:56 SPEAKER_03 · “And it's quite Quite we as well. So you know you can Doesn't take up too much space.”
8. **supported** 0.90 · Throughout the discussion, the team explores potential design considerations for international appeal and profitability.
    - [126] 08:00 SPEAKER_03 · “Fifte million euro.”
    - [127] (found nearby) 08:02 SPEAKER_03 · “Um so we're gonna be So in this one and international scale.”
9. **supported** 0.90 · They acknowledge that selling prices could vary significantly across different markets and consider factors like language support (keypad styles) and regional preferences.
    - [145] 09:11 SPEAKER_00 · “Uh like with D V D players if there are zones and stuff. Frequencies or something. Yeah.”
    - [146] 09:17 SPEAKER_00 · “Okay. As well as um”
    - [147] 09:20 SPEAKER_00 · “characters, um different uh”
    - [148] 09:23 SPEAKER_00 · “Keypad styles and”
    - [149] 09:24 SPEAKER_03 · “Simple. Well for remote control, do you think that would be I suppose it depends on how complicated our remote control is.”
    - [150] 09:31 SPEAKER_00 · “Mm.”
    - [151] 09:31 SPEAKER_02 · “It does make sense.”
    - [152] 09:33 SPEAKER_02 · “Maybe the design point of view because”
    - [153] 09:36 SPEAKER_02 · “Yeah.”
10. **supported** 0.90 · The conversation pivots to financial projections, outlining a target retail price of twenty-five euros with an aim for fifteen million euro in sales.
    - [126] 08:00 SPEAKER_03 · “Fifte million euro.”
    - [127] 08:02 SPEAKER_03 · “Um so we're gonna be So in this one and international scale.”
    - [128] 08:07 SPEAKER_03 · “And uh we don't want it to cost any more than uh twelve, fifty euro, so”
    - [129] 08:13 SPEAKER_03 · “Fifty percent of the selling price.”
11. **supported** 0.90 · They discuss the production cost of twelve fifty euros, aiming to keep overall expenses below that figure.
    - [127] 08:02 SPEAKER_03 · “Um so we're gonna be So in this one and international scale.”
    - [128] (found nearby) 08:07 SPEAKER_03 · “And uh we don't want it to cost any more than uh twelve, fifty euro, so”
    - [129] (found nearby) 08:13 SPEAKER_03 · “Fifty percent of the selling price.”
12. **supported** 0.90 · The team briefly touches on potential complexities related to international variations, such as differing button layouts and character support based on language requirements.
    - [146] 09:17 SPEAKER_00 · “Okay. As well as um”
    - [147] 09:20 SPEAKER_00 · “characters, um different uh”
    - [148] 09:23 SPEAKER_00 · “Keypad styles and”
    - [149] 09:24 SPEAKER_03 · “Simple. Well for remote control, do you think that would be I suppose it depends on how complicated our remote control is.”
    - [150] 09:31 SPEAKER_00 · “Mm.”
    - [151] 09:31 SPEAKER_02 · “It does make sense.”
    - [152] 09:33 SPEAKER_02 · “Maybe the design point of view because”
    - [153] 09:36 SPEAKER_02 · “Yeah.”
    - [154] (found nearby) 09:37 SPEAKER_02 · “More complicated characters like European languages, then you need more buttons.”
13. **supported** 0.80 · The session concludes with a brief discussion about the project's scope and timeline, setting the stage for individual work followed by subsequent meetings.
    - [36] 02:22 SPEAKER_03 · “Um”
    - [37] 02:24 SPEAKER_03 · “So we're gonna have like Individual work and then a meeting about it.”
    - [38] 02:28 SPEAKER_03 · “Um Repeat that. Process three times.”

## ami-10min-asr · categories · npu-gemma3

```json
{
  "genre": "Design Thinking",
  "topics": ["Product Design", "Marketing", "International Business"],
  "public_persons": ["Laura"]
}
```
