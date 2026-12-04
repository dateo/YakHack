# Language models for summaries and categories, 2026-12-04

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-full | summary | 93% de function words; statements supported 8, uncited 1, unsupported 6 | 121 s | 17 | 11040 / 16384 | 251 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 3 persons | 51 s | 3 | 8418 / 16384 | 17 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## swiss-full · summary · npu-gemma3

Die Aufnahme beleuchtet die Netzpolitik-Situation in der Schweiz und diskutiert insbesondere den Stand der E-ID-Strategie. Es wird ein vielschichtiger Ansatz für die digitale Gesellschaft vorgestellt, der auf Zivilcourage und Zusammenarbeit setzt. Die Sprecher Kire und Packi erläutern ihre Arbeit im Bereich Netzpolitik, wobei sie sich auf die Problematik von Sicherheitslücken und staatlichen Eingriffen konzentrieren.

Die Diskussion beginnt mit der Analyse aktueller Entwicklungen in der Schweiz und beleuchtet dabei das Thema E-Voting kritisch. Die bisherige Einführung von Scytl wurde durch Hackerangriffe beeinträchtigt, was zu einer vorübergehenden Sperrung führte. Um die Sicherheit zu erhöhen, wurden Bug Bounty Programme ins Leben gerufen. Ebenso wird der Versuch verhindert, eine private E-ID-Lösung durchzusetzen, und stattdessen ein staatliches Modell gefordert.

Ein zentraler Punkt ist die Auseinandersetzung mit dem Leistungsrecht und Netzsperren, welches durch ein Referendum verhindert wurde. Die Sprecher plädieren für einen offenen Austausch und eine breite Beteiligung an der Gestaltung der digitalen Zukunft. Es wird betont, dass die Unterstützung der jungen Generation entscheidend ist.

Um das Thema E-ID für junge Menschen zugänglicher zu machen, schlägt Erik den Fokus auf praktische Anwendungen wie Bankgeschäfte und Online-Dienste zu legen, anstatt ein generelles Login-System zu schaffen. Das Modell erinnert an das deutsche System mit beglaubigten Identifikationsmerkmalen auf Smartcards, wobei eine zentrale Datenbank beim Fedpol vermieden werden soll. Ziel ist es, ein dezentrales System zu etablieren, das weder vom Staat noch von privaten Organisationen kontrolliert wird. Die Diskussion lenkt sich auf die Orientierung an internationalen Standards und das isländische e-Residency Modell als Vorbild. Schließlich bedankt sich Herald bei allen Beteiligten.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **uncited** · Die Aufnahme beleuchtet die Netzpolitik-Situation in der Schweiz und diskutiert insbesondere den Stand der E-ID-Strategie.
2. **supported** 0.85 · Es wird ein vielschichtiger Ansatz für die digitale Gesellschaft vorgestellt, der auf Zivilcourage und Zusammenarbeit setzt.
    - [15] 01:45 ? · “Zusammenschluss von verschiedensten Organisationen in der Schweiz, die sich um”
    - [16] 01:50 ? · “netzpolitische Themen kümmern. Wir legen gleich los auf unserer Reise, und ich”
