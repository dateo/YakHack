# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 93% de function words; statements contradicted 1, supported 9, unsupported 1 | 51 s | 12 | 2656 / 16384 | 241 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'politics', 4 topics, 1 persons | 5 s | 1 | 1959 / 16384 | 15 words |  |
| npu-gemma3 | ami-10min | summary | 98% en function words; statements supported 11, unsupported 3 | 52 s | 15 | 2614 / 16384 | 247 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'meeting', 3 topics, 3 persons | 5 s | 1 | 1591 / 16384 | 15 words |  |
| npu-qwen3 | swiss-10min | summary | 93% de function words; statements contradicted 6, supported 5, unsupported 2 | 56 s | 14 | 2927 / 16384 | 201 words |  |
| npu-qwen3 | swiss-10min | categories | ok: genre 'Politik und Technologie', 5 topics, 6 persons | 9 s | 1 | 2177 / 16384 | 31 words |  |
| npu-qwen3 | ami-10min | summary | 100% en function words; statements contradicted 8, supported 6, unsupported 1 | 59 s | 16 | 2620 / 16384 | 308 words |  |
| npu-qwen3 | ami-10min | categories | ok: genre 'Technology', 5 topics, 0 persons | 5 s | 1 | 1535 / 16384 | 21 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1; `npu-qwen3` = qwen3-it:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress beleuchtet die Probleme und Herausforderungen bei der Einführung einer staatlichen elektronischen Identität (E-ID) in der Schweiz. Im Zentrum steht das Scheitern des Swiss ID Projekts und die aktuelle Debatte um eine private Lösung mit dem Konsortium aus Post, SBB, Swisscom und Versicherungen. Die Episode beginnt mit der Enthüllung von Sicherheitslücken in einem E-Voting-System, das durch ein Leak entstanden ist und dessen Code wegen Copyright-Verstößen nicht weiterverteilt werden darf. Das System selbst wies gravierende Fehler in der Implementierung der Zero Knowledge Proofs auf, die die Sicherheit und Zuverlässigkeit gefährden würden. Ein Experte aus der Open Privacy Research Society kritisiert das System als fehlerhaft und schlägt dessen Vernichtung vor.

Die Diskussion erweitert sich dann zum Thema E-Voting generell, wobei es um den notwendigen Schutz der Demokratie bei Wahlen geht. Die Sprecher betonen die Bedeutung einer staatlichen E-ID gegenüber privaten Anbietern und weisen auf eine hohe Zustimmung in der Bevölkerung für eine staatliche Lösung hin, während ein großer Teil der Bevölkerung private Lösungen bevorzugt.  Die Unterstützung für diese Position ist allerdings zu schwach, um im Parlament durchzukommen. Die Sprecher beschreiben den politischen Prozess als frustrierend und bemängeln die mangelnde Berücksichtigung ihrer Anliegen in der Parlamentsarbeit. Um ihre Interessen durchzusetzen, griffen sie auf eine kleine Gruppe von Unterstützern im Parlament zurück und nutzten das Referendum als letzten Ausweg.  Das Thema wird abschließend mit der Sammlung elektronischer Unterschriften über die Plattform Vikollekt verbunden.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **unsupported** 0.50 · Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ aus dem Chaos Communication Congress beleuchtet die Probleme und Herausforderungen bei der Einführung einer staatlichen elektronischen Identität (E-ID) in der Schweiz.
    - [3] 00:17 ? · “ist, kann man es ja nicht mehr leaken. Das war zum Zeitpunkt, als dieser Tweet”
    - [4] 00:21 ? · “geschrieben wurde, natürlich klar, weil da war's ja wirklich public. Aber vorher kam”
2. **supported** 0.95 · Im Zentrum steht das Scheitern des Swiss ID Projekts und die aktuelle Debatte um eine private Lösung mit dem Konsortium aus Post, SBB, Swisscom und Versicherungen.
    - [67] 06:32 ? · “Französisch. Dieses Projekt ist gescheitert. Die Neuauflage ist von einem”
    - [68] 06:41 ? · “Konsortium Group, zu der gehören die Post, die SBB, die Swisscom. Banken und”
    - [69] 06:49 ? · “Versicherungen und die sollen jetzt also für uns diese staatshoheitliche Aufgabe übernehmen,”
