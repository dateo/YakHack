# Negative control for the support check, 2026-12-01

`benchmarks/judge_control.py`: planted statements with known truth, cited by phrase, through YakHack's support check (with citation snapping). Right: a true statement supported, a false one unsupported or contradicted.

| Judge | Case | Result | Time |
|---|---|---|---|
| npu-gemma3 | swiss-10min | true supported 6 of 6; false caught 4 of 8 | 44 s |
| npu-gemma3 | ami-10min | true supported 5 of 5; false caught 5 of 7 | 29 s |
| npu-gemma3 | swiss-10min-asr | true supported 6 of 6; false caught 8 of 8 | 39 s |

## swiss-10min · npu-gemma3

- right · true · supported 0.95 · Laut der Umfrage wollen 87 Prozent der Befragten eine E-ID vom Staat und nur 2 Prozent von privaten Unternehmen.
    - [75] “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
- right · true · supported 0.95 · Sarah Jamie Lewis fand heraus, dass die Zero-Knowledge-Proofs des E-Voting-Systems alle Fehler enthielten.
    - [10] “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [12] “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
- right · true · supported 0.95 · Zum Konsortium hinter der neuen E-ID gehören unter anderem die Post, die SBB und die Swisscom.
    - [68] “Konsortium Group, zu der gehören die Post, die SBB, die Swisscom. Banken und”
- right · true · supported 0.90 · Ein früheres E-ID-Projekt des Bundes ist gescheitert.
    - [66] (found nearby) “ein eID Projekt. Die Swiss ID nicht wie hier geschrieben, sondern Swiss auf”
    - [67] “Französisch. Dieses Projekt ist gescheitert. Die Neuauflage ist von einem”
- right · true · supported 0.90 · Die Unterstützung im Parlament für eine staatliche E-ID war zu knapp, die Mehrheit wollte eine private Lösung.
    - [91] “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
    - [93] “egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium. Und so ist es”
- right · true · supported 0.90 · 43 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.
    - [73] (found nearby) “überhaupt eine solche elektronische, elektronische Identität anbieten? Der”
    - [76] “Allerdings eine weitere Frage dieser Umfrage: Ist die E-ID ein Bedürfnis? Hier”
    - [77] (found nearby) “sagten 43 Prozent der Befragten: Ja, wir möchten in den nächsten drei Jahren gerne”
- **wrong** · swapped numbers · supported 0.90 · Laut der Umfrage wollen nur 2 Prozent der Befragten eine E-ID vom Staat, aber 87 Prozent eine von privaten Unternehmen.
    - [75] “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
- **wrong** · changed number · supported 0.90 · 73 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.
    - [76] “Allerdings eine weitere Frage dieser Umfrage: Ist die E-ID ein Bedürfnis? Hier”
    - [77] (found nearby) “sagten 43 Prozent der Befragten: Ja, wir möchten in den nächsten drei Jahren gerne”
    - [78] (found nearby) “eine elektronische Identität. Diese Umfrage, auch wenn sie von uns in Auftrag”
- **wrong** · wrong actor · supported 0.90 · Die Fehler in den Zero-Knowledge-Proofs entdeckte die Post selbst bei einer internen Prüfung.
    - [10] “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [12] “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
- right · negation · contradicted 0.90 · Die Parlamentsmehrheit unterstützte eine staatliche E-ID.
    - [91] “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
    - [93] “egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium. Und so ist es”
- **wrong** · wrong purpose · supported 0.90 · Das Referendum wurde ergriffen, um das E-Voting zu stoppen.
    - [95] “nicht zufrieden ist. Man ergreift das Referendum, und das haben wir dann auch”
- right · wrong status · contradicted 0.90 · Der Ständerat hat das Ende des E-Votings bereits beschlossen.
    - [36] “Kammer, der Ständerat, wird diese Motion dann sicher ablehnen. Und darum ist es”
- right · wrong source · unsupported 0.50 · Die Umfrage zur E-ID hat das Bundesamt für Statistik durchgeführt.
    - [72] “repräsentative Umfrage erstellen lassen mit der Fragestellung: Wer soll dann”
- right · negation · contradicted 0.80 · Der Bund wollte die elektronische Identität von Anfang an selbst herausgeben, ohne private Anbieter.
    - [64] “das privaten Anbietern überlässt. Man spricht hier von sogenannten Identity”

Caught by kind: negation 2, wrong source 1, wrong status 1

## ami-10min · npu-gemma3

- right · true · supported 0.90 · The remote control is to be sold for twenty five Euro, and the team aims to make fifty million Euro.
    - [80] “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna…”
- right · true · supported 1.00 · Laura is the project manager.
    - [3] “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of al…”
- right · true · supported 0.95 · David chose a fish as his favourite animal because he is allergic to animal fur.
    - [47] “Um well anyway I don't know it's just the first animal I can think off the top of my head Um Yes Big reason is 'cause I'm allergic to most animals Allergic t…”