3. **supported** 0.85 · Die Sprecher Kire und Packi erläutern ihre Arbeit im Bereich Netzpolitik, wobei sie sich auf die Problematik von Sicherheitslücken und staatlichen Eingriffen konzentrieren.
    - [7] 00:55 ? · “Kire: Ja, vielen Dank für die Einführung. Es freut uns sehr, dass wir auch am 36.”
    - [9] 01:08 ? · “Bodensee und Matterhorn mitnehmen dürfen. Eure Reiseleiter in der nächsten Stunde”
    - [10] 01:16 ? · “sind Simon Gantenbein, Packi Stählin und mein Name ist Erik Schönenberger. Wir sind”
    - [11] 01:20 ? · “von der Digitalen Gesellschaft. Wir sind eine gemeinnützige Organisation in der”
    - [12] 01:27 ? · “Schweiz. Wir kümmern uns um die Themen, die sich aus der Digitalisierung und”
    - [13] 01:33 ? · “Vernetzung für die Gesellschaft ergeben. Wir tun dies aus einer”
    - [23] 02:28 ? · “jetzt nicht mehr zugelassen ist, nicht mehr weitergeführt wird. Anscheinend gibt”
    - [24] 02:32 ? · “es "Kostengründe", weil Sicherheit anscheinend kostet. Wer hätte das gedacht?”
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
    - [26] 02:43 ? · “jetzt neu für E-Votingsysteme der neuen Generation gilt. Ein Hersteller eines”
    - [27] 02:50 ? · “solchen Systems nennt sich Scytl. Das ist eine Software-Firma in Spanien und die”
    - [28] 02:54 ? · “Schweizer Post betreibt dieses System von Scytl. Nun Scytl macht eigentlich alles,”
    - [29] 03:00 ? · “was das Hacker-Herz begehrt: Von Online- Abstimmung bis zu diesen Wahlcomputern.”
    - [30] 03:06 ? · “Und das gelingt nicht immer. Recherchen der Republik, einer Online-Zeitung der”
    - [31] 03:11 ? · “Schweiz, haben ergeben, dass sie den Auftrag hatten, Wahlen in Ekuador”
    - [32] 03:17 ? · “durchzuführen - im Dschungel. Im Dschungel hat man halt nicht so viel Internet. Die”
    - [33] 03:21 ? · “Wahlurnen waren etwas bessere Briefbeschwerer. Das heisst, die Scans”
    - [34] 03:27 ? · “mussten in Spanien ausgezählt werden. Das ging dann relativ schnell, weil sie hatten”
    - [35] 03:33 ? · “noch ein paar Manager von Scytl in Ekuador behalten - als Gäste versteht sich.”
    - [36] 03:37 ? · “P: Nun, der Druck war groß auf die Post”
    - [41] 04:03 ? · “Es wurden ganze 150'000 Schweizer Franken investiert in bug bounties. Das ist”
4. **supported** 0.90 · Die Diskussion beginnt mit der Analyse aktueller Entwicklungen in der Schweiz und beleuchtet dabei das Thema E-Voting kritisch.
    - [5] 00:39 ? · “nun werden wir von den Dreien hören, wie sich das im Nachbarland entwickelt und wie”
    - [6] 00:43 ? · “da die neuesten Erkenntnisse sind. Heisst sie willkommen mit mir zusammen!”
    - [27] 02:50 ? · “solchen Systems nennt sich Scytl. Das ist eine Software-Firma in Spanien und die”
    - [28] 02:54 ? · “Schweizer Post betreibt dieses System von Scytl. Nun Scytl macht eigentlich alles,”
    - [29] 03:00 ? · “was das Hacker-Herz begehrt: Von Online- Abstimmung bis zu diesen Wahlcomputern.”
    - [30] 03:06 ? · “Und das gelingt nicht immer. Recherchen der Republik, einer Online-Zeitung der”
    - [31] 03:11 ? · “Schweiz, haben ergeben, dass sie den Auftrag hatten, Wahlen in Ekuador”
    - [32] 03:17 ? · “durchzuführen - im Dschungel. Im Dschungel hat man halt nicht so viel Internet. Die”
    - [33] 03:21 ? · “Wahlurnen waren etwas bessere Briefbeschwerer. Das heisst, die Scans”
    - [34] 03:27 ? · “mussten in Spanien ausgezählt werden. Das ging dann relativ schnell, weil sie hatten”
    - [35] 03:33 ? · “noch ein paar Manager von Scytl in Ekuador behalten - als Gäste versteht sich.”
5. **supported** 0.85 · Die bisherige Einführung von Scytl wurde durch Hackerangriffe beeinträchtigt, was zu einer vorübergehenden Sperrung führte.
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
6. **supported** 0.90 · Um die Sicherheit zu erhöhen, wurden Bug Bounty Programme ins Leben gerufen.
    - [38] (found nearby) 03:47 ? · “versuchen jetzt irgendwie zu beweisen, dass das System sicher ist. Das es immer”
    - [39] 03:52 ? · “eine gute Idee. Wir machen jetzt einen public intrusion test. Der Quellcode”
    - [41] (found nearby) 04:03 ? · “Es wurden ganze 150'000 Schweizer Franken investiert in bug bounties. Das ist”
    - [42] 04:08 ? · “natürlich ein extrem kleiner Betrag. Ich nehme an, das Gesamtsystem kostet ein 10-,”
