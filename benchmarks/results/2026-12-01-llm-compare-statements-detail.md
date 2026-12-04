# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 95% de function words; statements contradicted 1, quote_failed 2, supported 8, unsupported 3 | 106 s | 29 | 2656 / 16384 | 309 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'politics', 3 topics, 2 persons | 6 s | 1 | 1959 / 16384 | 16 words |  |
| npu-gemma3 | ami-10min | summary | 98% en function words; statements contradicted 1, quote_failed 1, supported 9, unsupported 1 | 88 s | 26 | 2614 / 16384 | 240 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Design Meeting', 3 topics, 4 persons | 6 s | 1 | 1591 / 16384 | 18 words |  |
| npu-qwen3 | swiss-10min | summary | 89% de function words; statements quote_failed 2, supported 2, unsupported 5 | 91 s | 24 | 2927 / 16384 | 197 words |  |
| npu-qwen3 | swiss-10min | categories | ok: genre 'Politik und Sicherheit', 5 topics, 6 persons | 11 s | 1 | 2177 / 16384 | 33 words |  |
| npu-qwen3 | ami-10min | summary | 100% en function words; statements supported 3, unsupported 4 | 53 s | 14 | 2620 / 16384 | 218 words |  |
| npu-qwen3 | ami-10min | categories | ok: genre 'Technology', 4 topics, 0 persons | 6 s | 1 | 1535 / 16384 | 19 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1; `npu-qwen3` = qwen3-it:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress behandelt die Probleme im Zusammenhang mit einem geplanten E-Voting-System in der Schweiz. Die Folge konzentriert sich auf Sicherheitslücken und den Widerstand gegen eine von privaten Unternehmen dominierte Lösung.

Die Episode beginnt damit, dass ein Leak von Code bekannt wurde, der offenbar mit klonalen Kopien zu tun hatte und nun von Twitter überwacht wird. Dies ermöglichte es Sicherheitsforschern wie Sarah Jamie Lewis von der Open Privacy Research Society, die massive Fehler in der Implementierung der Zero Knowledge Proofs aufdeckte – diese versprechen, dass eine Stimme nur einmal abgegeben werden kann und das Ergebnis korrekt gezählt wird. Die Fehler waren so gravierend, dass sie als „Burn it with fire“ bezeichnet wurden – ein Urteil, das der Moderator ebenfalls teilte. Ein wichtiger Punkt ist die Verletzung des Copyrights bei der Weitergabe des Codes. GitHub musste Klone herunternehmen, konnte dies aber nicht schnell genug. Durch den Leak wurden Sicherheitsforscher wie Sarah Jamie Lewis dazu angeregt, sich mit dem Thema zu befassen und die Schwachstellen zu identifizieren.

Trotzdem wurde das Problem zeitnah behoben und als weniger schlimm abgetan – wobei der Moderator betont, dass ein Softwareentwickler diese Art von Fehler häufig macht. Das eigentliche Problem bestand darin, dass das System ohne Kenntnis der Schwachstellen live gehen sollte, was massive Druck auf die Bundeskanzlei und andere Akteure auswirken hätte. Die Diskussion dreht sich um die Frage der staatlichen versus privaten E-ID – während ein Großteil der Bevölkerung eine Lösung des Staates bevorzugt, unterstützen Parlamentarier eine private Lösung durch ein Konsortium. Um dieser Entwicklung entgegenzuwirken, wurde ein E-Voting-Moratorium initiiert, das nun auf Widerpart stößt. Die Zusammenfassung schließt mit der Beobachtung, dass die Unterstützung für eine staatliche E-ID zwar vorhanden ist, aber von privaten Unternehmen abweicht und durch die Parlamentsmehrheit ignoriert wird. Es werden politische Auseinandersetzungen über digitale Identitäten sowie das Thema „Vikollekt“ erwähnt.

**Statements** (status · sentence · cited passage: time, speaker, verdict, quote)

