# AI coding check, 2026-12-02 (npu-gemma3, unit segment)

`benchmarks/coding_check.py`: 33 units of the Swiss 36C3 talk (YakHack transcript), 1 failed, 160 s, prompt coding-2. 18 codes rejected because their quote is not in the unit; 4 units with a residual.

| Category | Units |
|---|---|
| Security flaws of e-voting | 3 |
| Civil society pressure | 4 |
| Trust in the state for identity | 11 |
| Parliamentary decision | 4 |

Research question: How do the speakers argue about e-voting and a state-issued electronic identity (e-ID) in Switzerland?

- 00:00 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting · residual: Zero-Knowledge-Proofs
    > kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweak geschrieben wurde, natürlich klar, weil da war es ja noch wirklich public. Aber vorher kam man ja nur über das NDA zu diesem Code. Und es verletzt übrigens Copyright, wenn ihr unseren Code da weiter verteilt. Das sah dann auch GitHub so. Sie mussten dann die Repositories, die Klone irgendwie runternehmen, aber nicht schnell 
- 00:30 SPEAKER_00 · coded · **Security flaws of e-voting** 1.0 “Die Zero-Knowledge-Proofs, die hatten alle Fehler drin.”
    > Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver. Und stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code reingewillt hatte. Und sie fand heraus, dass die Implementation der Grundkonzepte dieses E-Votings, die Zero-Knowledge-
- 01:02 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting
    > Damit war also das Rückgrat der ganzen Lösung gebrochen. Den Zero-Knowledge-Proofs, die versichern, dass jemand nur einmal abstimmen kann, dass seine Stimme dann richtig gezählt wurde, dass das gesamte Agenda richtig zusammengezählt wurde. Und ihr Fazit war dann schlussendlich, burn it with fire.
- 01:22 SPEAKER_00 · coded · **Security flaws of e-voting** 0.95 “So kann ein System nicht zuverlässig funktionieren.” · residual: Security flaws
    > Das war auch mein Eindruck, als ich mir das System angeschaut habe, als Kryptoleihe. Ich verstehe die ganze Kryptosache nicht, aber ich verstehe, wenn man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie einen komischen Fallback macht und dann nur irgendwie was ins Log reinschreibt, das niemand liest. So kann ein System nicht zuverlässig funktionieren.
- 01:43 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting · residual: Security flaws
    > Und ich dachte dann, als ich diesen Tweet gelesen habe an dieses Bild, so muss es sich wahrscheinlich Sarah dann gefühlt haben,
- 01:52 SPEAKER_00 · coded · **Security flaws of e-voting** 0.8 “Fehler behoben, schwamm drüber.”; **Civil society pressure** 0.6 “Das Problem ist halt, und das Softwareentwicklung weiß ich das, man schreibt eine Zeile Code, um was zu fixen, dann hat man zwei neue Bugs.”
    > Und nun die Post, die liest jetzt wirklich dieses Twitter, weil ein paar Tage später stellt sich heraus, ah, war nicht so schlimm, Fehler behoben, schwamm drüber. Das Problem ist halt, und das Softwareentwicklung weiß ich das, man schreibt eine Zeile Code, um was zu fixen, dann hat man zwei neue Bugs. Zumindest bei mir so.
- 02:15 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting, Civil society pressure
    > Und das Kernproblem war jetzt eigentlich, dass dieses ganze System so live gegangen wäre, hätten wir nicht massiven Druck auf die Bundeskanzlei, auf die Post, auf Skittl und auf alle anderen Akteure, auf die Parlamentarier, mit denen wir ja wöchentlich geredet haben. Das System wäre so live gegangen, ohne dass jemand von diesen Schwachstellen wusste, oder dass Leute von diesen Schwachstellen wusst
- 02:41 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting
    > Und an dieses Bild habe ich dann auch noch gedacht, als der Nationalrat, das heißt die kleine Kammer unseres nationalen Parlaments, die große Kammer, Entschuldigung, beschlossen hatte, das E-Voting abzubrechen.
- 02:55 SPEAKER_00 · coded · - · rejected (quote not in unit): Parliamentary decision
    > Nun, das ist jetzt noch kein Grund zum Jubel, denn die kleine Kammer, der Ständerat, der wird diese Motion dann sicher ablehnen. Und darum ist es auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium
