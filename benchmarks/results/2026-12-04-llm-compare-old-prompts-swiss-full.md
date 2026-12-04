# Language models for summaries and categories, 2026-12-04

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-full | summary | 95% de function words; statements supported 8, uncited 2, unsupported 4 | 113 s | 15 | 11048 / 16384 | 272 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 5 persons | 31 s | 3 | 8416 / 16384 | 23 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1

## swiss-full · summary · npu-gemma3

Die Diskussion im Chaos Communication Congress dreht sich um die Herausforderungen der Netzpolitik in der Schweiz und insbesondere um die Einführung einer staatlichen E-ID. Die Sprecher von der Digitalen Gesellschaft betonen den Mangel an Transparenz bei öffentlichen Tests und kritisieren den Umgang mit Sicherheitsfragen, beispielsweise im Zusammenhang mit dem abgesagten E-Voting-System. Zudem wird die Probleatik der Netzsperren diskutiert, wobei Leistungsbeschützungsrechte und Diskriminierung von kommerziellen Angeboten thematisiert werden. Ein Fallbeispiel aus Luzern zeigt den Einsatz von Überwachungstechnologien zur Identifizierung eines Verdächtigen. Die Organisation plant einen Winterkongress in Zürich und ein Datenreisenbüro, um den Austausch innerhalb der digitalen Gesellschaft zu fördern.

Im zweiten Teil der Episode wird die Strategie zur Überzeugung der Bevölkerung von einer staatlichen E-ID beleuchtet. Es wird argumentiert, dass eine digitale Ausweisdokumentlösung für alltägliche Transaktionen notwendig sei, wobei betont wird, dass es sich nicht um ein generelles Login-System handeln soll. Kritiker bemängeln die Framing-artige Argumentation von Befürwortern und den Einfluss von Wirtschaftsverbänden sowie früheren Rollen von Personen wie Ruedi Noser. Die Zusammenarbeit mit Unternehmen wie Google und Facebook wird als essentiell für die E-ID-Infrastruktur dargestellt, wobei der Einfluss des Staates bei der Identitätsverifikation hervorgehoben wird.

Um junge Wähler zu gewinnen, schlagen die Sprecher vor, das Thema als Überführung digitaler Ausweise zu präsentieren. Es werden zwei Hauptgruppen von Kritikern unterschieden: Befürworter mit einer kritischen Ausrichtung und diejenigen mit einer eher ablehnenden Position. Erik schlägt ein dezentralisiertes Identitätsmodell vor, ähnlich dem isländischen eResidency-Modell, bei dem beglaubigte Identifikationsmerkmale auf Smartcards angebracht werden und E-IDs gleichzeitig mit herkömmlichen Ausweisen auszugeben sind. Dies soll ohne zentrale Datenbanken oder Infrastruktur durch private Identity Provider geschehen. Die Episode schließt mit einem Dank an die Zuhörer und das Publikum.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **uncited** · Die Diskussion im Chaos Communication Congress dreht sich um die Herausforderungen der Netzpolitik in der Schweiz und insbesondere um die Einführung einer staatlichen E-ID.
2. **supported** 0.85 · Die Sprecher von der Digitalen Gesellschaft betonen den Mangel an Transparenz bei öffentlichen Tests und kritisieren den Umgang mit Sicherheitsfragen, beispielsweise im Zusammenhang mit dem abgesagten E-Voting-System.
    - [22] (found nearby) 02:23 ? · “mussten wir leider berichten, dass eins von zwei zugelassenen E-Voting-Systemen”
    - [23] 02:28 ? · “jetzt nicht mehr zugelassen ist, nicht mehr weitergeführt wird. Anscheinend gibt”
    - [24] 02:32 ? · “es "Kostengründe", weil Sicherheit anscheinend kostet. Wer hätte das gedacht?”
