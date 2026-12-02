# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 94% de function words; statements quote_failed 1, supported 10 | 64 s | 12 | 2656 / 16384 | 242 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'politics', 3 topics, 2 persons | 6 s | 1 | 1959 / 16384 | 15 words |  |
| npu-gemma3 | ami-10min | summary | 6% en function words; statements supported 11 | 58 s | 12 | 2614 / 16384 | 268 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Design Discussion', 4 topics, 3 persons | 6 s | 1 | 1591 / 16384 | 18 words |  |
| npu-gemma3 | swiss-10min-asr | summary | 97% de function words; statements supported 12 | 62 s | 13 | 2456 / 16384 | 246 words |  |
| npu-gemma3 | swiss-10min-asr | categories | ok: genre 'politics', 3 topics, 2 persons | 6 s | 1 | 2011 / 16384 | 16 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress behandelt die komplizierte Thematik der E-Voting-Strategie in der Schweiz. Die Folge beginnt mit einer Diskussion über ein Leak von Code und dessen Auswirkungen auf ein E-Voting-System, das ursprünglich von verschiedenen Organisationen entwickelt wurde. Dabei wird auf einen schwerwiegenden Fehler im Code der Zero Knowledge Proofs hingewiesen, die als Rückgrat des Systems gedacht waren. Diese Fehler wurden durch ein Leak entdeckt und ermöglichten es Sicherheitsforschern wie Sarah Jamie Lewis von der Open Privacy Research Society, das System gründlich zu analysieren und zu konstatieren, dass alle Implementierungen fehlerhaft seien. Das Ergebnis sei „Burn it with fire“ gewesen – die Zerstörung des Systems sei die einzig sinnvolle Option gewesen. Obwohl der Sprecher sich als Kryptolazie bezeichnet und die Materie nicht versteht, betont er, dass ein System, das mit ungelösten Sicherheitslücken funktioniert, grundsätzlich fehlerhaft ist. Die Episode lenkt dann den Fokus auf die Frage nach einer staatlichen elektronischen Identität (E-ID) in der Schweiz. Es wird hervorgehoben, dass zwar eine Mehrheit der Bevölkerung eine E-ID vom Staat wünscht, aber das Vertrauen in private Unternehmen sei deutlich geringer. Die politische Unterstützung für eine staatliche Lösung ist jedoch zu schwach und die Parlamentsmehrheit bevorzugt eine Lösung mit dem privaten Swisser-Konsortium. Als Reaktion darauf wurde ein Referendum initiiert, um die E-Voting-Strategie zu stoppen und den Stand der Technik neu bewerten zu lassen. Abschließend wird erwähnt, dass trotz der politischen Herausforderungen weiterhin Initiativen für das E-Voting-Moratorium verfolgt werden.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress behandelt die komplizierte Thematik der E-Voting-Strategie in der Schweiz.
    - [2] (found nearby) 00:13 ? · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
    - [3] 00:17 ? · “ist, kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweet”
    - [10] 01:01 ? · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [12] (found nearby) 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
2. **supported** 0.90 · Die Folge beginnt mit einer Diskussion über ein Leak von Code und dessen Auswirkungen auf ein E-Voting-System, das ursprünglich von verschiedenen Organisationen entwickelt wurde.
    - [1] 00:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [2] 00:13 ? · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
    - [4] 00:21 ? · “geschrieben wurde, natürlich klar, weil da war's ja wirklich public. Aber vorher kam”
    - [5] (found nearby) 00:26 ? · “man ja nur über das NDA zu den Code. Und es verletzt übrigens Copyright, wenn ihr”
    - [10] 01:01 ? · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [12] (found nearby) 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
3. **supported** 0.95 · Dabei wird auf einen schwerwiegenden Fehler im Code der Zero Knowledge Proofs hingewiesen, die als Rückgrat des Systems gedacht waren.
    - [11] 01:05 ? · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
    - [14] (found nearby) 01:23 ? · “Denn die Zero Knowledge Proofs, die versichern, dass jemand nur einmal”
4. **supported** 0.95 · Diese Fehler wurden durch ein Leak entdeckt und ermöglichten es Sicherheitsforschern wie Sarah Jamie Lewis von der Open Privacy Research Society, das System gründlich zu analysieren und zu konstatieren, dass alle Implementierungen fehlerhaft seien.
    - [7] (found nearby) 00:43 ? · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”
    - [9] (found nearby) 00:55 ? · “Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver und”
    - [10] 01:01 ? · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
