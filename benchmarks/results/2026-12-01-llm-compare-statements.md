# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 16384 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 94% de function words; statements contradicted 1, quote_failed 3, supported 5, unsupported 3 | 78 s | 23 | 2656 / 16384 | 238 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'politics', 4 topics, 2 persons | 6 s | 1 | 1959 / 16384 | 17 words |  |
| npu-gemma3 | swiss-full | summary | 88% de function words; statements supported 10, unsupported 2 | 169 s | 36 | 11039 / 16384 | 305 words |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 4 topics, 4 persons | 38 s | 3 | 8416 / 16384 | 21 words |  |
| npu-gemma3 | ami-10min | summary | 98% en function words; statements quote_failed 1, supported 11 | 87 s | 28 | 2614 / 16384 | 244 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'meeting', 3 topics, 3 persons | 5 s | 1 | 1591 / 16384 | 15 words |  |
| npu-qwen3 | swiss-10min | summary | 86% de function words; statements quote_failed 1, supported 5, uncited 2, unsupported 3 | 66 s | 21 | 2927 / 16384 | 159 words |  |
| npu-qwen3 | swiss-10min | categories | ok: genre 'Politik und Technologie', 5 topics, 6 persons | 9 s | 1 | 2177 / 16384 | 35 words |  |
| npu-qwen3 | swiss-full | summary | 95% de function words; statements supported 2, unsupported 2 | 373 s | 13 | 12380 / 16384 | 73 words |  |
| npu-qwen3 | swiss-full | categories | ok: genre 'Netzpolitik', 5 topics, 2 persons | 43 s | 3 | 9782 / 16384 | 33 words |  |
| npu-qwen3 | ami-10min | summary | 100% en function words; statements contradicted 1, supported 6, unsupported 1 | 59 s | 20 | 2620 / 16384 | 186 words |  |
| npu-qwen3 | ami-10min | categories | ok: genre 'Technology', 5 topics, 0 persons | 5 s | 1 | 1535 / 16384 | 21 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1; `npu-qwen3` = qwen3-it:4b at http://127.0.0.1:52625/v1

## swiss-10min · summary · npu-gemma3

Die Podcast-Episode „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ des Chaos Communication Congress beleuchtet die Herausforderungen bei der Einführung einer elektronischen Identität (E-ID) in der Schweiz. Die Folge beginnt mit einem Leak von vermeintlichen Kopien eines E-Voting-Systems, das die Sicherheit dieser Lösung grundlegend untergräbt. Sarah Jamie Lewis und ihre Forschungsgruppe bei der Open Privacy Research Society haben Schwachstellen in der Implementierung von Zero Knowledge Proofs im E-Voting identifiziert. Das System sei "verbrennen" wert gewesen. Obwohl Fehler behoben wurden, blieb die grundsätzliche Problematik bestehen.

Die Diskussion konzentriert sich auf den Konflikt zwischen dem Wunsch nach einer staatlichen E-ID und der Tendenz zur Privatisierung dieser Aufgabe durch das Bundconsortium, bestehend aus Post, SBB und Swisscom. Eine repräsentative Umfrage zeigte ein überwältigendes Vertrauen in eine staatliche E-ID. Die Initiative für ein E-Voting-Moratorium wird ebenfalls behandelt, um sicherzustellen, dass die Technologie erst dann eingesetzt wird, wenn ihre Sicherheit gewährleistet ist und das notwendige Know-how vorhanden ist.

