# AI coding check, 2026-12-02 (ollama-gemma3-12b, unit segment)

`benchmarks/coding_check.py`: 33 units of the Swiss 36C3 talk (YakHack transcript), 1 failed, 795 s, prompt coding-2. 2 codes rejected because their quote is not in the unit; 17 units with a residual.

| Category | Units |
|---|---|
| Security flaws of e-voting | 6 |
| Civil society pressure | 4 |
| Trust in the state for identity | 2 |
| Parliamentary decision | 3 |

Research question: How do the speakers argue about e-voting and a state-issued electronic identity (e-ID) in Switzerland?

- 00:00 SPEAKER_00 · coded · - · rejected (quote not in unit): Security flaws of e-voting “die Zero-Knowledge-Proofs, die hatten alle Fehler drin”
    > kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweak geschrieben wurde, natürlich klar, weil da war es ja noch wirklich public. Aber vorher kam man ja nur über das NDA zu diesem Code. Und es verletzt übrigens Copyright, wenn ihr unseren Code da weiter verteilt. Das sah dann auch GitHub so. Sie mussten dann die Repositories, die Klone irgendwie runternehmen, aber nicht schnell 
- 00:30 SPEAKER_00 · coded · **Security flaws of e-voting** 1.0 “die Zero-Knowledge-Proofs, die hatten alle Fehler drin.”
    > Denn durch das Leak wurde erst möglich, dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver. Und stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code reingewillt hatte. Und sie fand heraus, dass die Implementation der Grundkonzepte dieses E-Votings, die Zero-Knowledge-
- 01:02 SPEAKER_00 · coded · **Security flaws of e-voting** 0.9 “Den Zero-Knowledge-Proofs, die versichern, dass jemand nur einmal abstimmen kann, dass seine Stimme dann richtig gezählt wurde, dass das gesamte Agenda richtig zusammengezählt wurde.”
    > Damit war also das Rückgrat der ganzen Lösung gebrochen. Den Zero-Knowledge-Proofs, die versichern, dass jemand nur einmal abstimmen kann, dass seine Stimme dann richtig gezählt wurde, dass das gesamte Agenda richtig zusammengezählt wurde. Und ihr Fazit war dann schlussendlich, burn it with fire.
- 01:22 SPEAKER_00 · coded · **Security flaws of e-voting** 0.95 “Ich verstehe die ganze Kryptosache nicht, aber ich verstehe, wenn man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie einen komischen Fallback macht und dann nur irgendwie was ins Log reinschreibt, das niemand liest. So kann ein System nicht zuverlässig funktionieren.”
    > Das war auch mein Eindruck, als ich mir das System angeschaut habe, als Kryptoleihe. Ich verstehe die ganze Kryptosache nicht, aber ich verstehe, wenn man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie einen komischen Fallback macht und dann nur irgendwie was ins Log reinschreibt, das niemand liest. So kann ein System nicht zuverlässig funktionieren.
- 01:43 SPEAKER_00 · coded · **Security flaws of e-voting** 0.8 “So muss es sich wahrscheinlich Sarah dann gefühlt haben,”
    > Und ich dachte dann, als ich diesen Tweet gelesen habe an dieses Bild, so muss es sich wahrscheinlich Sarah dann gefühlt haben,
- 01:52 SPEAKER_00 · coded · **Security flaws of e-voting** 0.8 “Fehler behoben, schwamm drüber.”
    > Und nun die Post, die liest jetzt wirklich dieses Twitter, weil ein paar Tage später stellt sich heraus, ah, war nicht so schlimm, Fehler behoben, schwamm drüber. Das Problem ist halt, und das Softwareentwicklung weiß ich das, man schreibt eine Zeile Code, um was zu fixen, dann hat man zwei neue Bugs. Zumindest bei mir so.
- 02:15 SPEAKER_00 · coded · **Civil society pressure** 0.95 “massiven Druck auf die Bundeskanzlei, auf die Post, auf Skittl und auf alle anderen Akteure, auf die Parlamentarier”
    > Und das Kernproblem war jetzt eigentlich, dass dieses ganze System so live gegangen wäre, hätten wir nicht massiven Druck auf die Bundeskanzlei, auf die Post, auf Skittl und auf alle anderen Akteure, auf die Parlamentarier, mit denen wir ja wöchentlich geredet haben. Das System wäre so live gegangen, ohne dass jemand von diesen Schwachstellen wusste, oder dass Leute von diesen Schwachstellen wusst
