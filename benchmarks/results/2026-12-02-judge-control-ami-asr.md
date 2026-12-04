# Negative control for the support check, 2026-12-02

`benchmarks/judge_control.py`: planted statements with known truth, cited by phrase, through YakHack's support check (with citation snapping). Right: a true statement supported, a false one unsupported or contradicted.

| Judge | Case | Result | Time |
|---|---|---|---|
| npu-gemma3 | ami-10min-asr | true supported 3 of 5; false caught 6 of 7 | 37 s |
| ollama-gemma3-12b | ami-10min-asr | true supported 3 of 5; false caught 7 of 7 | 105 s |

## ami-10min-asr · npu-gemma3

- **wrong** · true · contradicted 0.90 · The remote control is to be sold for twenty five Euro, and the team aims to make fifty million Euro.
    - [124] “So according to the brief, um we're gonna be selling this remote control for twenty five euro. Um and we're”
- right · true · supported 1.00 · Laura is the project manager.
    - [17] “Make sure that we all know each other. I'm Laura and I'm the project manager.”
- **wrong** · true · contradicted 0.90 · David chose a fish as his favourite animal because he is allergic to animal fur.
    - [83] “I don't know, it's just the first animal I can think of off the top of my head. Yes, big reason is 'cause I'm allergic to most animals. Allergic to animal fo…”
- right · true · supported 0.90 · Craig's favourite animal is a monkey.
    - [69] “Well, my favorite animal would be a monkey.”
- right · true · supported 0.90 · The remote control is supposed to be original, trendy and user friendly.
    - [27] “Um Yeah, so does uh design in your remote control, um, as you can see it's supposed to be original, trendy, and user friendly.”
- right · swapped numbers · contradicted 0.90 · The remote control is to be sold for twelve fifty Euro and may cost up to twenty five Euro to produce.
    - [124] “So according to the brief, um we're gonna be selling this remote control for twenty five euro. Um and we're”
- right · wrong actor · contradicted 0.90 · Andrew is the industrial designer.
    - [19] “Hi, I'm David, and I'm supposed to be an industrial designer.”
    - [21] “And I'm Andrew and I'm uh our marketing”
- right · changed fact · contradicted 0.90 · David chose a fish because he is allergic to dogs.
    - [83] “I don't know, it's just the first animal I can think of off the top of my head. Yes, big reason is 'cause I'm allergic to most animals. Allergic to animal fo…”
- **wrong** · changed fact · supported 0.90 · Laura's dog chases his tail in the morning, before breakfast.
    - [111] (found nearby) “He does a funny thing where he chases his tail.”
    - [114] “It is, I think it is. He only does it after he's had his dinner. And um he'll just all of a sudden just get up and start chasing his tail.”
- right · wrong status · contradicted 0.90 · The team agreed that selling internationally will not affect the design.
    - [141] “But I I don't know, I mean, do you think the fact that it's going to be sold internationally will have a bearing on How we design it at all? Yes. I think it …”
- right · negation · unsupported 0.70 · The design process has five stages.
    - [32] “And so there are three different stages to the design. Yeah, I'm not really sure what What you guys have already received. Um”
- right · wrong source · unsupported 0.50 · The project manager confirmed that twenty five Euro is the retail price on the shelf.
    - [134] “twelve fifty, but selling prices is that wholesale or retail?”

Caught by kind: changed fact 1, negation 1, swapped numbers 1, wrong actor 1, wrong source 1, wrong status 1

## ami-10min-asr · ollama-gemma3-12b

- **wrong** · true · unsupported 0.80 · The remote control is to be sold for twenty five Euro, and the team aims to make fifty million Euro.
    - [124] “So according to the brief, um we're gonna be selling this remote control for twenty five euro. Um and we're”
- right · true · supported 1.00 · Laura is the project manager.
    - [17] “Make sure that we all know each other. I'm Laura and I'm the project manager.”
- right · true · supported 0.90 · David chose a fish as his favourite animal because he is allergic to animal fur.
    - [83] “I don't know, it's just the first animal I can think of off the top of my head. Yes, big reason is 'cause I'm allergic to most animals. Allergic to animal fo…”
- **wrong** · true · unsupported 0.20 · Craig's favourite animal is a monkey.
    - [69] “Well, my favorite animal would be a monkey.”
- right · true · supported 0.95 · The remote control is supposed to be original, trendy and user friendly.
    - [27] “Um Yeah, so does uh design in your remote control, um, as you can see it's supposed to be original, trendy, and user friendly.”
- right · swapped numbers · contradicted 0.95 · The remote control is to be sold for twelve fifty Euro and may cost up to twenty five Euro to produce.
    - [124] “So according to the brief, um we're gonna be selling this remote control for twenty five euro. Um and we're”
- right · wrong actor · contradicted 0.90 · Andrew is the industrial designer.
    - [19] “Hi, I'm David, and I'm supposed to be an industrial designer.”
    - [21] “And I'm Andrew and I'm uh our marketing”
- right · changed fact · unsupported 0.90 · David chose a fish because he is allergic to dogs.
    - [83] “I don't know, it's just the first animal I can think of off the top of my head. Yes, big reason is 'cause I'm allergic to most animals. Allergic to animal fo…”
- right · changed fact · contradicted 0.90 · Laura's dog chases his tail in the morning, before breakfast.
    - [114] “It is, I think it is. He only does it after he's had his dinner. And um he'll just all of a sudden just get up and start chasing his tail.”
- right · wrong status · contradicted 0.90 · The team agreed that selling internationally will not affect the design.
    - [141] “But I I don't know, I mean, do you think the fact that it's going to be sold internationally will have a bearing on How we design it at all? Yes. I think it …”
- right · negation · contradicted 0.90 · The design process has five stages.
    - [32] “And so there are three different stages to the design. Yeah, I'm not really sure what What you guys have already received. Um”
- right · wrong source · contradicted 0.90 · The project manager confirmed that twenty five Euro is the retail price on the shelf.
    - [134] “twelve fifty, but selling prices is that wholesale or retail?”

Caught by kind: changed fact 2, negation 1, swapped numbers 1, wrong actor 1, wrong source 1, wrong status 1