Die politische Auseinandersetzung um die E-ID dreht sich um den Einsatz von Referenden als Instrument der politischen Teilhabe. Obwohl eine kleine Parlamentsmehrheit eine private Lösung bevorzugte, versuchten Unterstützer einer staatlichen E-ID, ihre Anliegen durch Vorbesprechungen im Parlament vorzubringen. Die Folge verdeutlicht die Notwendigkeit von technischem Fachwissen in politischen Prozessen – „ein Nerd leiht sich einen Anzug“, um Einfluss zu nehmen. Letztendlich wurde das E-Voting abgebrochen, wobei die eigentliche Herausforderung darin besteht, ein sicher und vertrauenswürdiges System zu entwickeln und die Bürgerbeteiligung durch Plattformen wie Vikollekt zu fördern.

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "politics",
  "topics": ["e-voting", "digital id", "privacy", "security"],
  "public_persons": ["Sarah Jamie Lewis", "Simon"]
}
```

## swiss-full · summary · npu-gemma3

Die Podcast-Episode des Chaos Communication Congress (CCC) beginnt mit einer Einführung durch Kire, Packi und Erik Schönenberger von der Digitalen Gesellschaft, die sich für Netzpolitik in der Schweiz einsetzen, wobei sie Einblicke geben wollen, die denen in Deutschland ähneln. Die Diskussion dreht sich um E-Voting und dessen Herausforderungen, insbesondere um das Scheitern eines von Scytl betriebenen Systems in Ecuador im letzten Jahr, das aufgrund von Kostengründen und neuen Sicherheitsanforderungen zurückgezogen wurde. Es folgte ein Testlauf des Schweizer Postsystems mit Scytl, der mit Fehlern und Schwachstellen endete, die von Sicherheitsforschern aufgedeckt wurden, obwohl sie unter Geheimhaltung veröffentlicht wurden.

Die Zusammenfassung geht weiter zum Thema Netzsperren und den damit verbundenen Problemen für Bürgerrechte und Datenschutz in der Schweiz. Abschließend kündigen die Sprecher verschiedene Veranstaltungen an, darunter einen Winterkongress im Februar 2025, sowie das Datenreisenbüro und Treffen der digitalen Gesellschaft.

Im Anschluss widmet sich ein Teil den Fragen aus dem Publikum. Im Lecture Room M2 diskutieren die Zuhörer mit Teilnehmern des kommenden CCC über Themen für das nächste Jahr und rufen dazu auf, den CCC-Stand zu besuchen. Die erste Frage stammt von Mikrofon 1, der sich auf den Kampf um die E-ID-Verabschiedung in der Schweiz konzentriert und das Verbreiten eines Narrativs durch Lobbygruppen wie Google und Wirtschaftsverbände sieht, welches die öffentliche Meinung beeinflusst. Erik argumentiert hingegen, dass es um eine Überführung traditioneller Ausweisdokumente in die digitale Welt geht und das Ziel nicht als Schaffung eines generellen Zugriffs oder zentraler Login-Lösung sieht. Ein weiterer Zuhörer stellt die Frage nach dem Einsatz von Decentralized IDs und der Verbindung zu einem staatlichen Identitätsanbieter. Erik räumt ein, dass ein Ansatz ähnlich wie in Deutschland verfolgt werden könnte, bei dem beglaubigte Identifikationsmerkmale auf Smartcards angebracht werden, was die Notwendigkeit einer zentralen Datenbank und zusätzlicher Infrastruktur vermeiden würde. Der Sprecher schließt den Vortrag mit einem Dank an alle Beteiligten und bietet weiterhin Fragenannahmen an.

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Netzneutralität", "Digitalisierung", "Identitätsmanagement (E-ID)", "Lobbyismus"],
  "public_persons": ["Ruedi Bischof", "Simon Gantenbein", "Packi Stählin", "Erik Schönenberger"]
}
```

## ami-10min · summary · npu-gemma3

This podcast episode, titled “ES2002a: remote control design kick-off”, centers around a project team’s initial brainstorming session for designing a new remote control. Laura, the project manager, initiated the meeting to introduce the team members – David (an industrial designer), Andrew (marketing), and Craig (User Interface expert). The group’s brief is to create an original, trendy, and user-friendly remote control design.

The meeting unfolds with a series of quick introductions and icebreaker activities. Initially, the team engages in a drawing exercise where each member sketches their favorite animal and describes its key characteristics. David presents a beagle as his chosen animal emphasizing its affectionate nature and robust health. Craig chooses a monkey highlighting its small size, cuteness, and potential role in an apocalyptic scenario.  David expresses concerns about the excessive amount of equipment involved in the project, while Laura reassures them that they can take their time with the task.