5. **quote_failed** 0.95 · Das Ergebnis sei „Burn it with fire“ gewesen – die Zerstörung des Systems sei die einzig sinnvolle Option gewesen.
    - quoted words not in the passage: ['Burn it with fire']
    - [11] (found nearby) 01:05 ? · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
    - [15] (found nearby) 01:26 ? · “abstimmen kann, dass seine Stimme richtig gezählt wurde. Dass das Gesamtergebnis”
6. **supported** 0.90 · Obwohl der Sprecher sich als Kryptolazie bezeichnet und die Materie nicht versteht, betont er, dass ein System, das mit ungelösten Sicherheitslücken funktioniert, grundsätzlich fehlerhaft ist.
    - [19] 01:47 ? · “man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie einen komischen”
    - [18] 01:43 ? · “Kryptolaie. Ich verstehe die ganze Kryptosache nicht. Aber ich verstehe, wenn”
7. **supported** 0.90 · Die Episode lenkt dann den Fokus auf die Frage nach einer staatlichen elektronischen Identität (E-ID) in der Schweiz.
    - [47] 04:26 ? · “noch ein Kampf. Die Problematik liegt dabei, dass... Der Bund möchte gerne eine”
    - [48] (found nearby) 04:35 ? · “elektronische Identität anbieten, aber es ist umstritten, wie diese Identität”
    - [63] (found nearby) 06:10 ? · “gekommen, die beste Lösung für eine elektronische Identität sei es, dass man”
    - [65] 06:20 ? · “Providern. Der Bund hatte vor ein paar Jahren, gab es schon mal, gab es schon mal”
8. **supported** 0.90 · Es wird hervorgehoben, dass zwar eine Mehrheit der Bevölkerung eine E-ID vom Staat wünscht, aber das Vertrauen in private Unternehmen sei deutlich geringer.
    - [74] 07:25 ? · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
    - [75] 07:31 ? · “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
    - [76] 07:38 ? · “Allerdings eine weitere Frage dieser Umfrage: Ist die E-ID ein Bedürfnis? Hier”
9. **supported** 0.90 · Die politische Unterstützung für eine staatliche Lösung ist jedoch zu schwach und die Parlamentsmehrheit bevorzugt eine Lösung mit dem privaten Swisser-Konsortium.
    - [90] 09:09 ? · “einige Unterstützer. Das sind Parlamentarier, die haben unsere Anliegen”
    - [91] 09:15 ? · “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
    - [93] (found nearby) 09:26 ? · “egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium. Und so ist es”
10. **supported** 0.90 · Als Reaktion darauf wurde ein Referendum initiiert, um die E-Voting-Strategie zu stoppen und den Stand der Technik neu bewerten zu lassen.
    - [36] 03:19 ? · “Kammer, der Ständerat, wird diese Motion dann sicher ablehnen. Und darum ist es”
    - [37] (found nearby) 03:25 ? · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
    - [39] 03:38 ? · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
    - [40] 03:43 ? · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”
    - [95] 09:40 ? · “nicht zufrieden ist. Man ergreift das Referendum, und das haben wir dann auch”
