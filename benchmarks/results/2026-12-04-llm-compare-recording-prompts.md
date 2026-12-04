# Language models for summaries and categories, 2026-12-04

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 98% de function words; statements supported 11 | 46 s | 12 | 2658 / 16384 | 212 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'Political Debate', 3 topics, 2 persons | 5 s | 1 | 1971 / 16384 | 17 words |  |
| npu-gemma3 | swiss-full | summary | 95% de function words; statements supported 5, uncited 4, unsupported 4 | 112 s | 12 | 11040 / 16384 | 283 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 3 persons | 51 s | 3 | 8418 / 16384 | 17 words |  |
| npu-gemma3 | ami-10min | summary | 98% en function words; statements supported 9, unsupported 3 | 49 s | 13 | 2622 / 16384 | 252 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Design Meeting', 3 topics, 2 persons | 5 s | 1 | 1603 / 16384 | 15 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Aufnahme, Teil des Chaos Communication Congress, beleuchtet die Herausforderungen und Kontroversen rund um die Einführung einer elektronischen Identität (E-ID) in der Schweiz. Im Zentrum steht das Scheitern eines staatlich initiierten E-ID-Projekts und die Debatte über private Anbieter wie das Swisser-Konsortium. Die Sprecher diskutieren, dass ein System zur Stimmabgabe mit Zero Knowledge Proofs bereits anfällige Fehler aufwies, die von Sicherheitsforschern wie Sarah Jamie Lewis aufgedeckt wurden. Diese Fehler führten dazu, dass das System vorübergehend außer Betrieb genommen wurde, obwohl es durch einen Leak ermöglicht worden war, entdeckt zu werden. Die Diskutierer betonen die Bedeutung eines sicheren und vertrauenswürdigen Systems für die politische Teilhabe. Ein wesentlicher Punkt ist der Widerspruch zwischen dem Wunsch der Bevölkerung nach einer staatlichen E-ID und der Entscheidung des Parlaments, eine private Lösung mit dem Swisser-Konsortium zu fördern. Die Unterstützung für eine staatliche E-ID war zwar vorhanden, aber zu schwach, um die politische Mehrheit zu überzeugen. Um diese Missstände auszugleichen und den Bürgerinnen und Bürgern mehr Mitspracherecht zu geben, wird ein E-Voting-Moratorium angestrebt. Die Sprecher verweisen auf die Notwendigkeit einer Neubewertung der Technologie vor dem Hintergrund neuer Entwicklungen. Abschließend wird betont, dass politische Einflussnahmen und strategische Aktionen erforderlich sind, um staatliche Interessen durchzusetzen und gleichzeitig die Bürgerrechte zu schützen. Das Referendum als Instrument zur Durchsetzung politischer Ziele wird hervorgehoben.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · Die Aufnahme, Teil des Chaos Communication Congress, beleuchtet die Herausforderungen und Kontroversen rund um die Einführung einer elektronischen Identität (E-ID) in der Schweiz.
    - [1] 00:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [3] 00:17 ? · “ist, kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweet”
2. **supported** 0.90 · Im Zentrum steht das Scheitern eines staatlich initiierten E-ID-Projekts und die Debatte über private Anbieter wie das Swisser-Konsortium.
    - [66] (found nearby) 06:27 ? · “ein eID Projekt. Die Swiss ID nicht wie hier geschrieben, sondern Swiss auf”
    - [68] (found nearby) 06:41 ? · “Konsortium Group, zu der gehören die Post, die SBB, die Swisscom. Banken und”
    - [69] 06:49 ? · “Versicherungen und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen,”
3. **supported** 0.95 · Die Sprecher diskutieren, dass ein System zur Stimmabgabe mit Zero Knowledge Proofs bereits anfällige Fehler aufwies, die von Sicherheitsforschern wie Sarah Jamie Lewis aufgedeckt wurden.
    - [10] 01:01 ? · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [11] 01:05 ? · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