3. **supported** 0.90 · Zudem wird die Probleatik der Netzsperren diskutiert, wobei Leistungsbeschützungsrechte und Diskriminierung von kommerziellen Angeboten thematisiert werden.
    - [178] 17:59 ? · “diesem Cyberspace rund um die Schweiz. Es geht um Netzsperren. Seit dem ersten”
    - [179] 18:04 ? · “Januar haben wir ein Gesetz, das Geldspielgesetz, welches Glücksspiel und”
    - [180] 18:09 ? · “so weiter regelt, und Lotterie und so weiter. Für Politiker die uns zuschauen:”
    - [181] 18:16 ? · “Netzsperren sind das hier. Ich muss es jedes Jahr sagen: Wir haben jedes Mal ein”
    - [182] 18:22 ? · “Symbolbild, und wir wissen, dass ihr unseren Talk schaut. Diese Netzsperren sie jetzt”
    - [183] 18:29 ? · “also drin. Auf den ersten Juli sollten die Staaten, irgendwann im Juni war dann die”
    - [184] 18:36 ? · “technischen Spezifikationen veröffentlicht. Es gab nur noch ein paar”
    - [185] 18:40 ? · “Probleme, wenn man genauer hinsieht. Aber technisch, man wusste ja,”
4. **unsupported** 0.50 · Ein Fallbeispiel aus Luzern zeigt den Einsatz von Überwachungstechnologien zur Identifizierung eines Verdächtigen.
    - [314] 31:53 ? · “über tausend Personen an dieser Demonstration eingefunden, um das neue”
    - [315] 31:59 ? · “Urheberrechtsgesetz, gegen das neue Urheberrechtsgesetz zu protestieren.”
    - [316] 32:05 ? · “Wenige Tage später wurden wir dann in die entsprechende Kommission im Ständerat”
    - [317] 32:10 ? · “eingeladen, und wir haben darum gebeten, das Leistungsschutzrecht bitte zu”
    - [318] 32:14 ? · “streichen, weil es schlichtweg keinen Sinn macht. Und was ich euch nun zeigen werde”
    - [319] 32:20 ? · “ist ein Video aus dem Ständeratsaal. Hier sieht ihr Ruedi Noser und Ruedi Noser war”
    - [320] 32:26 ? · “der Kommissionspräsident der Vorsitzende dieser Kommission und er erklärte dem”
    - [321] 32:32 ? · “Plenum, dass man das Leistungsschutzrecht aus dem neuen Urheberrecht entfernt. "Zum”
    - [322] 32:38 ? · “Leistungsschutzrecht haben wir Anhörungen durchgeführt. Der Berufsverband der”
    - [323] 32:42 ? · “Journalisten und die Verleger auf der einen Seite die Vertreter der digitalen”
    - [324] 32:47 ? · “Gesellschaft und die Firma Google auf der anderen Seite. Man kann natürlich immer”
    - [325] 32:53 ? · “geteilter Ansicht sein, ob man eine einzelne Firma zu einer Anhörung einladen”
5. **unsupported** 0.50 · Die Organisation plant einen Winterkongress in Zürich und ein Datenreisenbüro, um den Austausch innerhalb der digitalen Gesellschaft zu fördern.
    - [269] 27:19 ? · “erinnern, in dieser Phase mit spätnachmittags an einem Freitag ein”
    - [270] 27:24 ? · “Ständerat aus dem Kanton angerufen hat. Er hat das Gespräch begonnen mit mit Galaxy”
6. **uncited** · Im zweiten Teil der Episode wird die Strategie zur Überzeugung der Bevölkerung von einer staatlichen E-ID beleuchtet.
7. **supported** 0.90 · Es wird argumentiert, dass eine digitale Ausweisdokumentlösung für alltägliche Transaktionen notwendig sei, wobei betont wird, dass es sich nicht um ein generelles Login-System handeln soll.
    - [474] 48:55 ? · “gemeinsam das Gespräch ins Gespräch kommen werden. Der Lecture room M2, der ist durch”
    - [476] 49:08 ? · “gleich im Anschluss an den Tag gemeinsam hingehen. Wir würden uns freuen, möglichst”
    - [511] (found nearby) 52:26 ? · “Ausweisdokumente in die digitale Welt. Das heißt, wir sehen den Bedarf nach einer”
    - [512] 52:34 ? · “elektronischen Identifikation, oder elektronischen Ausweisdokument überall”
    - [515] (found nearby) 52:56 ? · “möchte. Aber es geht nicht darum, dass wir ein generelles allgemeines Login und schon”