3. **supported** 0.90 · Die Episode beginnt mit der Enthüllung von Sicherheitslücken in einem E-Voting-System, das durch ein Leak entstanden ist und dessen Code wegen Copyright-Verstößen nicht weiterverteilt werden darf.
    - [10] 01:01 ? · “stellvertretend dafür Sarah Jamie Lewis, die Direktorin, die sich da in diesen Code”
    - [11] 01:05 ? · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
    - [1] 00:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
    - [2] 00:13 ? · “liest jetzt neu dieses Twitter auch und hat gesagt: Ja, wenn's ja schon publik”
    - [5] 00:26 ? · “man ja nur über das NDA zu den Code. Und es verletzt übrigens Copyright, wenn ihr”
    - [6] 00:33 ? · “unserem Code weiterverteilt. Da sah dann auch GitHub so, sie mussten dann die Klone”
4. **supported** 0.90 · Das System selbst wies gravierende Fehler in der Implementierung der Zero Knowledge Proofs auf, die die Sicherheit und Zuverlässigkeit gefährden würden.
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
    - [13] 01:15 ? · “einzelne. "Every single one." Damit war das Rückgrat der ganzen Lösung gebrochen.”
    - [14] 01:23 ? · “Denn die Zero Knowledge Proofs, die versichern, dass jemand nur einmal”
5. **supported** 0.90 · Ein Experte aus der Open Privacy Research Society kritisiert das System als fehlerhaft und schlägt dessen Vernichtung vor.
    - [16] 01:32 ? · “richtig zusammengezählt wurde. Ihr Fazit war dann schlussendlich: "Burn it with”
6. **supported** 0.90 · Die Diskussion erweitert sich dann zum Thema E-Voting generell, wobei es um den notwendigen Schutz der Demokratie bei Wahlen geht.
    - [28] 02:36 ? · “System so live gegangen wäre, hätte mir nicht massiven Druck auf die”
    - [29] 02:40 ? · “Bundeskanzlei, auf die Post, auf Scytl und auf alle anderen Akteure, auf die”
7. **supported** 0.90 · Die Sprecher betonen die Bedeutung einer staatlichen E-ID gegenüber privaten Anbietern und weisen auf eine hohe Zustimmung in der Bevölkerung für eine staatliche Lösung hin, während ein großer Teil der Bevölkerung private Lösungen bevorzugt.
    - [75] 07:31 ? · “Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.”
    - [76] 07:38 ? · “Allerdings eine weitere Frage dieser Umfrage: Ist die E-ID ein Bedürfnis? Hier”
    - [74] 07:25 ? · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
8. **contradicted** 0.85 · Die Unterstützung für diese Position ist allerdings zu schwach, um im Parlament durchzukommen.
    - [89] 09:02 ? · “erarbeitet. Das Äquivalent in Deutschland wäre etwa der Ausschuss. Wir hatten auch”
    - [90] 09:09 ? · “einige Unterstützer. Das sind Parlamentarier, die haben unsere Anliegen”
9. **supported** 0.85 · Die Sprecher beschreiben den politischen Prozess als frustrierend und bemängeln die mangelnde Berücksichtigung ihrer Anliegen in der Parlamentsarbeit.
    - [87] 08:50 ? · “Parlamentsausschuss in Deutschland. Geschäfte werden, bevor sie im Plenum”
    - [88] 08:54 ? · “beraten werden, in einer kleineren Gruppe vorbesprochen. Im Plenum werden Vorschläge”
10. **supported** 0.90 · Um ihre Interessen durchzusetzen, griffen sie auf eine kleine Gruppe von Unterstützern im Parlament zurück und nutzten das Referendum als letzten Ausweg.
    - [91] 09:15 ? · “nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war”
    - [36] 03:19 ? · “Kammer, der Ständerat, wird diese Motion dann sicher ablehnen. Und darum ist es”
    - [37] 03:25 ? · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
