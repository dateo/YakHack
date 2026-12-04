# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 93% de function words | 25 s | 1 | 1989 / 16384 | 245 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'politics', 3 topics, 2 persons | 6 s | 1 | 1959 / 16384 | 16 words |  |
| npu-gemma3 | swiss-full | summary | 96% de function words | 81 s | 3 | 8938 / 16384 | 236 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 2 persons | 294 s | 3 | 8416 / 16384 | 18 words |  |
| npu-gemma3 | ami-10min | summary | 98% en function words | 17 s | 1 | 1619 / 16384 | 205 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Team Meeting', 3 topics, 4 persons | 5 s | 1 | 1591 / 16384 | 17 words |  |
| npu-qwen3 | swiss-10min | summary | 91% de function words | 25 s | 1 | 2258 / 16384 | 199 words |  |
| npu-qwen3 | swiss-10min | categories | ok: genre 'Technologie und Politik', 5 topics, 6 persons | 9 s | 1 | 2177 / 16384 | 35 words |  |
| npu-qwen3 | swiss-full | summary | 97% de function words | 63 s | 3 | 10395 / 16384 | 144 words |  |
| npu-qwen3 | swiss-full | categories | ok: genre 'Netzpolitik', 5 topics, 2 persons | 45 s | 3 | 9782 / 16384 | 42 words |  |
| npu-qwen3 | ami-10min | summary | 100% en function words | 16 s | 1 | 1612 / 16384 | 183 words |  |
| npu-qwen3 | ami-10min | categories | ok: genre 'Technology', 4 topics, 0 persons | 6 s | 1 | 1535 / 16384 | 19 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1; `npu-qwen3` = qwen3-it:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ beleuchtet die komplizierte Situation rund um E-Voting und E-IDs in der Schweiz. Im Zentrum steht die Auseinandersetzung zwischen staatlichen Akteuren, privaten Unternehmen und Bürgerinnen und Bürgern hinsichtlich der digitalen Identitätslösung.

Ein zentrales Thema ist das fehlaufende E-Voting-System, dessen Code gravierende Sicherheitslücken aufwies – Lücken, die erst durch einen Leak entdeckt wurden. Die Zero Knowledge Proofs im System wiesen alle Fehler auf und brachen das Rückgrat der Lösung. Trotzdem wurde das Problem kurzfristig behoben und als weniger kritisch dargestellt, was jedoch die grundsätzlichen Bedenken hinsichtlich des Systems nicht beseitigt hat.

Parallel dazu wird die Einführung einer staatlichen E-ID diskutiert, von Bund und privaten Anbietern (Post, SBB, Swisscom) angestrebt. Die Bürgerinnen und Bürger zeigen deutliche Vorbehalte gegen private Anbieter und wünschen sich stattdessen eine staatlich kontrollierte Identitätslösung. Eine repräsentative Umfrage bestätigte dies mit überwältigender Mehrheit.