11. **supported** 0.90 · Abschließend wird erwähnt, dass trotz der politischen Herausforderungen weiterhin Initiativen für das E-Voting-Moratorium verfolgt werden.
    - [37] (found nearby) 03:25 ? · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
    - [38] 03:32 ? · “bei der wir eigentlich wollen, dass das E-Voting für die nächsten n Jahre auf Eis”
    - [40] (found nearby) 03:43 ? · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "e-id", "cryptography"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```

## ami-10min · summary · npu-gemma3

Die Podcast-Episode „ES2002a: remote control design kick-off“ beginnt mit einer Einführung der Teammitglieder durch Projektmanagerin Laura, die sich selbst und die anderen stellt, wobei David als Industrial Designer, Andrew als Marketingexperte und Craig als User Interface Experte identifiziert wird. Das Projekt besteht darin, einen neuen Fernbedienung zu entwerfen, der originell, trendig und benutzerfreundlich sein soll. Die Aufgabe wird in drei Phasen unterteilt, wobei die Teammitglieder zunächst individuelle Arbeiten leisten und dann zusammen über deren Ergebnisse diskutieren werden.

Um das kreative Denken anzuregen, erhalten die Teilnehmer eine Aufgabe: Sie sollen ihr Lieblings Tier zeichnen und dessen Eigenschaften zusammenfassen. Die Antworten der Teilnehmer sind vielfältig: David wählt einen Beagle aufgrund seiner Anhänglichkeit, Persönlichkeit und Gesundheit, Craig ein Affe wegen seiner Niedlichkeit und der Möglichkeit einer apokalyptischen Zukunft und Laura ihren eigenen Hund, um dessen Liebenswürdigkeit, Freundlichkeit und Größe zu beschreiben. Das Gespräch wird durch eine Reihe von humorvollen Momenten geprägt, beispielsweise als David über die Zeichnung seines Beagles spricht, oder als er sich über seine Allergie gegen Tierhaare lustig macht.

Die Diskussion konzentriert sich auf den finanziellen Aspekt des Projekts: Die Fernbedienung soll für 25 Euro verkauft werden und die Kosten dürfen nicht über 12,50 Euro liegen. Es stellt sich heraus, dass der Verkaufspreis sowohl Großhandel als auch Einzelhandel umfassen kann. Dabei wird diskutiert, ob regionale Unterschiede im Design eine Rolle spielen könnten, insbesondere in Bezug auf Tastenlayouts und Symbole für verschiedene Sprachen. Die Teammitglieder erkennen an, dass die internationale Ausrichtung des Projekts zusätzliche Überlegungen erfordert und fragen sich, welche technischen Herausforderungen dabei auftreten können. Abschließend wird das Thema Finanzierung wiederholt, um Klarheit zu schaffen und die nächsten Schritte festzulegen.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · Die Podcast-Episode „ES2002a: remote control design kick-off“ beginnt mit einer Einführung der Teammitglieder durch Projektmanagerin Laura, die sich selbst und die anderen stellt, wobei David als Industrial Designer, Andrew als Marketingexperte und Craig als User Interface Experte identifiziert wird.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
    - [6] 01:17 Speaker A · “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] 01:21 Speaker D · “And I'm Andrew and I'm uh our marketing”
    - [10] 01:26 Speaker D · “expert”
    - [11] (found nearby) 01:29 Speaker B · “Great Okay Um so we're designing a new remote control and um Oh I have to record who's here actually So that's David Andrew and Craig isn't it”
    - [13] (found nearby) 01:48 Speaker B · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
2. **supported** 0.90 · Das Projekt besteht darin, einen neuen Fernbedienung zu entwerfen, der originell, trendig und benutzerfreundlich sein soll.
    - [13] 01:48 Speaker B · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
3. **supported** 0.95 · Die Aufgabe wird in drei Phasen unterteilt, wobei die Teammitglieder zunächst individuelle Arbeiten leisten und dann zusammen über deren Ergebnisse diskutieren werden.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
4. **supported** 0.90 · Um das kreative Denken anzuregen, erhalten die Teilnehmer eine Aufgabe: Sie sollen ihr Lieblings Tier zeichnen und dessen Eigenschaften zusammenfassen.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
5. **supported** 0.95 · Die Antworten der Teilnehmer sind vielfältig: David wählt einen Beagle aufgrund seiner Anhänglichkeit, Persönlichkeit und Gesundheit, Craig ein Affe wegen seiner Niedlichkeit und der Möglichkeit einer apokalyptischen Zukunft und Laura ihren eigenen Hund, um dessen Liebenswürdigkeit, Freundlichkeit und Größe zu beschreiben.
    - [28] (found nearby) 03:23 Speaker D · “A beagle”
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
    - [33] 04:27 Speaker C · “Then they're small cute and furry and uh when planet of the apes becomes real I'm gonna be up there with them”
    - [67] 06:53 Speaker B · “uh and he's quite quite wee as well so you know he can doesn't take up too much space Um”
6. **supported** 0.90 · Das Gespräch wird durch eine Reihe von humorvollen Momenten geprägt, beispielsweise als David über die Zeichnung seines Beagles spricht, oder als er sich über seine Allergie gegen Tierhaare lustig macht.
    - [28] (found nearby) 03:23 Speaker D · “A beagle”
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
    - [47] 05:18 Speaker A · “Um well anyway I don't know it's just the first animal I can think off the top of my head Um Yes Big reason is 'cause I'm allergic to most animals Allergic to animal fur so um fish was a natural choice”
7. **supported** 0.95 · Die Diskussion konzentriert sich auf den finanziellen Aspekt des Projekts: Die Fernbedienung soll für 25 Euro verkauft werden und die Kosten dürfen nicht über 12,50 Euro liegen.
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
8. **supported** 0.90 · Es stellt sich heraus, dass der Verkaufspreis sowohl Großhandel als auch Einzelhandel umfassen kann.
    - [81] (found nearby) 08:08 Speaker D · “'Kay”
    - [83] (found nearby) 08:17 Speaker B · “Sure”
    - [84] 08:19 Speaker D · “Uh so bas at twel Alright yeah Okay”
    - [86] 08:28 Speaker B · “All together”
9. **supported** 0.85 · Dabei wird diskutiert, ob regionale Unterschiede im Design eine Rolle spielen könnten, insbesondere in Bezug auf Tastenlayouts und Symbole für verschiedene Sprachen.
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
    - [102] 09:24 Speaker B · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
10. **supported** 0.80 · Die Teammitglieder erkennen an, dass die internationale Ausrichtung des Projekts zusätzliche Überlegungen erfordert und fragen sich, welche technischen Herausforderungen dabei auftreten können.
    - [105] (found nearby) 09:28 Speaker D · “I don't know”
    - [107] 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
    - [109] 09:40 Speaker D · “Yeah”
    - [111] (found nearby) 09:42 Speaker D · “Yeah And then a and then al the other thing international is on top of the price I'm thinking”
11. **supported** 0.90 · Abschließend wird das Thema Finanzierung wiederholt, um Klarheit zu schaffen und die nächsten Schritte festzulegen.
    - [76] 07:28 Speaker B · “Maybe Right um where did you find this Just down here Yeah”
    - [79] (found nearby) 07:45 Speaker B · “Okay uh we now need to discuss the project finance Um”
    - [81] (found nearby) 08:08 Speaker D · “'Kay”
    - [82] 08:16 Speaker D · “Um can we just go over that again”
    - [83] 08:17 Speaker B · “Sure”

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Design Discussion",
  "topics": ["Product Design", "User Interface", "Marketing", "Finance"],
  "public_persons": ["Laura", "David", "Craig"]
}
```