11. **supported** 0.90 · Das Thema wird abschließend mit der Sammlung elektronischer Unterschriften über die Plattform Vikollekt verbunden.
    - [96] 09:45 ? · “gemacht. Die eine oder andere von euch kennen die Plattform Vikollekt. Mit Vikollekt”
    - [97] 09:50 ? · “ist elektronisch Stimmen zu sammeln respektive Unterschriften Formular zu”

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "e-id", "cybersecurity", "digitalization"],
  "public_persons": ["Sarah Jamie Lewis"]
}
```

## ami-10min · summary · npu-gemma3

This podcast episode, titled “ES2002a: remote control design kick-off,” centers on a project team’s initial brainstorming session for designing a new remote control. Laura, the project manager, initiated the meeting to introduce the team members – David (an industrial designer), Andrew (marketing), and Craig (User Interface expert). The core brief involves creating an original and user-friendly remote control design intended for international sales with a target profit of fifty million Euros.

The meeting began with a low-pressure icebreaker: each participant drew their favorite animal and described its key characteristics. David chose a beagle, emphasizing its affectionate nature and robust health. Craig opted for a monkey due to its small size and potential role in an imagined post-apocalyptic scenario. Laura herself selected her own dog, highlighting its friendliness and diminutive size. The animal drawing exercise quickly devolved into playful critiques and humorous observations about the sketches.

As the session progressed, a discussion about international design considerations emerged. David raised concerns regarding regional variations in keypad layouts and character sets for different languages. He suggested potential differences in frequencies and symbols to accommodate diverse markets. The team briefly touched on the cost of production – twelve fifty Euros – versus retail price, contemplating how this might impact sales internationally. They considered that retailers could set their own prices for the product, potentially influencing market appeal across regions. The meeting concluded with a realization of the scope and potential complexities involved in designing a truly globally relevant remote control device.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **supported** 0.90 · This podcast episode, titled “ES2002a: remote control design kick-off,” centers on a project team’s initial brainstorming session for designing a new remote control.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
2. **supported** 0.95 · Laura, the project manager, initiated the meeting to introduce the team members – David (an industrial designer), Andrew (marketing), and Craig (User Interface expert).
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
    - [6] 01:17 Speaker A · “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] 01:21 Speaker D · “And I'm Andrew and I'm uh our marketing”
3. **supported** 0.90 · The core brief involves creating an original and user-friendly remote control design intended for international sales with a target profit of fifty million Euros.
    - [79] 07:45 Speaker B · “Okay uh we now need to discuss the project finance Um”
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
    - [81] 08:08 Speaker D · “'Kay”
4. **supported** 0.90 · The meeting began with a low-pressure icebreaker: each participant drew their favorite animal and described its key characteristics.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
    - [20] 02:21 Speaker D · “Yeah”
    - [21] 02:46 Speaker D · “I will go That's fine”
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
5. **supported** 0.90 · David chose a beagle, emphasizing its affectionate nature and robust health.
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
6. **supported** 0.90 · Craig opted for a monkey due to its small size and potential role in an imagined post-apocalyptic scenario.
    - [32] 04:14 Speaker C · “Well my favourite animal would be a monkey”
    - [33] 04:27 Speaker C · “Then they're small cute and furry and uh when planet of the apes becomes real I'm gonna be up there with them”
7. **unsupported** 0.60 · Laura herself selected her own dog, highlighting its friendliness and diminutive size.
    - [56] 05:54 Speaker B · “I was gonna choose a dog as well But I'll just draw a different kind of dog M my favourite animal is my own dog at home Um”
    - [57] 05:59 Speaker D · “Yep”
    - [58] 06:06 Speaker B · “That doesn't really look like him actually”
    - [59] 06:12 Speaker B · “He looks more like a pig actually”
    - [60] 06:15 Speaker B · “Ah well”
8. **supported** 0.75 · The animal drawing exercise quickly devolved into playful critiques and humorous observations about the sketches.
    - [54] 05:49 Speaker D · “Superb sketch by the way”
    - [61] 06:18 Speaker D · “I see a dog in there Yep”
    - [65] 06:33 Speaker D · “What kind is it”
9. **unsupported** 0.50 · As the session progressed, a discussion about international design considerations emerged.
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
    - [102] 09:24 Speaker B · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
10. **supported** 0.85 · David raised concerns regarding regional variations in keypad layouts and character sets for different languages.
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
11. **unsupported** 0.50 · He suggested potential differences in frequencies and symbols to accommodate diverse markets.
    - [103] 09:24 Speaker A · “Hmm”
12. **supported** 0.90 · The team briefly touched on the cost of production – twelve fifty Euros – versus retail price, contemplating how this might impact sales internationally.
    - [82] 08:16 Speaker D · “Um can we just go over that again”
    - [83] 08:17 Speaker B · “Sure”
    - [84] 08:19 Speaker D · “Uh so bas at twel Alright yeah Okay”
    - [85] 08:25 Speaker D · “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”
    - [86] 08:28 Speaker B · “All together”
13. **supported** 0.90 · They considered that retailers could set their own prices for the product, potentially influencing market appeal across regions.
    - [90] 08:44 Speaker B · “the um the retailer to uh sell it for whatever price they want Um”
14. **supported** 0.80 · The meeting concluded with a realization of the scope and potential complexities involved in designing a truly globally relevant remote control device.
    - [105] 09:28 Speaker D · “I don't know”
    - [107] 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "meeting",
  "topics": ["design", "marketing", "product development"],
  "public_persons": ["Laura", "David", "Andrew"]
}
```