1. **quote_failed** · Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress behandelt die Probleme im Zusammenhang mit einem geplanten E-Voting-System in der Schweiz.
    - quoted words not in the passage: ['Schweiz: Netzpolitik zwischen Bodensee und Matterhorn']
    - [1] 00:06 ? · not_addressed 0.60 · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [3] 00:17 ? · not_addressed 0.80 · “ist, kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweet”
    - [24] 02:15 ? · not_addressed 0.60 · “paar Tage später stellte sich heraus: War nicht so schlimm. Fehler behoben. Schwamm”
2. **unsupported** · Die Folge konzentriert sich auf Sicherheitslücken und den Widerstand gegen eine von privaten Unternehmen dominierte Lösung.
    - [69] 06:49 ? · not_addressed 0.60 · “Versicherungen und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen,”
    - [70] 06:57 ? · not_addressed 0.60 · “dass wir uns elektronisch im digitalen Raum ausweisen können. Während der Prozess im”
3. **supported** · Die Episode beginnt damit, dass ein Leak von Code bekannt wurde, der offenbar mit klonalen Kopien zu tun hatte und nun von Twitter überwacht wird.
    - [1] 00:06 ? · supports 0.95 · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [2] 00:13 ? · supports 0.90 · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
4. **supported** · Dies ermöglichte es Sicherheitsforschern wie Sarah Jamie Lewis von der Open Privacy Research Society, die massive Fehler in der Implementierung der Zero Knowledge Proofs aufdeckte – diese versprechen, dass eine Stimme nur einmal abgegeben werden kann und das Ergebnis korrekt gezählt wird.
    - [10] 01:01 ? · supports 0.95 · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [11] 01:05 ? · supports 0.95 · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [13] 01:15 ? · contradicts 0.95 · “einzelne. "Every single one." Damit war das Rückgrat der ganzen Lösung gebrochen.”
    - [14] 01:23 ? · not checked · “Denn die Zero Knowledge Proofs, die versichern, dass jemand nur einmal”
5. **quote_failed** · Die Fehler waren so gravierend, dass sie als „Burn it with fire“ bezeichnet wurden – ein Urteil, das der Moderator ebenfalls teilte.
    - quoted words not in the passage: ['Burn it with fire']
    - [16] 01:32 ? · supports 0.95 · “richtig zusammengezählt wurde. Ihr Fazit war dann schlussendlich: "Burn it with”
    - [19] 01:47 ? · supports 0.95 · “man Kryptoschlüssel lädt, die nicht laden kann und dann irgendwie einen komischen”
6. **supported** · Ein wichtiger Punkt ist die Verletzung des Copyrights bei der Weitergabe des Codes.
    - [6] 00:33 ? · supports 0.85 · “unserem Code weiterverteilt. Da sah dann auch GitHub so, sie mussten dann die Klone”
7. **supported** · GitHub musste Klone herunternehmen, konnte dies aber nicht schnell genug.
    - [7] 00:43 ? · supports 0.85 · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”
8. **supported** · Durch den Leak wurden Sicherheitsforscher wie Sarah Jamie Lewis dazu angeregt, sich mit dem Thema zu befassen und die Schwachstellen zu identifizieren.
    - [10] 01:01 ? · supports 0.95 · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [11] 01:05 ? · supports 0.90 · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
9. **supported** · Trotzdem wurde das Problem zeitnah behoben und als weniger schlimm abgetan – wobei der Moderator betont, dass ein Softwareentwickler diese Art von Fehler häufig macht.
    - [24] 02:15 ? · supports 0.90 · “paar Tage später stellte sich heraus: War nicht so schlimm. Fehler behoben. Schwamm”
    - [26] 02:24 ? · supports 0.85 · “schreiben eine Zeile Code, um etwas zu fixen, dann hat man zwei neue Bugs,”
10. **supported** · Das eigentliche Problem bestand darin, dass das System ohne Kenntnis der Schwachstellen live gehen sollte, was massive Druck auf die Bundeskanzlei und andere Akteure auswirken hätte.
    - [28] 02:36 ? · supports 0.95 · “System so live gegangen wäre, hätte mir nicht massiven Druck auf die”
    - [29] 02:40 ? · supports 0.95 · “Bundeskanzlei, auf die Post, auf Scytl und auf alle anderen Akteure, auf die”