4. **supported** 0.90 · Diese Fehler führten dazu, dass das System vorübergehend außer Betrieb genommen wurde, obwohl es durch einen Leak ermöglicht worden war, entdeckt zu werden.
    - [4] 00:21 ? · “geschrieben wurde, natürlich klar, weil da war's ja wirklich public. Aber vorher kam”
    - [7] 00:43 ? · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”
5. **supported** 0.90 · Die Diskutierer betonen die Bedeutung eines sicheren und vertrauenswürdigen Systems für die politische Teilhabe.
    - [56] 05:28 ? · “dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für”
    - [57] 05:34 ? · “irgendwelche kommerziellen Produkte. Die Geschichte um die E-ID ist schon ein paar”
6. **supported** 0.90 · Ein wesentlicher Punkt ist der Widerspruch zwischen dem Wunsch der Bevölkerung nach einer staatlichen E-ID und der Entscheidung des Parlaments, eine private Lösung mit dem Swisser-Konsortium zu fördern.
    - [74] 07:25 ? · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
    - [75] 07:31 ? · “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
7. **supported** 0.95 · Die Unterstützung für eine staatliche E-ID war zwar vorhanden, aber zu schwach, um die politische Mehrheit zu überzeugen.
    - [91] 09:15 ? · “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
8. **supported** 0.90 · Um diese Missstände auszugleichen und den Bürgerinnen und Bürgern mehr Mitspracherecht zu geben, wird ein E-Voting-Moratorium angestrebt.
    - [37] (found nearby) 03:25 ? · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
    - [38] 03:32 ? · “bei der wir eigentlich wollen, dass das E-Voting für die nächsten n Jahre auf Eis”
    - [39] 03:38 ? · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
9. **supported** 0.90 · Die Sprecher verweisen auf die Notwendigkeit einer Neubewertung der Technologie vor dem Hintergrund neuer Entwicklungen.
    - [39] (found nearby) 03:38 ? · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
    - [40] 03:43 ? · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”
    - [43] (found nearby) 03:59 ? · “Bern. Wir sprechen kurz über die E-ID. Als Ort in Bern, haben wir diese Türe.”
10. **supported** 0.85 · Abschließend wird betont, dass politische Einflussnahmen und strategische Aktionen erforderlich sind, um staatliche Interessen durchzusetzen und gleichzeitig die Bürgerrechte zu schützen.
    - [82] 08:19 ? · “dann, wenn Not am Mann ist, dann versuchen wir, politisch Einfluss zu nehmen. Und”