- 02:41 SPEAKER_00 · coded · **Parliamentary decision** 1.0 “als der Nationalrat, das heißt die kleine Kammer unseres nationalen Parlaments, die große Kammer, Entschuldigung, beschlossen hatte, das E-voting abzubrechen.”
    > Und an dieses Bild habe ich dann auch noch gedacht, als der Nationalrat, das heißt die kleine Kammer unseres nationalen Parlaments, die große Kammer, Entschuldigung, beschlossen hatte, das E-Voting abzubrechen.
- 02:55 SPEAKER_00 · coded · - · residual: Speaker predicts Ständerat will reject motion.
    > Nun, das ist jetzt noch kein Grund zum Jubel, denn die kleine Kammer, der Ständerat, der wird diese Motion dann sicher ablehnen. Und darum ist es auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium
- 03:14 SPEAKER_00 · failed · -
    > bei der wir eigentlich wollen, dass das E-Voting für die nächsten N-Jahre auf Eis gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen, gibt es jetzt etwas, wo man ein sicheres E-Voting-System machen kann, damit das nochmals neu evaluiert werden kann.
- 03:33 SPEAKER_00 · coded · - · residual: Introduction to a topic
    > Und weiter geht es jetzt mit Simon auf unsere Reise in Bern.
- 03:38 SPEAKER_01 · coded · - · residual: Speaker introduces the topic of e-ID.
    > Genau. Ich nehme euch mit nach Bern. Wir sprechen kurz über die E-ID.
- 03:45 SPEAKER_01 · coded · **Civil society pressure** 0.8 “Initiativen und Referenten die Unterschriften übergibt”
    > Und als Ort in Bern haben wir diese Türe. Politisch Engagierte von euch werden diese Türe kennen. Diese Türe gehört zum Bundeshaus, zum Parlamentsgebäude. Das ist der Ort, wo man bei Initiativen und Referenten die Unterschriften übergibt. Nun, bei der e-ID, das war ein Kampf.
- 04:08 SPEAKER_01 · coded · - · residual: Bund wants to offer an e-ID, but its design and scope are disputed.
    > ist immer noch ein Kampf. Die Problematik liegt dabei, dass der Bund möchte gerne eine elektronische Identität anbieten, aber es ist umstritten, wie diese Identität gestaltet werden soll und auch wie der Funktionsumfang aussehen soll.
- 04:31 SPEAKER_01 · coded · - · residual: Speaker describes a perceived view of the federal government regarding the e-ID's functionality.
    > Beim Bund gibt es die Ansicht, es sei ein Login, man könne damit E-Commerce betreiben, das ist so ein Anwendungsbeispiel.
- 04:44 SPEAKER_01 · coded · - · residual: Describes potential uses of an e-ID.
    > Bei der eID geht es nicht um das, die eID ist kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer Ausweispflicht tätigen kann. Zum Beispiel rechtsgültige Verträge abschließen oder auch bei Unterschriftensammlungen, die könnte man ja auch digital durchführen, dann würde man viel Papier, viel Bäume retten.
- 05:08 SPEAKER_01 · coded · - · residual: Speaker wants e-ID for political participation.
    > Unsere Position ist, wir wollen, dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für irgendwelche kommerziellen Produkte.
- 05:20 SPEAKER_01 · coded · - · residual: Describes the history of the e-ID development.
    > Die Geschichte um die E-ID ist schon ein paar Jahre alt. Der Bund hat verschiedene Konzepte erarbeitet. Es wurden Konzeptstudien gemacht.
- 05:31 SPEAKER_01 · coded · - · residual: Statement about requirements for e-ID.
    > Zwei Schlagworte sind in diesen Dokumenten immer wieder vorgekommen. Eine elektronische Identität muss sicher und vertrauenswürdig sein.
- 05:42 SPEAKER_01 · coded · - · residual: Parliamentary decision about identity provider outsourcing.
    > Ein Konzept, das angeschaut worden ist, ist ähnlich wie in Deutschland beim neuen Personalausweis. Das wurde dann allerdings verworfen und man ist zum Schluss gekommen, die beste Lösung für eine elektronische Identität sei es, dass man das privaten Anbietern überlässt. Man spricht hier von sogenannten Identity Providers.