7. **supported** 0.90 · Ebenso wird der Versuch verhindert, eine private E-ID-Lösung durchzusetzen, und stattdessen ein staatliches Modell gefordert.
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
    - [26] 02:43 ? · “jetzt neu für E-Votingsysteme der neuen Generation gilt. Ein Hersteller eines”
    - [107] 10:28 ? · “dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für”
    - [108] 10:34 ? · “irgendwelche kommerziellen Produkte. Die Geschichte um die E-ID ist schon ein paar”
    - [109] 10:40 ? · “Jahre alt. Der Bund hat verschiedene Konzepte erarbeitet. Es wurden”
    - [110] 10:46 ? · “Konzeptstudie gemacht. Zwei Schlagworte sind in diesen Dokumenten immer wieder”
    - [111] 10:52 ? · “vorgekommen. Eine elektronische Identität muss sicher und vertrauenswürdig sein. Ein”
    - [112] 11:00 ? · “Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen”
    - [113] 11:04 ? · “Personalausweis. Das wurde dann allerdings verworfen, und man ist zum Schluss”
    - [114] (found nearby) 11:10 ? · “gekommen, die beste Lösung für eine elektronische Identität sei es, dass man”
    - [115] (found nearby) 11:15 ? · “das privaten Anbietern überlässt. Man spricht hier von sogenannten Identity”
8. **supported** 0.80 · Ein zentraler Punkt ist die Auseinandersetzung mit dem Leistungsrecht und Netzsperren, welches durch ein Referendum verhindert wurde.
    - [186] 18:47 ? · “dass es kommt. Technisch ist es relativ einfach, wenn meine schöne Webseite .com”
    - [187] 18:52 ? · “auf dieser Liste drauf ist, dann wird sie gesperrt. Dann bekommt man so schöne”
    - [188] 18:56 ? · “Stopseite. Werden da DNS Antworten gefälscht mit allen technischen”
    - [189] 19:06 ? · “Unzulänglichkeiten, die da dazu kommen. Und von diesen Sperrlisten gibt es”
    - [190] 19:11 ? · “praktischerweise zwei davon. Die eine ist von der Eigener Spielbankommission. Man”
9. **supported** 0.90 · Die Sprecher plädieren für einen offenen Austausch und eine breite Beteiligung an der Gestaltung der digitalen Zukunft.
    - [12] (found nearby) 01:27 ? · “Schweiz. Wir kümmern uns um die Themen, die sich aus der Digitalisierung und”
    - [15] 01:45 ? · “Zusammenschluss von verschiedensten Organisationen in der Schweiz, die sich um”
    - [462] (found nearby) 47:15 ? · “Austausch dienen. Das Detailprogramm und Tickets sind ab sofort verfügbar. Im April”
    - [463] 47:28 ? · “werden wir dann ein Datenreisenbüro in Zürich eröffnen, wir ziehen zusammen mit”
10. **unsupported** 0.60 · Es wird betont, dass die Unterstützung der jungen Generation entscheidend ist.
    - [32] 03:17 ? · “durchzuführen - im Dschungel. Im Dschungel hat man halt nicht so viel Internet. Die”
11. **unsupported** 0.70 · Um das Thema E-ID für junge Menschen zugänglicher zu machen, schlägt Erik den Fokus auf praktische Anwendungen wie Bankgeschäfte und Online-Dienste zu legen, anstatt ein generelles Login-System zu schaffen.
    - [41] 04:03 ? · “Es wurden ganze 150'000 Schweizer Franken investiert in bug bounties. Das ist”
    - [42] 04:08 ? · “natürlich ein extrem kleiner Betrag. Ich nehme an, das Gesamtsystem kostet ein 10-,”
12. **unsupported** 0.50 · Das Modell erinnert an das deutsche System mit beglaubigten Identifikationsmerkmalen auf Smartcards, wobei eine zentrale Datenbank beim Fedpol vermieden werden soll.
    - [50] 04:53 ? · “Summe vor den Karren spannen lassen und bei so einem Test überhaupt mitmachen.”
    - [52] 05:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [51] 04:58 ? · “Informationen haben den Drang zur Freiheit. Und das git dist - sehr schnell”
13. **unsupported** 0.60 · Ziel ist es, ein dezentrales System zu etablieren, das weder vom Staat noch von privaten Organisationen kontrolliert wird.
    - [53] 05:13 ? · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
14. **unsupported** 0.60 · Die Diskussion lenkt sich auf die Orientierung an internationalen Standards und das isländische e-Residency Modell als Vorbild.
    - [42] 04:08 ? · “natürlich ein extrem kleiner Betrag. Ich nehme an, das Gesamtsystem kostet ein 10-,”
    - [56] 05:26 ? · “man ja nur über das NDA zu den Code. Und es verletzt übrigens Copyright, wenn ihr”
15. **unsupported** 0.60 · Schließlich bedankt sich Herald bei allen Beteiligten.
    - [58] 05:43 ? · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Digitalisierung", "E-ID", "Lobbyismus", "Dezentrale Identitäten"],
  "public_persons": ["Ruedi Noser", "Erik", "Herald"]
}
```