11. **unsupported** · Die Diskussion dreht sich um die Frage der staatlichen versus privaten E-ID – während ein Großteil der Bevölkerung eine Lösung des Staates bevorzugt, unterstützen Parlamentarier eine private Lösung durch ein Konsortium.
    - [69] 06:49 ? · not_addressed 0.60 · “Versicherungen und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen,”
    - [70] 06:57 ? · not_addressed 0.60 · “dass wir uns elektronisch im digitalen Raum ausweisen können. Während der Prozess im”
    - [74] 07:25 ? · not_addressed 0.60 · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
    - [75] 07:31 ? · not checked · “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
    - [93] 09:26 ? · not checked · “egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium. Und so ist es”
12. **contradicted** · Um dieser Entwicklung entgegenzuwirken, wurde ein E-Voting-Moratorium initiiert, das nun auf Widerpart stößt.
    - [39] 03:38 ? · not_addressed 0.80 · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
    - [40] 03:43 ? · contradicts 0.95 · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”
13. **supported** · Die Zusammenfassung schließt mit der Beobachtung, dass die Unterstützung für eine staatliche E-ID zwar vorhanden ist, aber von privaten Unternehmen abweicht und durch die Parlamentsmehrheit ignoriert wird.
    - [81] 08:11 ? · supports 0.95 · “elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen. Immer”