11. **supported** 0.90 · Das Referendum als Instrument zur Durchsetzung politischer Ziele wird hervorgehoben.
    - [95] 09:40 ? · “nicht zufrieden ist. Man ergreift das Referendum, und das haben wir dann auch”

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "Political Debate",
  "topics": ["E-Voting", "Digital Identity", "Cybersecurity"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```

## swiss-full · summary · npu-gemma3

Die Aufnahme beleuchtet die Herausforderungen und Debatten rund um die digitale Identität und Netzpolitik in der Schweiz, wobei ein zivilgesellschaftlicher Ansatz im Vordergrund steht. Die Sprecher Kire und Packi stellen ihre Organisation, den Digitalen Gesellschaft vor, der sich mit Themen wie E-Voting und staatlichen E-ID-Lösungen auseinandersetzt.

Ein zentraler Punkt ist die Auseinandersetzung mit dem Thema E-Voting, insbesondere im Kontext von Sicherheitslücken und Kosten. Die Erfahrungen mit dem Scytl-System in der Post und die Reaktion darauf, inklusive der Einführung von Bug Bounty Programmen, werden kritisch betrachtet. Ebenso wird das Thema Netzsperren und Leistungsrecht diskutiert, welches durch ein Referendum verhindert wurde und die Kritik an privaten E-ID-Lösungen geäußert, wobei eine staatliche Lösung bevorzugt wird.

Die Diskussion dreht sich um Strategien zur öffentlichen Akzeptanz einer staatlichen E-ID. Es wird betont, dass es schwierig ist, junge Menschen für das Thema zu gewinnen und dass es zwei Hauptgruppen gibt, die die E-ID kritisch sehen: eine befürwortet sie grundsätzlich, sieht aber ihre Ausrichtung als fehlerhaft, während andere eher ablehnende Positionen vertreten, oft repräsentiert durch Seniorenverbände. Um das Narrativ zu verändern, wird vorgeschlagen, den Fokus auf den Nutzen einer elektronischen Identifikation für alltägliche Aufgaben wie Bankgeschäfte oder Online-Dienste zu legen, anstatt ein generelles Login-System zu schaffen.

Es wird ein Modell vorgestellt, das an das deutsche System erinnert: beglaubigte Identifikationsmerkmale werden auf Smartcards angebracht und gleichzeitig mit einer E-ID versehen. Dies würde eine zentrale Datenbank beim Fedpol überflüssig machen und die Infrastruktur für Identity Provider entlasten. Das Ziel ist es, ein dezentrales System zu schaffen, das weder vom Staat noch von privaten Organisationen betrieben wird, ähnlich dem isländischen e-Residency Modell. Die Einbettung des Konzepts einer dezentralisierten ID in die E-ID-Strategie wird als wünschenswert angesehen. Schließlich bedankt sich Herald bei allen Beteiligten.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **uncited** · Die Aufnahme beleuchtet die Herausforderungen und Debatten rund um die digitale Identität und Netzpolitik in der Schweiz, wobei ein zivilgesellschaftlicher Ansatz im Vordergrund steht.
2. **supported** 0.90 · Die Sprecher Kire und Packi stellen ihre Organisation, den Digitalen Gesellschaft vor, der sich mit Themen wie E-Voting und staatlichen E-ID-Lösungen auseinandersetzt.
    - [7] 00:55 ? · “Kire: Ja, vielen Dank für die Einführung. Es freut uns sehr, dass wir auch am 36.”
    - [10] 01:16 ? · “sind Simon Gantenbein, Packi Stählin und mein Name ist Erik Schönenberger. Wir sind”
    - [11] 01:20 ? · “von der Digitalen Gesellschaft. Wir sind eine gemeinnützige Organisation in der”
    - [12] 01:27 ? · “Schweiz. Wir kümmern uns um die Themen, die sich aus der Digitalisierung und”
    - [13] 01:33 ? · “Vernetzung für die Gesellschaft ergeben. Wir tun dies aus einer”
    - [9] 01:08 ? · “Bodensee und Matterhorn mitnehmen dürfen. Eure Reiseleiter in der nächsten Stunde”
    - [14] 01:37 ? · “zivilgesellschaftlichen Perspektive und wir sind vor allem auch ein Bündnis, ein”
3. **uncited** · Ein zentraler Punkt ist die Auseinandersetzung mit dem Thema E-Voting, insbesondere im Kontext von Sicherheitslücken und Kosten.
4. **supported** 0.95 · Die Erfahrungen mit dem Scytl-System in der Post und die Reaktion darauf, inklusive der Einführung von Bug Bounty Programmen, werden kritisch betrachtet.
    - [27] 02:50 ? · “solchen Systems nennt sich Scytl. Das ist eine Software-Firma in Spanien und die”
    - [28] 02:54 ? · “Schweizer Post betreibt dieses System von Scytl. Nun Scytl macht eigentlich alles,”
    - [29] 03:00 ? · “was das Hacker-Herz begehrt: Von Online- Abstimmung bis zu diesen Wahlcomputern.”
    - [30] 03:06 ? · “Und das gelingt nicht immer. Recherchen der Republik, einer Online-Zeitung der”
    - [31] 03:11 ? · “Schweiz, haben ergeben, dass sie den Auftrag hatten, Wahlen in Ekuador”
    - [32] 03:17 ? · “durchzuführen - im Dschungel. Im Dschungel hat man halt nicht so viel Internet. Die”
    - [33] 03:21 ? · “Wahlurnen waren etwas bessere Briefbeschwerer. Das heisst, die Scans”
    - [34] 03:27 ? · “mussten in Spanien ausgezählt werden. Das ging dann relativ schnell, weil sie hatten”
    - [35] 03:33 ? · “noch ein paar Manager von Scytl in Ekuador behalten - als Gäste versteht sich.”
    - [38] 03:47 ? · “versuchen jetzt irgendwie zu beweisen, dass das System sicher ist. Das es immer”
    - [39] 03:52 ? · “eine gute Idee. Wir machen jetzt einen public intrusion test. Der Quellcode”
    - [40] 03:59 ? · “musste offengelegt werden, das steht eigentlich so auch in der Verordnung drin.”
    - [41] 04:03 ? · “Es wurden ganze 150'000 Schweizer Franken investiert in bug bounties. Das ist”
    - [42] 04:08 ? · “natürlich ein extrem kleiner Betrag. Ich nehme an, das Gesamtsystem kostet ein 10-,”
    - [23] 02:28 ? · “jetzt nicht mehr zugelassen ist, nicht mehr weitergeführt wird. Anscheinend gibt”
    - [24] 02:32 ? · “es "Kostengründe", weil Sicherheit anscheinend kostet. Wer hätte das gedacht?”
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
    - [26] 02:43 ? · “jetzt neu für E-Votingsysteme der neuen Generation gilt. Ein Hersteller eines”
    - [36] 03:37 ? · “P: Nun, der Druck war groß auf die Post”
5. **supported** 0.95 · Ebenso wird das Thema Netzsperren und Leistungsrecht diskutiert, welches durch ein Referendum verhindert wurde und die Kritik an privaten E-ID-Lösungen geäußert, wobei eine staatliche Lösung bevorzugt wird.
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
    - [26] 02:43 ? · “jetzt neu für E-Votingsysteme der neuen Generation gilt. Ein Hersteller eines”
    - [107] 10:28 ? · “dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für”
    - [108] 10:34 ? · “irgendwelche kommerziellen Produkte. Die Geschichte um die E-ID ist schon ein paar”
    - [109] 10:40 ? · “Jahre alt. Der Bund hat verschiedene Konzepte erarbeitet. Es wurden”
    - [110] 10:46 ? · “Konzeptstudie gemacht. Zwei Schlagworte sind in diesen Dokumenten immer wieder”
    - [111] 10:52 ? · “vorgekommen. Eine elektronische Identität muss sicher und vertrauenswürdig sein. Ein”
    - [112] 11:00 ? · “Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen”
    - [113] 11:04 ? · “Personalausweis. Das wurde dann allerdings verworfen, und man ist zum Schluss”
    - [115] (found nearby) 11:15 ? · “das privaten Anbietern überlässt. Man spricht hier von sogenannten Identity”
    - [183] (found nearby) 18:29 ? · “also drin. Auf den ersten Juli sollten die Staaten, irgendwann im Juni war dann die”
    - [186] 18:47 ? · “dass es kommt. Technisch ist es relativ einfach, wenn meine schöne Webseite .com”
    - [187] 18:52 ? · “auf dieser Liste drauf ist, dann wird sie gesperrt. Dann bekommt man so schöne”
    - [188] 18:56 ? · “Stopseite. Werden da DNS Antworten gefälscht mit allen technischen”
    - [189] 19:06 ? · “Unzulänglichkeiten, die da dazu kommen. Und von diesen Sperrlisten gibt es”
    - [190] 19:11 ? · “praktischerweise zwei davon. Die eine ist von der Eigener Spielbankommission. Man”
6. **uncited** · Die Diskussion dreht sich um Strategien zur öffentlichen Akzeptanz einer staatlichen E-ID.
7. **unsupported** 0.50 · Es wird betont, dass es schwierig ist, junge Menschen für das Thema zu gewinnen und dass es zwei Hauptgruppen gibt, die die E-ID kritisch sehen: eine befürwortet sie grundsätzlich, sieht aber ihre Ausrichtung als fehlerhaft, während andere eher ablehnende Positionen vertreten, oft repräsentiert durch Seniorenverbände.
    - [32] 03:17 ? · “durchzuführen - im Dschungel. Im Dschungel hat man halt nicht so viel Internet. Die”
    - [39] 03:52 ? · “eine gute Idee. Wir machen jetzt einen public intrusion test. Der Quellcode”
    - [36] 03:37 ? · “P: Nun, der Druck war groß auf die Post”
8. **unsupported** 0.60 · Um das Narrativ zu verändern, wird vorgeschlagen, den Fokus auf den Nutzen einer elektronischen Identifikation für alltägliche Aufgaben wie Bankgeschäfte oder Online-Dienste zu legen, anstatt ein generelles Login-System zu schaffen.
    - [41] 04:03 ? · “Es wurden ganze 150'000 Schweizer Franken investiert in bug bounties. Das ist”
    - [42] 04:08 ? · “natürlich ein extrem kleiner Betrag. Ich nehme an, das Gesamtsystem kostet ein 10-,”
9. **unsupported** 0.60 · Es wird ein Modell vorgestellt, das an das deutsche System erinnert: beglaubigte Identifikationsmerkmale werden auf Smartcards angebracht und gleichzeitig mit einer E-ID versehen.
    - [50] 04:53 ? · “Summe vor den Karren spannen lassen und bei so einem Test überhaupt mitmachen.”
    - [52] 05:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
10. **supported** 0.80 · Dies würde eine zentrale Datenbank beim Fedpol überflüssig machen und die Infrastruktur für Identity Provider entlasten.
    - [49] (found nearby) 04:49 ? · “Sicherheitsinstitut, kein namhafter Forscher würde sich für so eine kleine”
    - [51] 04:58 ? · “Informationen haben den Drang zur Freiheit. Und das git dist - sehr schnell”
11. **supported** 0.80 · Das Ziel ist es, ein dezentrales System zu schaffen, das weder vom Staat noch von privaten Organisationen betrieben wird, ähnlich dem isländischen e-Residency Modell.
    - [53] 05:13 ? · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
    - [56] 05:26 ? · “man ja nur über das NDA zu den Code. Und es verletzt übrigens Copyright, wenn ihr”
12. **uncited** · Die Einbettung des Konzepts einer dezentralisierten ID in die E-ID-Strategie wird als wünschenswert angesehen.
13. **unsupported** 0.60 · Schließlich bedankt sich Herald bei allen Beteiligten.
    - [58] 05:43 ? · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Digitalisierung", "E-ID", "Lobbyismus", "Dezentrale Identitäten"],
  "public_persons": ["Ruedi Noser", "Erik", "Herald"]
}
```

## ami-10min · summary · npu-gemma3

The meeting, titled “ES2002a: remote control design kick-off,” begins with introductions and establishes the project’s core elements. Laura (Speaker B) acts as the project manager and quickly confirms the attendees – David (Speaker A), Andrew (Speaker D), and Craig (Speaker C). The initial brief centers on designing a new, original, trendy, and user-friendly remote control.  The design process is structured into three stages with a whiteboard activity where participants draw their favorite animal and describe its characteristics. 

Early contributions reveal individual preferences – David (Speaker D) favors beagles for their affectionate nature and robust health, while Craig (Speaker C) chooses a monkey due to its small size, cuteness, and potential role in a post-apocalyptic scenario.  David’s sketches are frequently interrupted by the group's commentary and playful critique of his drawings. The discussion quickly devolves into tangents as participants offer unsolicited opinions on animal characteristics and drawing skills.

The financial aspect of the project is then introduced – aiming for a selling price of fifty million Euro with a production cost capped at twelve fifty Euro.  There’s debate about whether the retail or wholesale price should be considered, and uncertainty regarding international sales impacting design choices. David (Speaker D) raises concerns about regional variations in remote control designs due to differing keypad layouts and character sets for various languages.  The group acknowledges the potential need for multiple versions catering to specific markets. Ultimately, the meeting concludes with a sense of unresolved questions and further consideration needed regarding design complexity and international market strategies.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · The meeting, titled “ES2002a: remote control design kick-off,” begins with introductions and establishes the project’s core elements.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
    - [6] 01:17 Speaker A · “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] 01:21 Speaker D · “And I'm Andrew and I'm uh our marketing”
