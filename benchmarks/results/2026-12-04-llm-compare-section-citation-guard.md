# Language models for summaries and categories, 2026-12-04

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-full | summary | 94% de function words; statements supported 10, unsupported 3 | 118 s | 16 | 11040 / 16384 | 300 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 3 persons | 51 s | 3 | 8418 / 16384 | 16 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## swiss-full · summary · npu-gemma3

Die Aufnahme beleuchtet die Herausforderungen und Strategien im Bereich der digitalen Identität und Netzpolitik in der Schweiz, wobei ein Fokus auf einer zivilgesellschaftlichen Herangehensweise liegt. Die Diskussion beginnt mit einem Blick auf verschiedene Initiativen und Veranstaltungen rund um die digitale Gesellschaft, insbesondere E-Voting und dessen Sicherheitslücken. Es wird kritisch auf den Versuch eingegangen, eine private E-ID-Lösung zu implementieren und stattdessen eine staatliche Lösung gefordert. Zudem werden Netzsperren und das Leistungsrecht thematisiert, die durch ein Referendum verhindert wurde. Verschiedene Veranstaltungen wie ein Winterkongress, ein Datenreisenbüro in Zürich und das halbjährliche Netzpolitiktreffen in Bremgarten werden angekündigt, wobei der Austausch und die Zusammenarbeit innerhalb der digitalen Gesellschaft als zentrales Ziel hervorgehoben wird.

Im weiteren Verlauf des Gesprächs stellt sich die Frage nach der öffentlichen Akzeptanz einer staatlichen E-ID, insbesondere wie junge Menschen dafür gewonnen werden können. Es wird argumentiert, dass es nicht um ein generelles Login-System gehen sollte, sondern lediglich die vorhandenen Ausweisdokumente digital zu überführen. Erik plädiert für einen Fokus auf den Nutzen einer elektronischen Identifikation für alltägliche Aufgaben wie Bankgeschäfte oder Online-Dienste, wobei sich eine schweizerische E-ID nicht mit Google oder Facebook messen muss und sich nicht nach einem Schweizer Gesetz richten sollte. Stattdessen sollen internationale Standards herangezogen werden.

Es wird ein Modell vorgeschlagen, das an das deutsche System erinnert: beglaubigte Identifikationsmerkmale werden auf Smartcards angebracht und gleichzeitig mit einer E-ID versehen, was eine zentrale Datenbank beim Fedpol überflüssig machen und die Infrastruktur für Identity Provider entlasten würde. Das Ziel ist es, ein dezentrales System zu schaffen, das weder vom Staat noch von privaten Organisationen betrieben wird, ähnlich dem isländischen e-Residency Modell. Die Diskussion endet mit der Frage nach der Einbettung dieses Konzepts in die E-ID-Strategie und Erik betont den Wunsch nach einem Ansatz, der weder staatlich kontrolliert noch von privaten Unternehmen dominiert wird. Schließlich bedankt sich Herald bei allen Beteiligten.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · Die Aufnahme beleuchtet die Herausforderungen und Strategien im Bereich der digitalen Identität und Netzpolitik in der Schweiz, wobei ein Fokus auf einer zivilgesellschaftlichen Herangehensweise liegt.
    - [7] 00:55 ? · “Kire: Ja, vielen Dank für die Einführung. Es freut uns sehr, dass wir auch am 36.”
    - [8] (found nearby) 01:01 ? · “Chaos Communication Congress euch auf eine Reise durch die Netzpolitik zwischen”
2. **supported** 0.90 · Die Diskussion beginnt mit einem Blick auf verschiedene Initiativen und Veranstaltungen rund um die digitale Gesellschaft, insbesondere E-Voting und dessen Sicherheitslücken.
    - [23] 02:28 ? · “jetzt nicht mehr zugelassen ist, nicht mehr weitergeführt wird. Anscheinend gibt”
    - [24] 02:32 ? · “es "Kostengründe", weil Sicherheit anscheinend kostet. Wer hätte das gedacht?”
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
    - [26] 02:43 ? · “jetzt neu für E-Votingsysteme der neuen Generation gilt. Ein Hersteller eines”
    - [27] 02:50 ? · “solchen Systems nennt sich Scytl. Das ist eine Software-Firma in Spanien und die”
    - [28] 02:54 ? · “Schweizer Post betreibt dieses System von Scytl. Nun Scytl macht eigentlich alles,”
    - [29] 03:00 ? · “was das Hacker-Herz begehrt: Von Online- Abstimmung bis zu diesen Wahlcomputern.”
3. **supported** 0.90 · Es wird kritisch auf den Versuch eingegangen, eine private E-ID-Lösung zu implementieren und stattdessen eine staatliche Lösung gefordert.
    - [107] 10:28 ? · “dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für”
    - [25] 02:38 ? · “Es gibt aber auch neue Anforderungen, wie die universelle Verifizierbarkeit, die”