- 06:05 SPEAKER_01 · coded · **Security flaws of e-voting** 0.8 “Dieses Projekt ist gescheitert.” · residual: Project failure
    > Der Bund hatte vor ein paar Jahren, gab es schon mal ein E-ID-Projekt, die Swiss-ID, nicht wie hier geschrieben, sondern Swiss auf Französisch. Dieses Projekt ist gescheitert.
- 06:19 SPEAKER_01 · coded · - · residual: Speakers describe a consortium taking on a state function.
    > Die Neuauflage ist von einem Konsortium, der Swiss Sign Group. Zu der gehören unter anderem die Post, die SBB, die Swisscom, Banken und Versicherungen. Und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen, dass wir uns elektronisch im digitalen Raum ausweisen können.
- 06:45 SPEAKER_01 · coded · **Civil society pressure** 0.8 “Die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen” · rejected (quote not in unit): Trust in the state for identity “87% der Befragten wollen eine E-ID vom Staat”
    > Während der Prozess im Parlament gelaufen ist, haben die Digitale Gesellschaft, Public Beta und WeCollect eine repräsentative Umfrage erstellen lassen, mit der Fragestellung, ja, wer soll dann überhaupt eine solche elektronische Identität anbieten? Und, ihr seht, der blaue Balken ist relativ gross.
- 07:10 SPEAKER_01 · coded · **Trust in the state for identity** 1.0 “87% der Befragten wollen eine E-ID vom Staat”
    > Wenn wir auflösen, sehen wir, 87% der Befragten wollen eine E-ID vom Staat. Nur 2% von privaten Unternehmen. Allerdings, eine weitere Frage dieser Umfrage war auch noch, ist die E-ID ein Bedürfnis? Hier sagten 43% der Befragten, ja, wir möchten in den nächsten 3 Jahren gerne eine elektronische Identität.
- 07:38 SPEAKER_01 · coded · **Trust in the state for identity** 1.0 “Das Vertrauen liegt bei einer elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen.”
    > Diese Umfrage, auch wenn sie von uns in Auftrag gegeben worden ist, ist sehr spannend, weil wir hatten vorhin das Thema sicher und vertrauenswürdig und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei einer elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen.
- 08:01 SPEAKER_01 · coded · - · residual: Seeking political influence in a crisis.
    > Immer dann, wenn Not am Mann ist, dann versuchen wir, politisch Einfluss zu nehmen und wenn die Not besonders groß ist, dann leiht sich ein Nerd einen Anzug, weil er besitzt ja keinen und hängt den Hoodie an den Haken.
- 08:17 SPEAKER_01 · coded · **Parliamentary decision** 1.0 “Wir haben dann in der entsprechenden vorbereitenden Kommission im Parlament versucht, unsere Stimme geltend zu machen.”
    > Wir haben dann in der entsprechenden vorbereitenden Kommission im Parlament versucht, unsere Stimme geltend zu machen.
- 08:28 SPEAKER_01 · coded · - · residual: Explanation of parliamentary committees.
    > Als kleine Klammerbemerkung, eine Kommission in der Schweiz ist ein Parlamentsausschuss in Deutschland. Geschäfte werden, bevor sie im Plenum beraten werden, zuerst in einer kleineren Gruppe vorbesprochen und im Plenum werden Vorschläge erarbeitet. Das Äquivalent in Deutschland wäre etwa der Ausschuss.
- 08:49 SPEAKER_00 · coded · - · residual: Acknowledges supporters
    > Wir hatten auch einige
- 08:51 SPEAKER_01 · coded · - · residual: Speakers mention parliamentarians as supporters.
    > Unterstützer, das sind Parlamentarier.
- 08:55 SPEAKER_01 · coded · **Parliamentary decision** 1.0 “Die Parlamentsmehrheit hat gesagt, uns ist das egal. Wir wollen eine private Lösung”
    > Die haben unser Anliegen nach einer staatlichen und nicht privaten EID unterstützt. Die Unterstützung war allerdings zu knapp. Die Parlamentsmehrheit hat gesagt, uns ist das egal. Wir wollen eine private Lösung mit diesem Swiss-Sign-Konsortium.