- 03:14 SPEAKER_00 · failed · -
    > bei der wir eigentlich wollen, dass das E-Voting für die nächsten N-Jahre auf Eis gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen, gibt es jetzt etwas, wo man ein sicheres E-Voting-System machen kann, damit das nochmals neu evaluiert werden kann.
- 03:33 SPEAKER_00 · coded · -
    > Und weiter geht es jetzt mit Simon auf unsere Reise in Bern.
- 03:38 SPEAKER_01 · coded · - · rejected (quote not in unit): Civil society pressure, Parliamentary decision
    > Genau. Ich nehme euch mit nach Bern. Wir sprechen kurz über die E-ID.
- 03:45 SPEAKER_01 · coded · - · rejected (quote not in unit): Parliamentary decision, Civil society pressure
    > Und als Ort in Bern haben wir diese Türe. Politisch Engagierte von euch werden diese Türe kennen. Diese Türe gehört zum Bundeshaus, zum Parlamentsgebäude. Das ist der Ort, wo man bei Initiativen und Referenten die Unterschriften übergibt. Nun, bei der e-ID, das war ein Kampf.
- 04:08 SPEAKER_01 · coded · **Civil society pressure** 0.9 “ist immer noch ein Kampf.”; **Parliamentary decision** 0.8 “Der Bund möchte gerne eine elektronische Identität anbieten”
    > ist immer noch ein Kampf. Die Problematik liegt dabei, dass der Bund möchte gerne eine elektronische Identität anbieten, aber es ist umstritten, wie diese Identität gestaltet werden soll und auch wie der Funktionsumfang aussehen soll.
- 04:31 SPEAKER_01 · coded · **Trust in the state for identity** 0.8 “man könne damit E-Commerce betreiben”
    > Beim Bund gibt es die Ansicht, es sei ein Login, man könne damit E-Commerce betreiben, das ist so ein Anwendungsbeispiel.
- 04:44 SPEAKER_01 · coded · **Trust in the state for identity** 0.9 “man gewisse Geschäfte mit einer Ausweispflicht tätigen kann”
    > Bei der eID geht es nicht um das, die eID ist kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer Ausweispflicht tätigen kann. Zum Beispiel rechtsgültige Verträge abschließen oder auch bei Unterschriftensammlungen, die könnte man ja auch digital durchführen, dann würde man viel Papier, viel Bäume retten.
- 05:08 SPEAKER_01 · coded · **Trust in the state for identity** 0.9 “wir wollen, dass die E-ID genutzt wird zur politischen Teilhabe”
    > Unsere Position ist, wir wollen, dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für irgendwelche kommerziellen Produkte.
- 05:20 SPEAKER_01 · coded · - · residual: Security
    > Die Geschichte um die E-ID ist schon ein paar Jahre alt. Der Bund hat verschiedene Konzepte erarbeitet. Es wurden Konzeptstudien gemacht.
- 05:31 SPEAKER_01 · coded · **Trust in the state for identity** 0.95 “Eine elektronische Identität muss sicher und vertrauenswürdig sein.”
    > Zwei Schlagworte sind in diesen Dokumenten immer wieder vorgekommen. Eine elektronische Identität muss sicher und vertrauenswürdig sein.
- 05:42 SPEAKER_01 · coded · **Trust in the state for identity** 0.9 “man ist zum Schluss gekommen, die beste Lösung für eine elektronische Identität sei es, dass man das privaten Anbietern überlässt.” · rejected (quote not in unit): Parliamentary decision
    > Ein Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen Personalausweis. Das wurde dann allerdings verworfen und man ist zum Schluss gekommen, die beste Lösung für eine elektronische Identität sei es, dass man das privaten Anbietern überlässt. Man spricht hier von sogenannten Identity Providers.
- 06:05 SPEAKER_01 · coded · **Trust in the state for identity** 0.8 “der Bund hatte vor ein paar Jahren, gab es schon mal ein E-ID-Projekt, die Swiss-ID” · rejected (quote not in unit): Parliamentary decision
    > Der Bund hatte vor ein paar Jahren, gab es schon mal ein E-ID-Projekt, die Swiss-ID, nicht wie hier geschrieben, sondern Swiss auf Französisch. Dieses Projekt ist gescheitert.