## swiss-10min-asr · summary · npu-gemma3

Die Podcast-Episode des Chaos Communication Congress thematisiert die komplexen Netzpolitik- und E-Voting-Diskussionen in der Schweiz, wobei ein besonderer Fokus auf den Schwachstellen von vermeintlich sicheren elektronischen Abstimmungssystemen und dem Kampf um eine staatlich kontrollierte digitale Identität liegt. Die Folge beginnt mit der Feststellung, dass frühere E-Voting-Lösungen schwerwiegende Sicherheitslücken enthielten und durch Leaks von Code nur möglich wurden, die Open Privacy Research Society diese Schwächen aufdeckte. Sarah Jamie Lewis stellte fest, dass alle Zero-Knowledge-Proofs in den Implementierungen fehlerhaft waren.

Der Sprecher äußert den Eindruck, ein solches System sei grundsätzlich unsicher und zuverlässig nicht funktionieren kann, da Fehler bei der Programmierung oft unerwartete Konsequenzen haben. Die Debatte um das E-Voting wird durch den Druck auf politische Akteure wie die Bundeskanzlei und die Post intensiviert. Das Parlament beschloss schließlich, das E-Voting abzubrechen, obwohl dies ohne Kenntnis der Schwachstellen oder deren Bekanntmachung hätte geschehen können.

Darüber hinaus beleuchtet der Sprecher die Frage nach einer staatlichen elektronischen Identität (E-ID), wobei eine Umfrage deutliche Äußerungen zeigt: Die Mehrheit der Bevölkerung bevorzugt eine E-ID vom Staat gegenüber privaten Anbietern wie Identity Providers. Ein früheres E-ID-Projekt der Swiss-ID scheiterte hingegen.