## swiss-10min · summary · npu-qwen3

Ein Leak eines E-Voting-Systems, das über das NDA nur begrenzt verfügbar war, führte zu einem öffentlichen Ausbruch. Dieses System basierte auf Zero Knowledge Proofs, die allein für die Gültigkeit der Abstimmung verantwortlich waren. Dabei wurden alle Implementationsfehler identifiziert – „every single one“ – was das gesamte Rückgrat der Lösung brach. Als Fazit wurde das System mit „Burn it with fire“ abgelehnt. Die Schwachstellen wurden durch das Leak öffentlich und somit durch Druck auf die Bundeskanzlei, die Post, Scytl und Parlamentarier verursacht. Der Nationalrat entschied daraufhin, das E-Voting abzubrechen, was jedoch kein Jubelgrund ist, da der Ständerat dies ablehnen wird. Stattdessen wird eine Initiative für ein E-Voting-Moratorium geführt, um das System für n Jahre auf Eis zu legen und spätere Sicherheitsstandards neu zu evaluieren. Ein weiterer Schwerpunkt ist die E-ID: der Bund möchte eine elektronische Identität als Login für E-Commerce anbieten. Allerdings ist die E-ID kein Login, sondern dient der rechtsgültigen Durchführung von Geschäften und Unterschriftensammlungen unter Ausweispflicht. Eine Umfrage zeigte, dass 87 Prozent der Befragten eine E-ID vom Staat wünschen, nur zwei Prozent von privaten Unternehmen. 43 Prozent der Befragten sehen eine E-ID als Bedürfnis. Dieses Vertrauen liegt beim Staat, nicht bei privaten Anbietern. Aufgrund fehlender Parlamentsmehrheit wurde ein Referendum angestoßen.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **unsupported** 0.70 · Ein Leak eines E-Voting-Systems, das über das NDA nur begrenzt verfügbar war, führte zu einem öffentlichen Ausbruch.
    - [1] 00:06 ? · “wurden da Klone irgendwie verteilt. Oder geleakt, wie man so schön sagt. Die Post”
2. **contradicted** 0.90 · Dieses System basierte auf Zero Knowledge Proofs, die allein für die Gültigkeit der Abstimmung verantwortlich waren.
    - [11] 01:05 ? · “rein gewühlt hatte. Und sie fand heraus, dass die Implementation der Grundkonzept”
3. **supported** 0.95 · Dabei wurden alle Implementationsfehler identifiziert – „every single one“ – was das gesamte Rückgrat der Lösung brach.
    - [12] 01:10 ? · “dieses E-Votings, die Zero Knowledge Proofs, die hatten alle Fehler drin, jeder”
    - [13] 01:15 ? · “einzelne. "Every single one." Damit war das Rückgrat der ganzen Lösung gebrochen.”
4. **contradicted** 0.95 · Als Fazit wurde das System mit „Burn it with fire“ abgelehnt.
    - [16] 01:32 ? · “richtig zusammengezählt wurde. Ihr Fazit war dann schlussendlich: "Burn it with”
5. **contradicted** 0.90 · Die Schwachstellen wurden durch das Leak öffentlich und somit durch Druck auf die Bundeskanzlei, die Post, Scytl und Parlamentarier verursacht.
    - [29] 02:40 ? · “Bundeskanzlei, auf die Post, auf Scytl und auf alle anderen Akteure, auf die”
    - [30] 02:45 ? · “Parlamentarier, mit denen wir wöchentlich geredet haben... Das System wäre so live”