- 06:19 SPEAKER_01 · coded · **Trust in the state for identity** 0.9 “dass wir uns elektronisch im digitalen Raum ausweisen können.”
    > Die Neuauflage ist von einem Konsortium, der Swiss Sign Group. Zu der gehören unter anderem die Post, die SBB, die Swisscom, Banken und Versicherungen. Und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen, dass wir uns elektronisch im digitalen Raum ausweisen können.
- 06:45 SPEAKER_01 · coded · - · rejected (quote not in unit): Trust in the state for identity
    > Während der Prozess im Parlament gelaufen ist, haben die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen, mit der Fragestellung, ja, wer soll dann überhaupt eine solche elektronische Identität anbieten? Und, ihr seht, der blaue Balken ist relativ gross.
- 07:10 SPEAKER_01 · coded · **Trust in the state for identity** 1.0 “87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen.”
    > Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage war auch noch, ist die E-ID ein Bedürfnis? Hier sagten 43% der Befragten, ja, wir möchten in den nächsten 3 Jahren gerne eine elektronische Identität.
- 07:38 SPEAKER_01 · coded · **Trust in the state for identity** 1.0 “Das Vertrauen liegt bei einer elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen.”
    > Diese Umfrage, auch wenn sie von uns in Auftrag gegeben worden ist, ist sehr spannend, weil wir hatten vorhin das Thema sicher und vertrauenswürdig und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei einer elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen.
- 08:01 SPEAKER_01 · coded · **Civil society pressure** 0.95 “politisch Einfluss zu nehmen”
    > Immer dann, wenn Not am Mann ist, dann versuchen wir, politisch Einfluss zu nehmen und wenn die Not besonders groß ist, dann leiht sich ein Nerd einen Anzug, weil er besitzt ja keinen und hängt den Hoodie an den Haken.
- 08:17 SPEAKER_01 · coded · **Parliamentary decision** 0.9 “versucht, unsere Stimme geltend zu machen.”
    > Wir haben dann in der entsprechenden vorbereitenden Kommission im Parlament versucht, unsere Stimme geltend zu machen.
- 08:28 SPEAKER_01 · coded · **Parliamentary decision** 1.0 “eine Kommission in der Schweiz ist ein Parlamentsausschuss in Deutschland. Geschäfte werden, bevor sie im Plenum beraten werden, zuerst in einer kleineren Gruppe vorbesprochen und im Plenum werden Vorschläge erarbeitet.”
    > Als kleine Klammerbemerkung, eine Kommission in der Schweiz ist ein Parlamentsausschuss in Deutschland. Geschäfte werden, bevor sie im Plenum beraten werden, zuerst in einer kleineren Gruppe vorbesprochen und im Plenum werden Vorschläge erarbeitet. Das Äquivalent in Deutschland wäre etwa der Ausschuss.
- 08:49 SPEAKER_00 · coded · - · rejected (quote not in unit): Civil society pressure
    > Wir hatten auch einige
- 08:51 SPEAKER_01 · coded · - · rejected (quote not in unit): Parliamentary decision, Trust in the state for identity
    > Unterstützer, das sind Parlamentarier.
- 08:55 SPEAKER_01 · coded · **Trust in the state for identity** 0.9 “Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt.”; **Parliamentary decision** 0.8 “Die Parlamentsmehrheit hat gesagt, uns ist das egal.”
    > Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat gesagt, uns ist das egal. Wir wollen eine private Lösung mit diesem Swiss-Sign-Konsortium.
- 09:17 SPEAKER_01 · coded · **Civil society pressure** 1.0 “Man ergreift das Referendum und das haben wir dann auch gemacht.”
    > Und so ist es gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage nicht zufrieden ist. Man ergreift das Referendum und das haben wir dann auch gemacht. Die einen oder anderen von euch kennen die Plattform WeCollect. Mit WeCollect ist...
- 09:34 SPEAKER_01 · coded · **Trust in the state for identity** 0.7 “Wir hatten einen Startboost durch das. Eine große Mobilisierung und Informationskampagne am Anfang, die hat gezogen.” · rejected (quote not in unit): Civil society pressure
    > elektronisch Stimmen zu sammeln, respektive man kann das Unterschriftenformular zu großen Teilen ausdrucken und es ist schon an die richtige Adresse... die richtige Adresse ist schon eingefüllt. Wir hatten einen Startboost durch das. Eine große Mobilisierung und Informationskampagne am Anfang, die hat gezogen. Wir hatten in den wenigen Tagen