4. **supported** 0.90 · Zudem werden Netzsperren und das Leistungsrecht thematisiert, die durch ein Referendum verhindert wurde.
    - [186] 18:47 ? · “dass es kommt. Technisch ist es relativ einfach, wenn meine schöne Webseite .com”
5. **supported** 0.90 · Verschiedene Veranstaltungen wie ein Winterkongress, ein Datenreisenbüro in Zürich und das halbjährliche Netzpolitiktreffen in Bremgarten werden angekündigt, wobei der Austausch und die Zusammenarbeit innerhalb der digitalen Gesellschaft als zentrales Ziel hervorgehoben wird.
    - [278] 28:27 ? · “Ganti: Genau und zwar werden wird das Urheberrecht vornehmen. In der Schweiz”
    - [463] 47:28 ? · “werden wir dann ein Datenreisenbüro in Zürich eröffnen, wir ziehen zusammen mit”
    - [15] 01:45 ? · “Zusammenschluss von verschiedensten Organisationen in der Schweiz, die sich um”
6. **supported** 0.90 · Im weiteren Verlauf des Gesprächs stellt sich die Frage nach der öffentlichen Akzeptanz einer staatlichen E-ID, insbesondere wie junge Menschen dafür gewonnen werden können.
    - [532] 54:34 ? · “Vortrag. Ich habe ja auch eine Frage zur E-ID. Diesem Abstimmungskampf, der wurde so”
7. **supported** 0.85 · Es wird argumentiert, dass es nicht um ein generelles Login-System gehen sollte, sondern lediglich die vorhandenen Ausweisdokumente digital zu überführen.
    - [540] 55:22 ? · “Das sind die eine, die eine E-ID befürworten, aber sagen, dass die”
    - [543] (found nearby) 55:40 ? · “ganze Digitalisierung eher kritisch sehen. Da eine eher ablehnende Position”
8. **unsupported** 0.60 · Erik plädiert für einen Fokus auf den Nutzen einer elektronischen Identifikation für alltägliche Aufgaben wie Bankgeschäfte oder Online-Dienste, wobei sich eine schweizerische E-ID nicht mit Google oder Facebook messen muss und sich nicht nach einem Schweizer Gesetz richten sollte.
    - [541] 55:27 ? · “Ausrichtung so falsch ist. Das ist eher so die progressivere Seite. Und dann gibt es”
    - [543] 55:40 ? · “ganze Digitalisierung eher kritisch sehen. Da eine eher ablehnende Position”
9. **unsupported** 0.60 · Stattdessen sollen internationale Standards herangezogen werden.
    - [542] 55:34 ? · “natürlich auch sehr viele Leute, die eher die Seniorenverbände dazuzählen, die die”
10. **supported** 0.95 · Es wird ein Modell vorgeschlagen, das an das deutsche System erinnert: beglaubigte Identifikationsmerkmale werden auf Smartcards angebracht und gleichzeitig mit einer E-ID versehen, was eine zentrale Datenbank beim Fedpol überflüssig machen und die Infrastruktur für Identity Provider entlasten würde.
    - [550] 56:29 ? · “als Ansatz sehen würden, ist ein Ansatz, wie er auch in Deutschland gemacht wird.”
    - [551] 56:35 ? · “Dass man also dieser beglaubigte Identifikation Merkmale direkt auf die Ausweisdokumente”
    - [552] 56:41 ? · “anbringen würde, zum Beispiel auf eine Smartcard. Und dann hätte man die”
    - [555] (found nearby) 56:57 ? · “keine neue zentrale Datenbank, wie sie jetzt beim Fedpol vorgesehen ist. Man”
11. **supported** 0.80 · Das Ziel ist es, ein dezentrales System zu schaffen, das weder vom Staat noch von privaten Organisationen betrieben wird, ähnlich dem isländischen e-Residency Modell.
    - [553] 56:46 ? · “Herausgabe einer E-ID gleichzeitig mit der Herausgabe von einem herkömmlicher”
    - [556] 57:02 ? · “könnte das an diesen Stellen. Wo jetzt die Identitätskarte hergestellt wird, könnte”
12. **supported** 0.90 · Die Diskussion endet mit der Frage nach der Einbettung dieses Konzepts in die E-ID-Strategie und Erik betont den Wunsch nach einem Ansatz, der weder staatlich kontrolliert noch von privaten Unternehmen dominiert wird.
    - [550] (found nearby) 56:29 ? · “als Ansatz sehen würden, ist ein Ansatz, wie er auch in Deutschland gemacht wird.”
    - [553] 56:46 ? · “Herausgabe einer E-ID gleichzeitig mit der Herausgabe von einem herkömmlicher”
13. **unsupported** 0.70 · Schließlich bedankt sich Herald bei allen Beteiligten.
    - [558] 57:13 ? · “könnte auch ein qualifiziertes Zertifikat gleich anbringen, wo man auch”

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Digitalisierung", "E-ID", "Lobbyismus", "Identitätsmanagement"],
  "public_persons": ["Ruedi Noser", "Erik", "Herald"]
}
```