- 09:17 SPEAKER_01 · coded · **Civil society pressure** 1.0 “Man ergreift das Referendum und das haben wir dann auch gemacht.”
    > Und so ist es gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage nicht zufrieden ist. Man ergreift das Referendum und das haben wir dann auch gemacht. Die einen oder anderen von euch kennen die Plattform WeCollect. Mit WeCollect ist...
- 09:34 SPEAKER_01 · coded · - · residual: Mobilization campaign after initial boost.
    > elektronisch Stimmen zu sammeln, respektive man kann das Unterschriftenformular zu großen Teilen ausdrucken und es ist schon an die richtige Adresse... die richtige Adresse ist schon eingefüllt. Wir hatten einen Startboost durch das. Eine große Mobilisierung und Informationskampagne am Anfang, die hat gezogen. Wir hatten in den wenigen Tagen

## Suggested categories (5, 148 s)

- **Government Action & Design** (4 units): This category covers discussions about the actions, plans, and design choices of the government (federal or cantonal) regarding e-voting and e-IDs.
    - Coding rule: Code when speakers discuss the government's intentions, proposed features, or design of e-voting or e-ID systems. Distinguish from 'Parliamentary decision' by focusing on the *planning* and *design* aspects rather than the formal decision-making process.
    - Anchor example: “ist immer noch ein Kampf. Die Problematik liegt dabei, dass der Bund möchte gerne eine elektronische Identität anbieten, aber es ist umstritten, wie diese Identität gestaltet werden soll und auch wie der Funktionsumfang aussehen soll.”
    - Notes: Bund wants to offer an e-ID, but its design and scope are disputed. | Speaker describes a perceived view of the federal government regarding the e-ID's functionality. | Describes potential uses of an e-ID. | Statement about requirements for e-ID.
- **Parliamentary Process Details** (2 units): This category captures discussions about the specific workings and procedures of the Swiss parliament, including committees and motions.
    - Coding rule: Code when speakers explain how parliament functions, discuss specific motions, or predict parliamentary outcomes. Differentiate from 'Parliamentary decision' by focusing on the *process* rather than the decision itself.
    - Anchor example: “Nun, das ist jetzt noch kein Grund zum Jubel, denn die kleine Kammer, der Ständerat, der wird diese Motion dann sicher ablehnen. Und darum ist es auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium”
    - Notes: Speaker predicts Ständerat will reject motion. | Explanation of parliamentary committees.
- **E-ID Functionality & History** (2 units): This category includes discussions about the intended uses, development timeline, and evolution of the e-ID concept.
    - Coding rule: Code when speakers describe the potential applications of an e-ID or discuss its historical development. Distinguish from 'Government Action & Design' by focusing on the *functionality* and *history* rather than the design choices.
    - Anchor example: “Die Geschichte um die E-ID ist schon ein paar Jahre alt. Der Bund hat verschiedene Konzepte erarbeitet. Es wurden Konzeptstudien gemacht.”
    - Notes: Speaker wants e-ID for political participation. | Describes the history of the e-ID development.
- **Public & Political Support** (2 units): This category covers expressions of support for e-voting or e-IDs, including from parliamentarians and other stakeholders.
    - Coding rule: Code when speakers acknowledge or mention supporters of e-voting or e-IDs, including specific parliamentarians. Distinguish from 'Civil society pressure' by focusing on *expressions of support* rather than active pressure or lobbying.
    - Anchor example: “Wir hatten auch einige”
    - Notes: Acknowledges supporters | Speakers mention parliamentarians as supporters.
- **Outsourcing & State Function** (2 units): This category covers discussions about the delegation of state functions to external entities, particularly in the context of e-ID or identity provider services.
    - Coding rule: Code when speakers discuss the outsourcing of state functions or the involvement of consortia in providing services traditionally handled by the state. Distinguish from 'Parliamentary decision' by focusing on the *delegation* of responsibility, not the decision itself.
    - Anchor example: “Die Neuauflage ist von einem Konsortium, der Swiss Sign Group. Zu der gehören unter anderem die Post, die SBB, die Swisscom, Banken und Versicherungen. Und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen, dass wir uns elektronisch im digitalen Raum ausweisen können.”
    - Notes: Parliamentary decision about identity provider outsourcing. | Speakers describe a consortium taking on a state function.