2. **supported** 0.90 · Laura (Speaker B) acts as the project manager and quickly confirms the attendees – David (Speaker A), Andrew (Speaker D), and Craig (Speaker C).
    - [11] 01:29 Speaker B · “Great Okay Um so we're designing a new remote control and um Oh I have to record who's here actually So that's David Andrew and Craig isn't it”
3. **supported** 0.90 · The initial brief centers on designing a new, original, trendy, and user-friendly remote control.
    - [13] 01:48 Speaker B · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
4. **supported** 0.90 · The design process is structured into three stages with a whiteboard activity where participants draw their favorite animal and describe its characteristics.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
5. **supported** 0.95 · Early contributions reveal individual preferences – David (Speaker D) favors beagles for their affectionate nature and robust health, while Craig (Speaker C) chooses a monkey due to its small size, cuteness, and potential role in a post-apocalyptic scenario.
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
    - [32] 04:14 Speaker C · “Well my favourite animal would be a monkey”
    - [33] 04:27 Speaker C · “Then they're small cute and furry and uh when planet of the apes becomes real I'm gonna be up there with them”
6. **supported** 0.70 · David’s sketches are frequently interrupted by the group's commentary and playful critique of his drawings.
    - [54] 05:49 Speaker D · “Superb sketch by the way”
    - [62] 06:19 Speaker B · “Do you Oh that's very good of you”