Die Digitale Gesellschaft und Public Beta haben sich aktiv für eine staatliche E-ID eingesetzt und versuchen, politische Einfluss auszuüben. Die Sprecher mobilisierten Unterstützung im Parlament und ergriffen schließlich das Referendum, um ihre Position zu verteidigen. Ein Nerd half bei der Unterschriftenammlung durch die Plattform WeCollect. Insgesamt wird die Notwendigkeit einer staatlich kontrollierten digitalen Identität betont und gleichzeitig auf die Gefahren von privaten Lösungen hingewiesen.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.95 · Die Podcast-Episode des Chaos Communication Congress thematisiert die komplexen Netzpolitik- und E-Voting-Diskussionen in der Schweiz, wobei ein besonderer Fokus auf den Schwachstellen von vermeintlich sicheren elektronischen Abstimmungssystemen und dem Kampf um eine staatlich kontrollierte digitale Identität liegt.
    - [1] 00:00 SPEAKER_00 · “kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweak geschrieben wurde, natürlich klar, weil da war es ja noch wirklich public. Aber vorher kam man ja nur über das NDA zu diesem Code. Und es verle…”
    - [2] 00:30 SPEAKER_00 · “Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver. Und stellvertretend dafü…”
    - [4] 01:22 SPEAKER_00 · “Das war auch mein Eindruck, als ich mir das System angeschaut habe, als Kryptoleihe. Ich verstehe die ganze Kryptosache nicht, aber ich verstehe, wenn man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie …”
2. **supported** 0.90 · Die Folge beginnt mit der Feststellung, dass frühere E-Voting-Lösungen schwerwiegende Sicherheitslücken enthielten und durch Leaks von Code nur möglich wurden, die Open Privacy Research Society diese Schwächen aufdeckte.
    - [2] 00:30 SPEAKER_00 · “Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver. Und stellvertretend dafü…”
3. **supported** 0.90 · Sarah Jamie Lewis stellte fest, dass alle Zero-Knowledge-Proofs in den Implementierungen fehlerhaft waren.
    - [2] 00:30 SPEAKER_00 · “Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver. Und stellvertretend dafü…”
4. **supported** 0.95 · Der Sprecher äußert den Eindruck, ein solches System sei grundsätzlich unsicher und zuverlässig nicht funktionieren kann, da Fehler bei der Programmierung oft unerwartete Konsequenzen haben.
    - [4] 01:22 SPEAKER_00 · “Das war auch mein Eindruck, als ich mir das System angeschaut habe, als Kryptoleihe. Ich verstehe die ganze Kryptosache nicht, aber ich verstehe, wenn man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie …”
    - [6] 01:52 SPEAKER_00 · “Und nun die Post, die liest jetzt wirklich dieses Twitter, weil ein paar Tage später stellt sich heraus, ah, war nicht so schlimm, Fehler behoben, schwamm drüber. Das Problem ist halt, und das Softwareentwicklung weiß…”
    - [8] 02:41 SPEAKER_00 · “Und an dieses Bild habe ich dann auch noch gedacht, als der Nationalrat, das heißt die kleine Kammer unseres nationalen Parlaments, die große Kammer, Entschuldigung, beschlossen hatte, das E-Voting abzubrechen.”
5. **supported** 0.90 · Die Debatte um das E-Voting wird durch den Druck auf politische Akteure wie die Bundeskanzlei und die Post intensiviert.
    - [7] 02:15 SPEAKER_00 · “Und das Kernproblem war jetzt eigentlich, dass dieses ganze System so live gegangen wäre, hätten wir nicht massiven Druck auf die Bundeskanzlei, auf die Post, auf Skittl und auf alle anderen Akteure, auf die Parlament…”
6. **supported** 0.90 · Das Parlament beschloss schließlich, das E-Voting abzubrechen, obwohl dies ohne Kenntnis der Schwachstellen oder deren Bekanntmachung hätte geschehen können.
    - [7] 02:15 SPEAKER_00 · “Und das Kernproblem war jetzt eigentlich, dass dieses ganze System so live gegangen wäre, hätten wir nicht massiven Druck auf die Bundeskanzlei, auf die Post, auf Skittl und auf alle anderen Akteure, auf die Parlament…”
    - [8] 02:41 SPEAKER_00 · “Und an dieses Bild habe ich dann auch noch gedacht, als der Nationalrat, das heißt die kleine Kammer unseres nationalen Parlaments, die große Kammer, Entschuldigung, beschlossen hatte, das E-Voting abzubrechen.”