14. **unsupported** · Es werden politische Auseinandersetzungen über digitale Identitäten sowie das Thema „Vikollekt“ erwähnt.
    - [96] 09:45 ? · not_addressed 0.60 · “gemacht. Die eine oder andere von euch kennen die Plattform Vikollekt. Mit Vikollekt”
    - [97] 09:50 ? · not_addressed 0.60 · “ist elektronisch Stimmen zu sammeln respektive Unterschriften Formular zu”

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "digital identity", "cybersecurity"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```

## ami-10min · summary · npu-gemma3

This podcast episode, titled “ES2002a: remote control design kick-off,” centers around a project initiation meeting for designing a new remote control. Laura, the project manager, convenes the team consisting of David (an industrial designer), Andrew (marketing), and Craig (User Interface expert). Initially, the meeting aims to quickly establish familiarity amongst the participants.

The team begins with a low-pressure activity – drawing their favorite animal and describing its characteristics. This exercise reveals individual preferences and styles, with David enthusiastically advocating for beagles due to their affectionate nature and robust health. Craig expresses an affinity for monkeys, fueled by a preoccupation with the potential dangers of a post-apocalyptic world where intelligent apes might dominate.  David initially struggles to produce a recognizable drawing, eventually settling on an impressionistic depiction of a dog he identifies as his own pet.

The discussion then pivots to the project’s financial considerations, with discussions revolving around wholesale versus retail pricing for the remote control. The team acknowledges uncertainty regarding international sales and their impact on design choices, particularly concerning regional variations in keypad layouts and character sets. David raises concerns about potential frequency zones and symbol differences across different markets, highlighting the complexities of designing for a global audience. The team briefly explores whether international sales will influence design decisions regarding complexity, acknowledging that varying market preferences might necessitate more sophisticated remote controls. Ultimately, the episode concludes with an unresolved discussion about next steps and further financial analysis.

**Statements** (status · sentence · cited passage: time, speaker, verdict, quote)

1. **quote_failed** · This podcast episode, titled “ES2002a: remote control design kick-off,” centers around a project initiation meeting for designing a new remote control.
    - quoted words not in the passage: ['ES2002a: remote control design kick-off,']
    - [3] 00:55 Speaker B · supports 0.95 · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
2. **supported** · Laura, the project manager, convenes the team consisting of David (an industrial designer), Andrew (marketing), and Craig (User Interface expert).
    - [3] 00:55 Speaker B · supports 0.95 · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
    - [6] 01:17 Speaker A · supports 0.95 · “Hi I'm David and I'm supposed to be an industrial designer”
    - [9] 01:25 Speaker C · supports 0.95 · “Um I'm Craig and I'm User Interface”
    - [8] 01:21 Speaker D · not checked · “And I'm Andrew and I'm uh our marketing”
    - [10] 01:26 Speaker D · not checked · “expert”
3. **supported** · Initially, the meeting aims to quickly establish familiarity amongst the participants.
    - [3] 00:55 Speaker B · supports 0.95 · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
4. **supported** · The team begins with a low-pressure activity – drawing their favorite animal and describing its characteristics.
    - [18] 02:19 Speaker B · supports 0.95 · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
5. **supported** · This exercise reveals individual preferences and styles, with David enthusiastically advocating for beagles due to their affectionate nature and robust health.
    - [27] 03:09 Speaker D · supports 0.85 · “is like”
    - [28] 03:23 Speaker D · supports 0.90 · “A beagle”
    - [29] 03:31 Speaker D · supports 0.95 · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
6. **supported** · Craig expresses an affinity for monkeys, fueled by a preoccupation with the potential dangers of a post-apocalyptic world where intelligent apes might dominate.
    - [32] 04:14 Speaker C · supports 0.85 · “Well my favourite animal would be a monkey”
7. **contradicted** · David initially struggles to produce a recognizable drawing, eventually settling on an impressionistic depiction of a dog he identifies as his own pet.
    - [36] 04:40 Speaker A · not_addressed 0.60 · “There's too much gear”
    - [58] 06:06 Speaker B · contradicts 0.85 · “That doesn't really look like him actually”
8. **supported** · The discussion then pivots to the project’s financial considerations, with discussions revolving around wholesale versus retail pricing for the remote control.
    - [80] 07:52 Speaker B · supports 0.95 · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
    - [81] 08:08 Speaker D · supports 0.95 · “'Kay”
    - [82] 08:16 Speaker D · supports 0.90 · “Um can we just go over that again”
9. **supported** · The team acknowledges uncertainty regarding international sales and their impact on design choices, particularly concerning regional variations in keypad layouts and character sets.
    - [84] 08:19 Speaker D · supports 0.95 · “Uh so bas at twel Alright yeah Okay”
    - [85] 08:25 Speaker D · supports 0.95 · “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”
    - [86] 08:28 Speaker B · supports 0.90 · “All together”
    - [87] 08:34 Speaker B · not checked · “Um I dunno I imagine That's a good question”
    - [88] 08:38 Speaker D · not checked · “Our sale our sale anyway Yeah okay okay”
    - [89] 08:39 Speaker B · not checked · “I imagine it probably is our sale actually because it's probably up to the”
    - [90] 08:44 Speaker B · not checked · “the um the retailer to uh sell it for whatever price they want Um”
    - [101] 09:13 Speaker B · not checked · “Oh yeah regions and stuff yeah Yeah Okay”
10. **unsupported** · David raises concerns about potential frequency zones and symbol differences across different markets, highlighting the complexities of designing for a global audience.
    - [103] 09:24 Speaker A · not_addressed 0.80 · “Hmm”
    - [104] 09:25 Speaker D · not_addressed 0.60 · “Um”
    - [105] 09:28 Speaker D · not_addressed 0.60 · “I don't know”
    - [106] 09:31 Speaker D · not checked · “Yeah”
    - [107] 09:31 Speaker A · not checked · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
11. **supported** · The team briefly explores whether international sales will influence design decisions regarding complexity, acknowledging that varying market preferences might necessitate more sophisticated remote controls.
    - [109] 09:40 Speaker D · supports 0.90 · “Yeah”
    - [110] 09:41 Speaker A · supports 0.85 · “So possibly”
    - [111] 09:42 Speaker D · not_addressed 0.60 · “Yeah And then a and then al the other thing international is on top of the price I'm thinking”
    - [112] 09:50 Speaker D · not checked · “the price might might appeal to a certain market in one region whereas in another it'll be different so”
12. **supported** · Ultimately, the episode concludes with an unresolved discussion about next steps and further financial analysis.
    - [79] 07:45 Speaker B · supports 0.90 · “Okay uh we now need to discuss the project finance Um”

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Design Meeting",
  "topics": ["Product Design", "Marketing", "User Interface"],
  "public_persons": ["Laura", "David", "Andrew", "Craig"]
}
```

## swiss-10min · summary · npu-qwen3