The conversation quickly shifts to discussing the project’s financial aspects – aiming for a selling price of fifty million Euros, with production costs capped at twelve fifty Euros. David raises questions about retail versus wholesale pricing and potential regional variations in design requirements due to differing international markets and keypad styles. The team acknowledges the need to consider factors such as regional languages, character sets, and frequency zones for a truly global remote control design. Laura concludes by suggesting that they will proceed through three stages of work with regular meetings and whiteboard sessions.

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "meeting",
  "topics": ["design", "marketing", "user interface"],
  "public_persons": ["Laura", "David", "Andrew"]
}
```

## swiss-10min · summary · npu-qwen3

Ein Leak eines E-Voting-Systems hat zu einer umfassenden kritischen Bewertung geführt. Der Leak betraf den Code einer Implementierung von Zero Knowledge Proofs, die für die Einzigkeit der Abstimmung verantwortlich sind. Die Analyse zeigte, dass jeder einzelne Bestandteil dieser Kryptografie fehlerbehaftet war, was das Rückgrat des Systems gebrochen hat. Die Schlussfolgerung lautete: „Burn it with fire“, da das System nicht zuverlässig funktionieren könnte. Ein Softwareentwickler bemerkte, dass jeder Code-Update neue Fehler verursachen kann, was das Risiko eines live-gegangenen Systems erhöht. Dieser Druck führte dazu, dass das E-Voting in der Schweiz vom Nationalrat abgebrochen wurde. Das System bleibt auf Eis, um ein neues, sicheres System zu evaluieren. Die E-ID wird als politische Identität gefordert, nicht als Login für kommerzielle Dienstleistungen. Eine Umfrage zeigte, dass 87 Prozent der Befragten eine E-ID vom Staat wünschen, während nur zwei Prozent privaten Unternehmen zugetraut. Das Vertrauen in elektronische Identität liegt beim Staat, nicht bei Unternehmen. Ein politischer Widerstand führte zu einem Referendum über die E-ID.

## swiss-10min · categories · npu-qwen3

{
  "genre": "Politik und Technologie",
  "topics": [
    "E-Voting",
    "Zero Knowledge Proofs",
    "Elektronische Identität (E-ID)",
    "Sicherheit im digitalen Raum",
    "öffentliche Umfrage zur E-ID"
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

Das Thema E-Voting wird kritisch behandelt, wobei das System von Scytl für Sicherheitslücken und mangelnde Transparenz verantwortlich gemacht wird, insbesondere durch schwache Zero-Knowledge-Proofs. Die E-ID in der Schweiz wird als digitale Überführung herkömmlicher Ausweisdokumente beschrieben, nicht als zentrales Login, um Wettbewerbsfaktoren mit Google oder Facebook zu vermeiden. Ein vorgeschlagener Ansatz sieht beglaubigte Identifikationsmerkmale direkt auf Smartcards angebracht vor, um eine zentrale Datenbank zu vermeiden. Dieser Ansatz wird als analog zur isländischen e-Residency beschrieben.

## swiss-full · categories · npu-qwen3

{
  "genre": "Netzpolitik",
  "topics": [
    "Netzneutralität und Regulierung in der Schweiz",
    "Urheberrecht und Leistungsschutzrecht",
    "Datensicherheit",
    "Datenschutzgesetz und Profiling",
    "E-Voting und Sicherheit von Wahl-Systemen"
  ],
  "public_persons": [
    "Ruedi Noser",
    "Sarah Jamie Lewis"
  ]
}

## ami-10min · summary · npu-qwen3

The episode begins with a kick-off meeting for a new remote control project, led by project manager Laura, who introduces the team members: David, an industrial designer; Andrew, marketing; and Craig, a user interface expert. Laura outlines the project brief: design a remote control that is original, trendy, and user-friendly, structured in three stages involving individual work and group meetings. Participants share their favorite animals and associated characteristics; Andrew chooses a beagle, emphasizing physical affection, personality, and robust health. Craig selects a monkey, referencing cuteness and a whimsical interest in apes. David, allergic to animal fur, chooses a whale, noting its harmless nature and appetite. Laura, in a personal moment, selects her own dog, though the drawing resembles a pig; she describes it as affectionate, cheerful, and playful, with a post-dinner habit of chasing its tail. The team discusses project finance, targeting a selling price of 25 euros and a revenue goal of 50 million euros, with a production cost cap of 12.50 euros (50% of selling price). Andrew raises concerns about international variations in keypad design, languages, and regional preferences affecting button layout and usability.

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