7. **supported** 0.95 · Darüber hinaus beleuchtet der Sprecher die Frage nach einer staatlichen elektronischen Identität (E-ID), wobei eine Umfrage deutliche Äußerungen zeigt: Die Mehrheit der Bevölkerung bevorzugt eine E-ID vom Staat gegenüber privaten Anbietern wie Identity Providers.
    - [12] 03:38 SPEAKER_01 · “Genau. Ich nehme euch mit nach Bern. Wir sprechen kurz über die E-ID.”
    - [14] 04:08 SPEAKER_01 · “ist immer noch ein Kampf. Die Problematik liegt dabei, dass der Bund möchte gerne eine elektronische Identität anbieten, aber es ist umstritten, wie diese Identität gestaltet werden soll und auch wie der Funktionsumfa…”
    - [16] 04:44 SPEAKER_01 · “Bei der eID geht es nicht um das, die eID ist kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer Ausweispflicht tätigen kann. Zum Beispiel rechtsgültige Verträge abschließen oder auch bei Untersch…”
    - [19] 05:31 SPEAKER_01 · “Zwei Schlagworte sind in diesen Dokumenten immer wieder vorgekommen. Eine elektronische Identität muss sicher und vertrauenswürdig sein.”
    - [20] (found nearby) 05:42 SPEAKER_01 · “Ein Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen Personalausweis. Das wurde dann allerdings verworfen und man ist zum Schluss gekommen, die beste Lösung für eine elektronische Identitä…”
    - [23] 06:45 SPEAKER_01 · “Während der Prozess im Parlament gelaufen ist, haben die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen, mit der Fragestellung, ja, wer soll dann überhaupt eine solche el…”
    - [24] (found nearby) 07:10 SPEAKER_01 · “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage war auch noch, ist die E-ID ein Bedürfnis? Hier sagten 43% der…”
    - [25] 07:38 SPEAKER_01 · “Diese Umfrage, auch wenn sie von uns in Auftrag gegeben worden ist, ist sehr spannend, weil wir hatten vorhin das Thema sicher und vertrauenswürdig und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei einer el…”
8. **supported** 0.90 · Ein früheres E-ID-Projekt der Swiss-ID scheiterte hingegen.
    - [21] 06:05 SPEAKER_01 · “Der Bund hatte vor ein paar Jahren, gab es schon mal ein E-ID-Projekt, die Swiss-ID, nicht wie hier geschrieben, sondern Swiss auf Französisch. Dieses Projekt ist gescheitert.”
9. **supported** 0.95 · Die Digitale Gesellschaft und Public Beta haben sich aktiv für eine staatliche E-ID eingesetzt und versuchen, politische Einfluss auszuüben.
    - [27] 08:17 SPEAKER_01 · “Wir haben dann in der entsprechenden vorbereitenden Kommission im Parlament versucht, unsere Stimme geltend zu machen.”
    - [29] 08:49 SPEAKER_00 · “Wir hatten auch einige”
    - [31] (found nearby) 08:55 SPEAKER_01 · “Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat gesagt, uns ist das egal. Wir wollen eine private Lösung mit di…”
10. **supported** 0.90 · Die Sprecher mobilisierten Unterstützung im Parlament und ergriffen schließlich das Referendum, um ihre Position zu verteidigen.
    - [31] 08:55 SPEAKER_01 · “Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat gesagt, uns ist das egal. Wir wollen eine private Lösung mit di…”
    - [32] 09:17 SPEAKER_01 · “Und so ist es gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage nicht zufrieden ist. Man ergreift das Referendum und das haben wir dann auch gemacht. Die einen oder anderen von euch k…”
11. **supported** 0.80 · Ein Nerd half bei der Unterschriftenammlung durch die Plattform WeCollect.
    - [32] 09:17 SPEAKER_01 · “Und so ist es gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage nicht zufrieden ist. Man ergreift das Referendum und das haben wir dann auch gemacht. Die einen oder anderen von euch k…”
12. **supported** 0.90 · Insgesamt wird die Notwendigkeit einer staatlich kontrollierten digitalen Identität betont und gleichzeitig auf die Gefahren von privaten Lösungen hingewiesen.
    - [16] 04:44 SPEAKER_01 · “Bei der eID geht es nicht um das, die eID ist kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer Ausweispflicht tätigen kann. Zum Beispiel rechtsgültige Verträge abschließen oder auch bei Untersch…”
    - [23] (found nearby) 06:45 SPEAKER_01 · “Während der Prozess im Parlament gelaufen ist, haben die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen, mit der Fragestellung, ja, wer soll dann überhaupt eine solche el…”
    - [24] (found nearby) 07:10 SPEAKER_01 · “Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage war auch noch, ist die E-ID ein Bedürfnis? Hier sagten 43% der…”
    - [25] 07:38 SPEAKER_01 · “Diese Umfrage, auch wenn sie von uns in Auftrag gegeben worden ist, ist sehr spannend, weil wir hatten vorhin das Thema sicher und vertrauenswürdig und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei einer el…”

## swiss-10min-asr · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "digital identity", "cybersecurity"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```