Ein Leak eines E-Voting-Systems wurde publik, wodurch Sicherheitsforscher, wie Sarah Jamie Lewis von der Open Privacy Research Society, auf das Thema reagierten. Die Implementierung der Zero Knowledge Proofs, die für die Einmaligkeit der Abstimmung zuständig sind, war vollständig fehlerbehaftet – „every single one“ – was das Rückgrat des Systems brach. Der Fazit lautete: „Burn it with fire“, was auch als persönlicher Eindruck eines Kryptolaies beschrieben wurde. Das System wäre ohne Druck auf die Bundeskanzlei, die Post, Scytl und Parlamentarier live gegangen, wodurch Schwachstellen unbekannt geblieben wären. Nach der Abbrechung des E-Votings durch den Nationalrat wurde eine Initiative für ein E-Voting-Moratorium vorgeschlagen, um die Technik in Zukunft neu zu bewerten. Das Thema E-ID wird im Bundeshaus in Bern diskutiert, wo der Bund eine elektronische Identität als Login für E-Commerce sieht, während die Position ist, dass E-ID für politische Teilhabe, nicht kommerzielle Zwecke, vorgesehen ist. Eine Umfrage ergab, dass 87 Prozent der Befragten eine E-ID vom Staat wünschen, während nur zwei Prozent privaten Unternehmen zugeschrieben werden. 43 Prozent sehen in der E-ID ein Bedürfnis. Die Parlamentskommission erklärte, dass eine staatliche E-ID von den Mehrheit der Parlamentarier gewünscht wird, obwohl die Unterstützung knapp war und schließlich ein Referendum organisiert wurde.

**Statements** (status · sentence · cited passage: time, speaker, verdict, quote)

1. **unsupported** · Ein Leak eines E-Voting-Systems wurde publik, wodurch Sicherheitsforscher, wie Sarah Jamie Lewis von der Open Privacy Research Society, auf das Thema reagierten.
    - [1] 00:06 ? · not_addressed 0.70 · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [2] 00:13 ? · not_addressed 0.70 · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
    - [3] 00:17 ? · not_addressed 0.70 · “ist, kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweet”
    - [4] 00:21 ? · not checked · “geschrieben wurde, natürlich klar, weil da war's ja wirklich public. Aber vorher kam”
    - [5] 00:26 ? · not checked · “man ja nur über das NDA zu den Code. Und es verletzt übrigens Copyright, wenn ihr”
    - [6] 00:33 ? · not checked · “unserem Code weiterverteilt. Da sah dann auch GitHub so, sie mussten dann die Klone”
    - [7] 00:43 ? · not checked · “runter nehmen, aber nicht schnell genug. Denn durch das Leak wurde erst möglich,”
    - [8] 00:51 ? · not checked · “dass sich namhafte Sicherheitsforschende auf dieses Thema gestürzt haben. Zum”
    - [9] 00:55 ? · not checked · “Beispiel die Open Privacy Research Society, jetzt eben halt aus Vancouver und”
    - [10] 01:01 ? · not checked · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [11] 01:05 ? · not checked · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
2. **quote_failed** · Die Implementierung der Zero Knowledge Proofs, die für die Einmaligkeit der Abstimmung zuständig sind, war vollständig fehlerbehaftet – „every single one“ – was das Rückgrat des Systems brach.
    - quoted words not in the passage: ['every single one']
    - [11] 01:05 ? · not_addressed 0.70 · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [12] 01:10 ? · supports 0.95 · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
    - [14] 01:23 ? · not_addressed 0.70 · “Denn die Zero Knowledge Proofs, die versichern, dass jemand nur einmal”
    - [15] 01:26 ? · not checked · “abstimmen kann, dass seine Stimme richtig gezählt wurde. Dass das Gesamtergebnis”
3. **quote_failed** · Der Fazit lautete: „Burn it with fire“, was auch als persönlicher Eindruck eines Kryptolaies beschrieben wurde.
    - quoted words not in the passage: ['Burn it with fire']
    - [16] 01:32 ? · not_addressed 0.70 · “richtig zusammengezählt wurde. Ihr Fazit war dann schlussendlich: "Burn it with”
    - [18] 01:43 ? · not_addressed 0.70 · “Kryptolaie. Ich verstehe die ganze Kryptosache nicht. Aber ich verstehe, wenn”