7. **unsupported** 0.50 · The discussion quickly devolves into tangents as participants offer unsolicited opinions on animal characteristics and drawing skills.
    - [39] 04:55 Speaker D · “I coulda told you a whole lot more about beagles Boy let me tell you”
    - [61] 06:18 Speaker D · “I see a dog in there Yep”
8. **supported** 0.95 · The financial aspect of the project is then introduced – aiming for a selling price of fifty million Euro with a production cost capped at twelve fifty Euro.
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
    - [85] 08:25 Speaker D · “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”
9. **unsupported** 0.60 · There’s debate about whether the retail or wholesale price should be considered, and uncertainty regarding international sales impacting design choices.
    - [86] 08:28 Speaker B · “All together”
    - [90] 08:44 Speaker B · “the um the retailer to uh sell it for whatever price they want Um”
10. **supported** 0.90 · David (Speaker D) raises concerns about regional variations in remote control designs due to differing keypad layouts and character sets for various languages.
    - [100] (found nearby) 09:08 Speaker D · “Well right away I'm wondering if there's um th th uh like with D_V_D_ players if there are zones Um f frequencies or something um as well as uh characters um different uh keypad styles and s symbols”
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
    - [102] 09:24 Speaker B · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
11. **supported** 0.85 · The group acknowledges the potential need for multiple versions catering to specific markets.
    - [103] 09:24 Speaker A · “Hmm”
    - [107] 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
12. **unsupported** 0.60 · Ultimately, the meeting concludes with a sense of unresolved questions and further consideration needed regarding design complexity and international market strategies.
    - [99] 09:04 Speaker B · “Hmm”

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Design Meeting",
  "topics": ["Product Design", "Marketing", "Finance"],
  "public_persons": ["David", "Laura"]
}
```