8. **supported** 0.90 · Kritiker bemängeln die Framing-artige Argumentation von Befürwortern und den Einfluss von Wirtschaftsverbänden sowie früheren Rollen von Personen wie Ruedi Noser.
    - [479] 49:26 ? · “diesem Saal. Wir würden uns auch da über Besuch freuen. Nun denke ich haben wir”
    - [486] 50:18 ? · “gewinnen wollt, weil wir wissen ja, dass in der Schweiz die Wirtschaftslobby”
    - [489] (found nearby) 50:35 ? · “starkes Argument. Das heisst erstens mal Ruedi Noser, den wir gesehen haben, sich”
9. **unsupported** 0.60 · Die Zusammenarbeit mit Unternehmen wie Google und Facebook wird als essentiell für die E-ID-Infrastruktur dargestellt, wobei der Einfluss des Staates bei der Identitätsverifikation hervorgehoben wird.
    - [487] 50:22 ? · “relativ mächtig ist, vor allem bei Abstimmungen, bei Initiativen und bei”
    - [490] 50:42 ? · “wegen Google von Google überzeugen liess, nicht für das Leistungsschutzrecht zu”
10. **unsupported** 0.60 · Um junge Wähler zu gewinnen, schlagen die Sprecher vor, das Thema als Überführung digitaler Ausweise zu präsentieren.
    - [532] 54:34 ? · “Vortrag. Ich habe ja auch eine Frage zur E-ID. Diesem Abstimmungskampf, der wurde so”
11. **supported** 0.90 · Es werden zwei Hauptgruppen von Kritikern unterschieden: Befürworter mit einer kritischen Ausrichtung und diejenigen mit einer eher ablehnenden Position.
    - [536] 54:59 ? · “Verband für Seniorenfragen, Selbsthilfeorganisation für Senioren. Das”
    - [540] 55:22 ? · “Das sind die eine, die eine E-ID befürworten, aber sagen, dass die”
    - [541] (found nearby) 55:27 ? · “Ausrichtung so falsch ist. Das ist eher so die progressivere Seite. Und dann gibt es”
    - [543] (found nearby) 55:40 ? · “ganze Digitalisierung eher kritisch sehen. Da eine eher ablehnende Position”
12. **supported** 0.90 · Erik schlägt ein dezentralisiertes Identitätsmodell vor, ähnlich dem isländischen eResidency-Modell, bei dem beglaubigte Identifikationsmerkmale auf Smartcards angebracht werden und E-IDs gleichzeitig mit herkömmlichen Ausweisen auszugeben sind.
    - [546] 56:01 ? · “Konzept von decentralized IDs und mit dieser E-ID zu verknüpfen. Das heißt”
    - [551] 56:35 ? · “Dass man also dieser beglaubigte Identifikation Merkmale direkt auf die Ausweisdokumente”
13. **supported** 0.90 · Dies soll ohne zentrale Datenbanken oder Infrastruktur durch private Identity Provider geschehen.
    - [552] 56:41 ? · “anbringen würde, zum Beispiel auf eine Smartcard. Und dann hätte man die”
    - [554] (found nearby) 56:52 ? · “Ausweisdokumente gemacht. Außerdem müsste da keine eigene Infrastruktur machen, also”
    - [555] (found nearby) 56:57 ? · “keine neue zentrale Datenbank, wie sie jetzt beim Fedpol vorgesehen ist. Man”
14. **supported** 0.90 · Die Episode schließt mit einem Dank an die Zuhörer und das Publikum.
    - [566] (found nearby) 58:00 ? · “Wortmeldung mehr. Dann würde ich sagen Schließen wir den Vortrag. Vielen Dank”
    - [567] 58:05 ? · “Kire, Gantii und Pad.”

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Netzpolitik", "Datenschutz", "Digitalisierung", "Lobbying"],
  "public_persons": ["Ruedi Noser", "Sarah Jamie Lewis", "Simon Gantenbein", "Packi Stählin", "Erik Schönenberger"]
}
```