4. **unsupported** · Das System wäre ohne Druck auf die Bundeskanzlei, die Post, Scytl und Parlamentarier live gegangen, wodurch Schwachstellen unbekannt geblieben wären.
    - [28] 02:36 ? · not_addressed 0.70 · “System so live gegangen wäre, hätte mir nicht massiven Druck auf die”
    - [29] 02:40 ? · not_addressed 0.70 · “Bundeskanzlei, auf die Post, auf Scytl und auf alle anderen Akteure, auf die”
    - [30] 02:45 ? · not_addressed 0.70 · “Parlamentarier, mit denen wir wöchentlich geredet haben... Das System wäre so live”
    - [31] 02:50 ? · not checked · “gegangen ohne dass irgendjemand von diesen Schwachstellen wusste oder, dass Leute von”
    - [32] 02:55 ? · not checked · “diesen Schwachstellen wussten, aber sie für sich selbst beanspruchen. Und an”
    - [33] 02:59 ? · not checked · “dieses Bild habe ich dann auch noch gedacht, als der Nationalrat - das heisst”
    - [34] 03:02 ? · not checked · “die große Kammer unseres nationalen Parlaments - beschlossen hatte, das”
5. **unsupported** · Nach der Abbrechung des E-Votings durch den Nationalrat wurde eine Initiative für ein E-Voting-Moratorium vorgeschlagen, um die Technik in Zukunft neu zu bewerten.
    - [35] 03:10 ? · not_addressed 0.70 · “E-Voting abzubrechen. Nun, das ist jetzt noch kein Grund zum Jubel. Denn die kleine”
    - [36] 03:19 ? · not_addressed 0.70 · “Kammer, der Ständerat, wird diese Motion dann sicher ablehnen. Und darum ist es”
    - [37] 03:25 ? · not_addressed 0.70 · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
    - [38] 03:32 ? · not checked · “bei der wir eigentlich wollen, dass das E-Voting für die nächsten n Jahre auf Eis”
    - [39] 03:38 ? · not checked · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
    - [40] 03:43 ? · not checked · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”
6. **unsupported** · Das Thema E-ID wird im Bundeshaus in Bern diskutiert, wo der Bund eine elektronische Identität als Login für E-Commerce sieht, während die Position ist, dass E-ID für politische Teilhabe, nicht kommerzielle Zwecke, vorgesehen ist.
    - [45] 04:12 ? · not_addressed 0.70 · “Bundeshaus, zum Parlamentsgebäude. Das ist der Ort, wo man bei Initiativen und”
    - [46] 04:17 ? · not_addressed 0.70 · “Referenden die Unterschriften übergibt. Bei der E-ID, das war ein Kampf, ist immer”
    - [47] 04:26 ? · not_addressed 0.70 · “noch ein Kampf. Die Problematik liegt dabei, dass... Der Bund möchte gerne eine”
    - [48] 04:35 ? · not checked · “elektronische Identität anbieten, aber es ist umstritten, wie diese Identität”
    - [49] 04:42 ? · not checked · “gestaltet werden soll und auch, wie der Funktionsumfang aussehen soll. Beim Bund”
    - [50] 04:50 ? · not checked · “gibt es die Ansicht, es sei ein Login. Man könne damit E-Commerce betreiben. Das ist”
    - [51] 04:57 ? · not checked · “so ein Anwendungsbeispiel. Klar, bei der E-ID geht es nicht um das. Die E-ID ist”
    - [52] 05:04 ? · not checked · “kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer”
    - [53] 05:10 ? · not checked · “Ausweispflicht tätigen kann, zum Beispiel rechtsgültige Verträge abschließen oder”
    - [54] 05:15 ? · not checked · “auch bei Unterschriftensammlungen. Die könnte man ja auch digital durchführen.”
    - [55] 05:20 ? · not checked · “Dann würde man viel Papier, viele Bäume retten. Unsere Position ist: Wir wollen,”
    - [56] 05:28 ? · not checked · “dass die E-ID genutzt wird zur politischen Teilhabe und nicht als Login für”
    - [57] 05:34 ? · not checked · “irgendwelche kommerziellen Produkte. Die Geschichte um die E-ID ist schon ein paar”
