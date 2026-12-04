# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context: 8192 tokens. Long transcripts go through YakHack's sections (runner/chunking.py): more than one request per task. Largest prompt: as counted by the server.

| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |
|---|---|---|---|---|---|---|---|---|
| ollama-mistral | swiss-10min | summary | 84% de function words | 103 s | 1 | 2641 / 8192 | 106 words |  |
| ollama-mistral | swiss-10min | categories | ok: genre 'Technology and Politics', 4 topics, 1 persons | 82 s | 1 | 2557 / 8192 | 16 words |  |
| ollama-mistral | swiss-full | summary | 84% de function words | 560 s | 4 | 5461 / 8192 | 108 words |  |
| ollama-mistral | swiss-full | categories | ok: genre 'Technology & Politics', 5 topics, 4 persons | 517 s | 4 | 4692 / 8192 | 35 words |  |
| ollama-mistral | ami-10min | summary | 100% en function words | 91 s | 1 | 1775 / 8192 | 145 words |  |
| ollama-mistral | ami-10min | categories | ok: genre 'Business & Economy', 4 topics, 4 persons | 52 s | 1 | 1698 / 8192 | 19 words |  |

Targets: `ollama-mistral` = mistral at http://localhost:11434/v1

## swiss-10min · summary · ollama-mistral

In diesem Ausschnitt des Podcasts werden die Probleme mit einem elektronischen Wahlsystem aufgearbeitet, das in der Schweiz diskutiert wird. Die Zero Knowledge Proofs im System hätten Fehler und waren somit unzuverlässig, wodurch es zu einer Vertrauenskrise kam. Ein Referendum wurde eingeleitet um die Implementierung des elektronischen Wahlsystems für die nächsten Jahre auszusetzen und anschließend eine neue Bewertung durchzuführen. In parallel findet eine Debatte zum Thema der elektronischen Identität statt, an der sich staatliche und private Akteure beteiligen. Eine repräsentative Umfrage indiziert das hohe Bevölkerungswunsch nach einer elektronischen Identität vom Staat instead des privaten Bereiches. Die Unterstützung für eine staatliche ID ist allerdings in dem Parlament schwach.

## swiss-10min · categories · ollama-mistral

{
  "genre": "Technology and Politics",
  "topics": ["E-voting", "Cybersecurity", "Identity Management", "Privacy"],
  "public_persons": ["Sarah Jamie Lewis"]
}

## swiss-full · summary · ollama-mistral

Die Episode des Chaos Communication Congress beinhaltet drei Abschnitte, die sich mit der Schweizer Netzpolitik befassen. In Teil 1 diskutieren Kire, Ganti und Packi von der Digitalen Gesellschaft über Sicherheitsbeschwachungen im e-Stimmensystem in der Schweiz, Netzsperren, Elektronische Identität und Netzneutralität. In Abschnitt 2 wird die Diskussion um Netzneutralität aufgegriffen, wobei ein neues Gesetz für Leistungsschutzrecht, Uploadfilter und Tracking & Profiling gilt; Proteste gegen das neue Urheberrechtsgesetz haben in Zürich stattgefunden. Abschnitt 3 führt durch das Ende einer Recherche der Untersuchungsbehörde eines 3D-Modells im Internet und den Abschluss des Podcasts mit einem Treffen mit Kire in Zürich, der Über das Winterkongress und Netzpolitiktreffen im Mai und das Datenreisenbüro informiert.

## swiss-full · categories · ollama-mistral

{
  "genre": "Technology & Politics",
  "topics": ["E-Voting in Switzerland", "Security and vulnerabilities of E-Voting Systems", "Digital Identity in Switzerland (eID)", "Internet blocking (Netzsperren) in Switzerland", "Netzneutralität"],
  "public_persons": ["Kire", "Simon Gantenbein", "Packi Stählin", "Erik Schönenberger"]
}

## ami-10min · summary · ollama-mistral

This is a kick-off meeting for the design of a new remote control, led by project manager Laura. The team comprises David (industrial designer), Andrew (marketing) and Craig (User Interface expert). The aim of the project is to create an original, trendy and user-friendly remote control in three stages with individual work and meetings. During the first stage, each team member draws their favorite animal, symbolizing the characteristics they want integrated into the design. While David chooses a blue beagle, Andrew claims allergic issues restrict his choice to fish, Craig selects a friendly rooster with a tail-chasing habit, and another team member chooses their own pet dog. The discussion then moves toward project finance, targeting a selling price of €25 for a remote control that costs €12.50 to produce. It is intended to sell the remote control internationally without surpassing €12.50 wholesale or retail prices.

## ami-10min · categories · ollama-mistral

{
  "genre": "Business & Economy",
  "topics": ["Product Design", "Project Management", "Marketing", "International Business"],
  "public_persons": ["Laura", "David", "Andrew", "Craig"]
}