Die Episode schildert den politischen Kampf um die E-ID, in dem es zu knapp an der Unterstützung kam und schließlich ein Referendum initiiert wurde, um das Gesetz abzulehnen. Dabei wird die Rolle von IT-Experten und Aktivisten hervorgehoben, die durch ihre Expertise und ihren politischen Einsatz versuchen, staatliche Interessen zu vertreten – oft mit Hilfe eines "Anzugs" und einem Hoodie. Die Folge der Parlamentsmehrheitsentscheidung ist ein vorübergehender Stopp des E-Voting, während das Referendum die Einführung einer privaten Lösung durch das Konsortium Group verhindert hat. Das Moratorium für E-Voting wird angestrebt, um den Stand der Technik neu zu bewerten und eine sichere digitale Identitätslösung zu finden.

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "digital identity", "security"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```

## swiss-full · summary · npu-gemma3

In der Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ diskutieren Kire, Packi und Erik Schönenberger die aktuelle Situation rund um E-Voting und E-ID in der Schweiz. Zunächst analysieren sie den Fall des von der Schweizer Post eingesetzten E-Voting-Systems basierend auf Scytl, das aufgrund von Sicherheitsbedenken und vermeintlichen Kostenkürzungen nicht mehr durchgeführt wird. Packi kritisiert die mangelnde Transparenz bei den Tests und die schnelle Reaktion der Post, welche nach Aufforderung aktiv Suchanweisungen gab und diese sofort zurückzog. Das System wies bereits zu Testzeiten Fehler auf.

Weiterhin diskutieren sie das Thema E-ID und argumentieren, dass Wirtschaftslobbyisten von Unternehmen wie Google und Facebook eine massive Einflussnahme ausüben, um die Einführung einer staatlich verwalteten E-ID in der Schweiz zu verhindern. Als Gegenmaßnahme planen die Gesprächspartner ein Informationsengagement und Bürgerbewegungen, mit dem Ziel, ein Referendum im Januar zu initiieren und über 70'000 Unterschriften zu sammeln.

Im zweiten Teil der Episode konzentrieren sich die Sprecher auf Strategien zur Gewinnung eines breiteren Publikums für das Thema digitale Identifikation. Sie plädieren für einen dezentralen Ansatz, ähnlich dem deutschen Modell mit beglaubigten Identifikationsmerkmalen und qualifizierten Zertifikaten, um eine zentrale Infrastruktur zu vermeiden und unabhängige Identity Provider zu ermöglichen. Kritiker, vor allem Seniorenverbände, sehen die Digitalisierung generell skeptisch. Abschließend wird darauf hingewiesen, dass das Narrativ für ein jüngeres Publikum so gestaltet werden muss, dass die E-ID nicht als staatliche Kontrolle wahrgenommen wird, sondern vielmehr als eine Möglichkeit zur Vereinfachung und Erhöhung der Sicherheit bei alltäglichen Online-Aktivitäten.

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Elektronische Identität", "Digitalisierung", "Lobbying", "Dezentrale Identifikatoren"],
  "public_persons": ["Ruedi Noser", "Erik Schönenberger"]
}
```

## ami-10min · summary · npu-gemma3

Here’s a concise and well-informed summary of the podcast episode:

The AMI Meeting Corpus installment ES2002a is a project kick-off meeting focused on designing a new remote control. The participants, Laura (Project Manager), David (Industrial Designer), Andrew (Marketing), and Craig (User Interface Expert), establish the initial brief emphasizing originality, trendiness, and user-friendliness for the product.

The meeting proceeds with individual warm-up exercises – drawing favorite animals and summarizing their characteristics – revealing personal preferences and quirky details about each participant's chosen animal. These segments highlight humorous anecdotes about dogs, monkeys, fish, whales and a particularly amusing rooster with a habit of chasing its tail after dinner. 