7. **supported** · Eine Umfrage ergab, dass 87 Prozent der Befragten eine E-ID vom Staat wünschen, während nur zwei Prozent privaten Unternehmen zugeschrieben werden.
    - [74] 07:25 ? · supports 0.95 · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
    - [75] 07:31 ? · supports 0.95 · “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
8. **supported** · 43 Prozent sehen in der E-ID ein Bedürfnis.
    - [77] 07:46 ? · supports 0.95 · “sagten 43 Prozent der Befragten: Ja, wir möchten in den nächsten drei Jahren gerne”
9. **unsupported** · Die Parlamentskommission erklärte, dass eine staatliche E-ID von den Mehrheit der Parlamentarier gewünscht wird, obwohl die Unterstützung knapp war und schließlich ein Referendum organisiert wurde.
    - [80] 08:04 ? · not_addressed 0.70 · “und vertrauenswürdig, und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei der”
    - [81] 08:11 ? · not_addressed 0.70 · “elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen. Immer”
    - [82] 08:19 ? · not_addressed 0.85 · “dann, wenn Not am Mann ist, dann versuchen wir, politisch Einfluss zu nehmen. Und”
    - [83] 08:25 ? · not checked · “wenn die Not besonders groß ist, dann leiht sich ein Nerd einen Anzug, weil er”
    - [84] 08:30 ? · not checked · “besitzt ja keinen und hängt den Hoodie an den Haken. Und wir haben dann in der”
    - [85] 08:37 ? · not checked · “entsprechenden vorberatenden Kommission im Parlament versucht, unsere Stimme geltend”
    - [86] 08:43 ? · not checked · “zu machen als kleine Klammer- Bemerkung. Eine Kommission in der Schweiz ist ein”
    - [87] 08:50 ? · not checked · “Parlamentsausschuss in Deutschland. Geschäfte werden, bevor sie im Plenum”
    - [88] 08:54 ? · not checked · “beraten werden, in einer kleineren Gruppe vorbesprochen. Im Plenum werden Vorschläge”
    - [89] 09:02 ? · not checked · “erarbeitet. Das Äquivalent in Deutschland wäre etwa der Ausschuss. Wir hatten auch”
    - [90] 09:09 ? · not checked · “einige Unterstützer. Das sind Parlamentarier, die haben unsere Anliegen”
    - [91] 09:15 ? · not checked · “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
    - [92] 09:20 ? · not checked · “allerdings zu knapp. Die Parlamentsmehrheit hat gesagt: Uns ist das”
    - [93] 09:26 ? · not checked · “egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium. Und so ist es”
    - [94] 09:35 ? · not checked · “gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage”
    - [95] 09:40 ? · not checked · “nicht zufrieden ist. Man ergreift das Referendum, und das haben wir dann auch”
    - [96] 09:45 ? · not checked · “gemacht. Die eine oder andere von euch kennen die Plattform Vikollekt. Mit Vikollekt”
    - [97] 09:50 ? · not checked · “ist elektronisch Stimmen zu sammeln respektive Unterschriften Formular zu”

## swiss-10min · categories · npu-qwen3

{
  "genre": "Politik und Sicherheit",
  "topics": [
    "E-Voting",
    "Zero Knowledge Proofs",
    "Elektronische Identität (E-ID)",
    "Sicherheit von Software",
    "Staatliche elektronische Identität"
  ],
  "public_persons": [
    "Sarah Jamie Lewis",
    "Bundeskanzlei",
    "Post",
    "Scytl",
    "Nationalrat",
    "Ständerat"
  ]
}

## ami-10min · summary · npu-qwen3