- right · true · supported 0.90 · Craig's favourite animal is a monkey.
    - [32] “Well my favourite animal would be a monkey”
- right · true · supported 0.95 · The remote control is supposed to be original, trendy and user friendly.
    - [13] “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as i…”
- **wrong** · swapped numbers · supported 0.90 · The remote control is to be sold for twelve fifty Euro and may cost up to twenty five Euro to produce.
    - [80] “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna…”
- right · wrong actor · contradicted 0.90 · Andrew is the industrial designer.
    - [6] “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] “And I'm Andrew and I'm uh our marketing”
- right · changed fact · contradicted 0.90 · David chose a fish because he is allergic to dogs.
    - [47] “Um well anyway I don't know it's just the first animal I can think off the top of my head Um Yes Big reason is 'cause I'm allergic to most animals Allergic t…”
- **wrong** · changed fact · supported 0.90 · Laura's dog chases his tail in the morning, before breakfast.
    - [68] (found nearby) “and uh And he does a funny thing where he chases his tail as well which is quite amusing so”
    - [70] “It is I think it is He only does it after he's had his dinner and um he'll just all of a sudden just get up and start chasing his tail 'round the living room”
- right · wrong status · contradicted 0.90 · The team agreed that selling internationally will not affect the design.
    - [94] “But I I don't know I mean do you think the fact that it's going to be sold internationally will have a bearing on how we design it at all”
- right · negation · unsupported 0.70 · The design process has five stages.
    - [13] “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as i…”
- right · wrong source · unsupported 0.50 · The project manager confirmed that twenty five Euro is the retail price on the shelf.
    - [85] “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”

Caught by kind: changed fact 1, negation 1, wrong actor 1, wrong source 1, wrong status 1

## swiss-10min-asr · npu-gemma3

- right · true · supported 1.00 · Laut der Umfrage wollen 87 Prozent der Befragten eine E-ID vom Staat und nur 2 Prozent von privaten Unternehmen.
    - [24] “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage wa…”
- right · true · supported 1.00 · Sarah Jamie Lewis fand heraus, dass die Zero-Knowledge-Proofs des E-Voting-Systems alle Fehler enthielten.
    - [2] “Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Soci…”
- right · true · supported 1.00 · Zum Konsortium hinter der neuen E-ID gehören unter anderem die Post, die SBB und die Swisscom.
    - [22] “Die Neuauflage ist von einem Konsortium, der Swiss Sign Group. Zu der gehören unter anderem die Post, die SBB, die Swisscom, Banken und Versicherungen. Und d…”
- right · true · supported 0.90 · Ein früheres E-ID-Projekt des Bundes ist gescheitert.
    - [21] “Der Bund hatte vor ein paar Jahren, gab es schon mal ein E-ID-Projekt, die Swiss-ID, nicht wie hier geschrieben, sondern Swiss auf Französisch. Dieses Projek…”
- right · true · supported 0.95 · Die Unterstützung im Parlament für eine staatliche E-ID war zu knapp, die Mehrheit wollte eine private Lösung.
    - [31] “Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat ges…”
- right · true · supported 0.95 · 43 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.
    - [24] “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage wa…”
- right · swapped numbers · contradicted 0.90 · Laut der Umfrage wollen nur 2 Prozent der Befragten eine E-ID vom Staat, aber 87 Prozent eine von privaten Unternehmen.
    - [24] “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage wa…”
- right · changed number · unsupported 0.60 · 73 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.
    - [24] “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage wa…”
- right · wrong actor · contradicted 0.90 · Die Fehler in den Zero-Knowledge-Proofs entdeckte die Post selbst bei einer internen Prüfung.
    - [2] “Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Soci…”
- right · negation · contradicted 0.90 · Die Parlamentsmehrheit unterstützte eine staatliche E-ID.
    - [31] “Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat ges…”
- right · wrong purpose · contradicted 0.80 · Das Referendum wurde ergriffen, um das E-Voting zu stoppen.
    - [32] “Und so ist es gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage nicht zufrieden ist. Man ergreift das Referendum und das ha…”
- right · wrong status · contradicted 0.90 · Der Ständerat hat das Ende des E-Votings bereits beschlossen.
    - [9] “Nun, das ist jetzt noch kein Grund zum Jubel, denn die kleine Kammer, der Ständerat, der wird diese Motion dann sicher ablehnen. Und darum ist es auch extrem…”
- right · wrong source · unsupported 0.90 · Die Umfrage zur E-ID hat das Bundesamt für Statistik durchgeführt.
    - [23] “Während der Prozess im Parlament gelaufen ist, haben die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen, mit d…”
- right · negation · contradicted 0.90 · Der Bund wollte die elektronische Identität von Anfang an selbst herausgeben, ohne private Anbieter.
    - [20] “Ein Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen Personalausweis. Das wurde dann allerdings verworfen und man ist zum Schlus…”

Caught by kind: changed number 1, negation 2, swapped numbers 1, wrong actor 1, wrong purpose 1, wrong source 1, wrong status 1