Subsequent to the informal introductions, the team pivots to discuss project financials. They outline a target selling price of €25, aiming for €50 million in revenue while keeping production costs below €12.50. The conversation then delves into potential regional variations regarding design elements – specifically keypad styles and symbols – considering international sales and differing market demands. The discussion touches upon the possibility of utilizing different frequencies or characters depending on geographical zones, echoing experiences with DVD players. Ultimately, the episode concludes with a consideration of how these logistical factors might influence the remote control’s overall design and features.

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Team Meeting",
  "topics": ["Design", "Marketing", "User Interface"],
  "public_persons": ["Laura", "David", "Andrew", "Craig"]
}
```

## swiss-10min · summary · npu-qwen3

Die Episode behandelt politische und technische Aspekte des E-Votings in der Schweiz. Es wird berichtet, dass ein Sicherheitsleak eines E-Voting-Systems publik wurde, was zu einem intensiven Forschungsaufwand führte. Insbesondere die Open Privacy Research Society und Sarah Jamie Lewis identifizierten gravierende Fehler in der Implementierung der Zero Knowledge Proofs – dem Kernkonzept zur Sicherheit des Abstimmungsprozesses. Die Experten stellten fest, dass das System grundlegend fehlerbehaftet sei und sagten: „Burn it with fire“. Nach einer schnellen Fehlerbehebung wird betont, dass Softwarefehler oft neue Mängel hervorruufen. Das System war so live gegangen, dass es erheblichen Druck auf staatliche Akteure ausüben konnte. Als Folge des Leaks beschloss der Nationalrat, das E-Voting abzubrechen, während der Ständerat dies ablehnen wird. Ein Moratorium wird als notwendig angesehen, um zukünftige Lösungen zu evaluieren. Das Thema der E-ID wird weitergeführt: der Bund plant eine elektronische Identität, um politische Teilhabe zu ermöglichen, nicht als Login für kommerzielle Dienstleistungen. Die öffentliche Umfrage zeigte, dass 87 Prozent der Befragten eine staatliche E-ID wünschen. Trotz Unterstützung durch einige Parlamentarier wurde der Vorschlag für eine private E-ID durch ein Konsortium (Post, SBB, Swisscom, Banken, Versicherungen) abgestimmt. Als letzte Maßnahme wurde ein Referendum organisiert. Die Plattform Vikollekt wird genannt als Tool für elektronische Unterschriften.

## swiss-10min · categories · npu-qwen3

{
  "genre": "Technologie und Politik",
  "topics": [
    "E-Voting",
    "Zero Knowledge Proofs",
    "Elektronische Identität (E-ID)",
    "Sicherheit in digitalen Systemen",
    "Public Better Collect Umfrage"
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

## swiss-full · summary · npu-qwen3

Die Podcast-Episode behandelt Netzpolitikthemen in der Schweiz, mit Schwerpunkt auf E-Voting, E-ID, Netzsperren und Netzneutralität. Kire, Ganti und Packi vertraten die Position der Digitalen Gesellschaft, die für eine staatliche E-ID eintritt, da 87 Prozent der Befragten eine staatliche Identität wünschen. Ein von Scytl bereitgestelltes E-Voting-System zeigte gravierende Sicherheitslücken, wodurch ein Moratorium gefordert wurde. Ein Gesetzesentwurf für Netzneutralität verankerte Ausnahmen für Spezialdienste des Anbieters. Die Wirtschaftslobby wird als starker Einflussfaktor beschrieben. Im Fokus der E-ID-Politik steht die Aussage, dass die E-ID kein zentrales Login-System wie Google oder Facebook sein soll, sondern als Ausweispflicht-Tool für Dienste wie Banken oder staatliche Online-Dienste fungieren soll. Der Staat solle kein zentrales Identitätsmanagement betreiben. Statt dessen werden beglaubigte Identifikationsmerkmale auf Smartcards – beispielsweise auf Ausweisdokumente – aufgebaut. Dies ermöglicht eine dezentrale, sichere Identifikation ohne neue zentrale Datenbanken. Die Initiative wird von progressiven Gruppen und dem Verband für Senioren kritisch gesehen.

## swiss-full · categories · npu-qwen3

{
  "genre": "Netzpolitik",
  "topics": [
    "Netzneutralität und Ausnahmen für Spezialdienste",
    "Datensicherheit und -verwaltung in der Schweiz",
    "Urheberrecht und Leistungsschutzrecht",
    "E-Voting und Sicherheitsprobleme bei Scytl-Systemen",
    "Dezentralisierte Identität und deren Integration in bestehende Ausweisdokumente"
  ],
  "public_persons": [
    "Ruedi Noser",
    "Sarah Jamie Lewis"
  ]
}

## ami-10min · summary · npu-qwen3

The episode begins with a kick-off meeting for a new remote control project, led by project manager Laura. The team members introduce themselves: industrial designer David, marketing representative Andrew, and user interface expert Craig. The project brief emphasizes designing an original, trendy, and user-friendly remote control. A structured three-stage process is outlined, including individual work and group meetings.

As part of the team-building exercise, participants draw their favorite animal and describe its key characteristics. David chooses a beagle, highlighting its affectionate nature, personality, and robust health. Andrew selects a monkey, noting its small size and cuteness. Craig, allergic to animal fur, chooses a whale, appreciating its harmless and mild nature. Craig’s dog is described as friendly and affectionate, with a tail-wagging habit after meals.

The team then discusses project finances: the remote control is targeted for sale at 25 euros, aiming for a 50 million euro revenue. The production cost is set at 12.50 euros, representing 50% of the selling price. A key discussion arises regarding international market considerations, including regional language differences and keypad design adaptations, which may influence functionality and usability.

## ami-10min · categories · npu-qwen3

{
  "genre": "Technology",
  "topics": [
    "Remote control design",
    "User interface",
    "International market considerations",
    "Product pricing"
  ],
  "public_persons": []
}