The episode begins with a kick-off meeting for a new remote control project, led by project manager Laura, who introduces the team members: David, an industrial designer; Andrew, marketing; and Craig, a user interface expert. Laura outlines the project brief: design a remote control that is original, trendy, and user-friendly, with three design stages followed by a whiteboard session. Participants share their favorite animals and personal characteristics: Andrew chooses a beagle, emphasizing affection, personality, and health; Craig selects a monkey, joking about the planet of the apes; David, allergic to animal fur, chooses a whale, noting its mild nature and appetite. Laura, initially unsure, eventually picks her own dog, which she describes as resembling a pig, and shares details about her rooster, including its affectionate nature, small size, and post-dinner tail-chasing behavior. The team then discusses project finance: the remote control is to be sold at 25 Euros with a target revenue of 50 million Euros, aiming for a cost of 12.50 Euros (50% of selling price). Andrew questions whether the selling price refers to retail or wholesale, with Laura indicating it is likely retail, as retailers may set their own prices. They also discuss international design considerations, including regional differences in keypad styles, language complexity (e.g., European languages requiring more buttons), and varying price appeal across markets.

**Statements** (status · sentence · cited passage: time, speaker, verdict, quote)

1. **supported** · The episode begins with a kick-off meeting for a new remote control project, led by project manager Laura, who introduces the team members: David, an industrial designer; Andrew, marketing; and Craig, a user interface expert.
    - [3] 00:55 Speaker B · supports 0.95 · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
2. **supported** · Laura outlines the project brief: design a remote control that is original, trendy, and user-friendly, with three design stages followed by a whiteboard session.
    - [13] 01:48 Speaker B · supports 0.95 · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
3. **unsupported** · Participants share their favorite animals and personal characteristics: Andrew chooses a beagle, emphasizing affection, personality, and health; Craig selects a monkey, joking about the planet of the apes; David, allergic to animal fur, chooses a whale, noting its mild nature and appetite.
    - [28] 03:23 Speaker D · not_addressed 0.70 · “A beagle”
    - [32] 04:14 Speaker C · not_addressed 0.70 · “Well my favourite animal would be a monkey”
    - [47] 05:18 Speaker A · not_addressed 0.80 · “Um well anyway I don't know it's just the first animal I can think off the top of my head Um Yes Big reason is 'cause I'm allergic to most animals Allergic to animal fur so um fish was a natural choice”
4. **unsupported** · Laura, initially unsure, eventually picks her own dog, which she describes as resembling a pig, and shares details about her rooster, including its affectionate nature, small size, and post-dinner tail-chasing behavior.
    - [65] 06:33 Speaker D · not_addressed 0.85 · “What kind is it”
    - [67] 06:53 Speaker B · not_addressed 0.80 · “uh and he's quite quite wee as well so you know he can doesn't take up too much space Um”
    - [70] 07:13 Speaker B · not_addressed 0.70 · “It is I think it is He only does it after he's had his dinner and um he'll just all of a sudden just get up and start chasing his tail 'round the living room”
5. **supported** · The team then discusses project finance: the remote control is to be sold at 25 Euros with a target revenue of 50 million Euros, aiming for a cost of 12.50 Euros (50% of selling price).
    - [80] 07:52 Speaker B · supports 0.95 · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
6. **unsupported** · Andrew questions whether the selling price refers to retail or wholesale, with Laura indicating it is likely retail, as retailers may set their own prices.
    - [89] 08:39 Speaker B · not_addressed 0.70 · “I imagine it probably is our sale actually because it's probably up to the”
7. **unsupported** · They also discuss international design considerations, including regional differences in keypad styles, language complexity (e.g., European languages requiring more buttons), and varying price appeal across markets.
    - [100] 09:08 Speaker D · not_addressed 0.70 · “Well right away I'm wondering if there's um th th uh like with D_V_D_ players if there are zones Um f frequencies or something um as well as uh characters um different uh keypad styles and s symbols”
    - [102] 09:24 Speaker B · not_addressed 0.70 · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
    - [108] 09:40 Speaker B · not_addressed 0.70 · “Yeah yeah Okay”
    - [111] 09:42 Speaker D · not checked · “Yeah And then a and then al the other thing international is on top of the price I'm thinking”

## ami-10min · categories · npu-qwen3

{
  "genre": "Technology",
  "topics": [
    "Remote control design",
    "User interface",
    "International market adaptation",
    "Product pricing"
  ],
  "public_persons": []
}