6. **contradicted** 0.95 · Der Nationalrat entschied daraufhin, das E-Voting abzubrechen, was jedoch kein Jubelgrund ist, da der Ständerat dies ablehnen wird.
    - [33] 02:59 ? · “dieses Bild habe ich dann auch noch gedacht, als der Nationalrat - das heisst”
    - [34] 03:02 ? · “die große Kammer unseres nationalen Parlaments - beschlossen hatte, das”
7. **supported** 0.98 · Stattdessen wird eine Initiative für ein E-Voting-Moratorium geführt, um das System für n Jahre auf Eis zu legen und spätere Sicherheitsstandards neu zu evaluieren.
    - [37] 03:25 ? · “auch extrem wichtig, dass ihr die Initiative für das E-Voting-Moratorium,”
    - [38] 03:32 ? · “bei der wir eigentlich wollen, dass das E-Voting für die nächsten n Jahre auf Eis”
    - [39] 03:38 ? · “gelegt wird und dann der Stand der Technik nochmals angeschaut wird, um zu schauen:”
    - [40] 03:43 ? · “Gibt es jetzt etwas, wo man ein sicheres E-Voting System machen kann, damit das”
8. **contradicted** 0.90 · Ein weiterer Schwerpunkt ist die E-ID: der Bund möchte eine elektronische Identität als Login für E-Commerce anbieten.
    - [47] 04:26 ? · “noch ein Kampf. Die Problematik liegt dabei, dass... Der Bund möchte gerne eine”
    - [50] 04:50 ? · “gibt es die Ansicht, es sei ein Login. Man könne damit E-Commerce betreiben. Das ist”
9. **supported** 1.00 · Allerdings ist die E-ID kein Login, sondern dient der rechtsgültigen Durchführung von Geschäften und Unterschriftensammlungen unter Ausweispflicht.
    - [52] 05:04 ? · “kein Login, sondern es geht darum, dass man gewisse Geschäfte mit einer”
    - [53] 05:10 ? · “Ausweispflicht tätigen kann, zum Beispiel rechtsgültige Verträge abschließen oder”
10. **supported** 0.95 · Eine Umfrage zeigte, dass 87 Prozent der Befragten eine E-ID vom Staat wünschen, nur zwei Prozent von privaten Unternehmen.
    - [74] 07:25 ? · “blaue Balken ist relativ groß. Und wenn wir auflösen, sehen wir 87 Prozent der”
11. **contradicted** 0.95 · 43 Prozent der Befragten sehen eine E-ID als Bedürfnis.
    - [77] 07:46 ? · “sagten 43 Prozent der Befragten: Ja, wir möchten in den nächsten drei Jahren gerne”
12. **supported** 1.00 · Dieses Vertrauen liegt beim Staat, nicht bei privaten Anbietern.
    - [80] 08:04 ? · “und vertrauenswürdig, und das Verdikt der Bürger ist klar. Das Vertrauen liegt bei der”
    - [81] 08:11 ? · “elektronischen Identität beim Staat und nicht bei Konzernen und Großfirmen. Immer”
13. **unsupported** 0.70 · Aufgrund fehlender Parlamentsmehrheit wurde ein Referendum angestoßen.
    - [94] 09:35 ? · “gekommen, wie es kommen muss, wenn man in der Schweiz mit einer politischen Vorlage”
    - [95] 09:40 ? · “nicht zufrieden ist. Man ergreift das Referendum, und das haben wir dann auch”

## swiss-10min · categories · npu-qwen3

{
  "genre": "Politik und Technologie",
  "topics": [
    "E-Voting",
    "Zero Knowledge Proofs",
    "Elektronische Identität (E-ID)",
    "Digitale Sicherheit",
    "Staatliche Vertrauenswürdigkeit"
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

The episode begins with a kick-off meeting for a new remote control design project, led by project manager Laura. She introduces the team members: David, an industrial designer, Andrew, marketing, and Craig, a user interface expert. Laura outlines the project brief: to design a remote control that is original, trendy, and user-friendly. The team is divided into three design stages, with individual work followed by meetings.  

As part of team bonding, each member draws their favorite animal and shares key characteristics. Andrew selects a beagle, emphasizing its affectionate nature, lively personality, and robust health, noting it is a blue beagle from his family. Craig chooses a monkey, praising its small size, cuteness, and fur, with a playful reference to the movie "Planet of the Apes". David, who is allergic to animal fur, chooses a whale, citing its harmless nature, mildness, and tendency to consume everything in sight.  

Laura, unsure of her choice, eventually selects her own dog at home, though the sketch resembles a pig. Andrew then shares a detailed description of a rooster, noting its friendly and cheery demeanor, affectionate nature, small size, and habit of chasing its tail after dinner.  

The team discusses project finance: the remote control will be sold internationally at 25 Euros, targeting 50 million Euro in revenue, with a maximum production cost of 12.50 Euros (50% of the selling price). Andrew questions whether the selling price is wholesale or retail, with Laura indicating it is likely retail, as retailers may set their own prices.  

Andrew raises concerns about regional differences in design, particularly for keypad styles, character sets, and language complexity, noting that European languages may require more buttons due to increased character complexity. He also suggests that pricing may vary by region to appeal to different markets.  

This concludes the episode with a focus on design constraints and international market considerations.

**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)

1. **contradicted** 0.90 · The episode begins with a kick-off meeting for a new remote control design project, led by project manager Laura.
    - [3] 00:55 Speaker B · “Um well this is the kick-off meeting for our our project Um and um this is just what we're gonna be doing over the next twenty five minutes Um so first of all just to kind of make sure that we all know each other I'm …”
2. **contradicted** 0.95 · She introduces the team members: David, an industrial designer, Andrew, marketing, and Craig, a user interface expert.
    - [6] 01:17 Speaker A · “Hi I'm David and I'm supposed to be an industrial designer”
    - [8] 01:21 Speaker D · “And I'm Andrew and I'm uh our marketing”
    - [9] 01:25 Speaker C · “Um I'm Craig and I'm User Interface”
3. **contradicted** 0.95 · Laura outlines the project brief: to design a remote control that is original, trendy, and user-friendly.
    - [13] 01:48 Speaker B · “Um yeah so des uh design a new remote control Um as you can see it's supposed to be original trendy and user friendly Um so that's kind of our our brief as it were Um and so there are three different stages to the des…”
4. **supported** 0.95 · The team is divided into three design stages, with individual work followed by meetings.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
5. **contradicted** 0.80 · As part of team bonding, each member draws their favorite animal and shares key characteristics.
    - [18] 02:19 Speaker B · “Is that what everybody got Okay Um So we're gonna have like individual work and then a meeting about it And repeat that process three times Um and at this point we get try out the whiteboard over there Um So uh you ge…”
6. **contradicted** 0.95 · Andrew selects a beagle, emphasizing its affectionate nature, lively personality, and robust health, noting it is a blue beagle from his family.
    - [28] 03:23 Speaker D · “A beagle”
    - [29] 03:31 Speaker D · “Um charac favourite characteristics of it Is that right Uh right well basically um high priority for any animal for me is that they be willing to take a lot of physical affection from their family And yeah that they h…”
    - [30] 03:35 Speaker B · “Yeah Yeah”
7. **supported** 0.95 · Craig chooses a monkey, praising its small size, cuteness, and fur, with a playful reference to the movie "Planet of the Apes".
    - [32] 04:14 Speaker C · “Well my favourite animal would be a monkey”
    - [33] 04:27 Speaker C · “Then they're small cute and furry and uh when planet of the apes becomes real I'm gonna be up there with them”
8. **supported** 0.95 · David, who is allergic to animal fur, chooses a whale, citing its harmless nature, mildness, and tendency to consume everything in sight.
    - [47] 05:18 Speaker A · “Um well anyway I don't know it's just the first animal I can think off the top of my head Um Yes Big reason is 'cause I'm allergic to most animals Allergic to animal fur so um fish was a natural choice”
    - [48] 05:27 Speaker B · “Ah”
    - [49] 05:31 Speaker A · “Um yeah and I kind of like whales They come in and go eat everything in sight”
    - [50] 05:37 Speaker D · “Alright”
9. **contradicted** 0.95 · Laura, unsure of her choice, eventually selects her own dog at home, though the sketch resembles a pig.
    - [56] 05:54 Speaker B · “I was gonna choose a dog as well But I'll just draw a different kind of dog M my favourite animal is my own dog at home Um”
    - [57] 05:59 Speaker D · “Yep”
    - [58] 06:06 Speaker B · “That doesn't really look like him actually”
10. **contradicted** 0.95 · Andrew then shares a detailed description of a rooster, noting its friendly and cheery demeanor, affectionate nature, small size, and habit of chasing its tail after dinner.
    - [65] 06:33 Speaker D · “What kind is it”
    - [66] 06:34 Speaker B · “Um he's a mixture of uh various things Um and what do I like about him um That's just to suggest that his tail wags Um he's very friendly and cheery and always pleased to see you and very kind of affectionate and um”
    - [67] 06:53 Speaker B · “uh and he's quite quite wee as well so you know he can doesn't take up too much space Um”
    - [68] 07:05 Speaker B · “and uh And he does a funny thing where he chases his tail as well which is quite amusing so”
    - [69] 07:11 Speaker D · “Is he aware that th it's his own cha tail he's chasing”
    - [70] 07:13 Speaker B · “It is I think it is He only does it after he's had his dinner and um he'll just all of a sudden just get up and start chasing his tail 'round the living room”
11. **supported** 1.00 · The team discusses project finance: the remote control will be sold internationally at 25 Euros, targeting 50 million Euro in revenue, with a maximum production cost of 12.50 Euros (50% of the selling price).
    - [80] 07:52 Speaker B · “so according to the brief um we're gonna be selling this remote control for twenty five Euro um and we're aiming to make fifty million Euro Um so we're gonna be selling this on an international scale And uh we don't w…”
    - [81] 08:08 Speaker D · “'Kay”
    - [82] 08:16 Speaker D · “Um can we just go over that again”
    - [83] 08:17 Speaker B · “Sure”
    - [84] 08:19 Speaker D · “Uh so bas at twel Alright yeah Okay”
    - [85] 08:25 Speaker D · “So cost like production cost is twelve fifty but selling price is is that wholesale or retail Like on the shelf”
    - [86] 08:28 Speaker B · “All together”
    - [87] 08:34 Speaker B · “Um I dunno I imagine That's a good question”
    - [88] 08:38 Speaker D · “Our sale our sale anyway Yeah okay okay”
12. **contradicted** 0.90 · Andrew questions whether the selling price is wholesale or retail, with Laura indicating it is likely retail, as retailers may set their own prices.
    - [89] 08:39 Speaker B · “I imagine it probably is our sale actually because it's probably up to the”
    - [90] 08:44 Speaker B · “the um the retailer to uh sell it for whatever price they want Um”
    - [91] 08:46 Speaker D · “Okay”
13. **supported** 0.95 · Andrew raises concerns about regional differences in design, particularly for keypad styles, character sets, and language complexity, noting that European languages may require more buttons due to increased character complexity.
    - [100] 09:08 Speaker D · “Well right away I'm wondering if there's um th th uh like with D_V_D_ players if there are zones Um f frequencies or something um as well as uh characters um different uh keypad styles and s symbols”
    - [101] 09:13 Speaker B · “Oh yeah regions and stuff yeah Yeah Okay”
    - [102] 09:24 Speaker B · “Yeah Well for a remote control do you think that will be I suppose it's depends on how complicated our remote control is”
    - [103] 09:24 Speaker A · “Hmm”
    - [104] 09:25 Speaker D · “Um”
    - [105] 09:28 Speaker D · “I don't know”
    - [106] 09:31 Speaker D · “Yeah”
    - [107] 09:31 Speaker A · “It does make sense from maybe the design point of view 'cause you have more complicated characters like European languages then you need more buttons”
    - [108] 09:40 Speaker B · “Yeah yeah Okay”
14. **supported** 0.95 · He also suggests that pricing may vary by region to appeal to different markets.
    - [111] 09:42 Speaker D · “Yeah And then a and then al the other thing international is on top of the price I'm thinking”
15. **unsupported** 0.70 · This concludes the episode with a focus on design constraints and international market considerations.
    - [112] 09:50 Speaker D · “the price might might appeal to a certain market in one region whereas in another it'll be different so”

## ami-10min · categories · npu-qwen3

{
  "genre": "Technology",
  "topics": [
    "Remote control design",
    "User interface",
    "International market design",
    "Product pricing",
    "Industrial design"
  ],
  "public_persons": []
}
