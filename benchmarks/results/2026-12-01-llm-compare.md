# Language models for summaries and categories, 2026-12-01

`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. Context configured for YakHack: 8192 tokens. Prompt tokens: counted by the server / estimated; far fewer counted than estimated means the server cut the transcript.

| Target | Case | Task | Check | Time | Prompt tokens | Answer | Thinking |
|---|---|---|---|---|---|---|---|
| npu-gemma3 | swiss-10min | summary | 93% de function words | 47 s | 1927 / ~2670 **cut?** | 522 words |  |
| npu-gemma3 | swiss-10min | categories | ok: genre 'Technology', 4 topics, 1 persons | 4 s | 883 / ~1185 **cut?** | 16 words |  |
| npu-gemma3 | swiss-full | summary | error: HTTP 400: {"error":{"message":"Prompt does not fit in the context window: 10016 new prompt tokens on top of the 0 alread | 0 s |  |  |  |
| npu-gemma3 | swiss-full | categories | ok: genre 'Netzpolitik', 3 topics, 3 persons | 5 s | 894 / ~1185 **cut?** | 17 words |  |
| npu-gemma3 | ami-10min | summary | 97% en function words | 32 s | 1557 / ~1683 | 448 words |  |
| npu-gemma3 | ami-10min | categories | ok: genre 'Team Meeting', 3 topics, 4 persons | 4 s | 900 / ~948 | 20 words |  |
| npu-qwen3 | swiss-10min | summary | 90% de function words | 108 s | 2186 / ~2670 | 836 words |  |
| npu-qwen3 | swiss-10min | categories | ok: genre 'Technology', 5 topics, 2 persons | 6 s | 953 / ~1185 | 27 words |  |
| npu-qwen3 | swiss-full | summary | error: HTTP 400: {"error":{"message":"Prompt does not fit in the context window: 11646 new prompt tokens on top of the 0 alread | 0 s |  |  |  |
| npu-qwen3 | swiss-full | categories | ok: genre 'Netzpolitik', 5 topics, 6 persons | 7 s | 985 / ~1185 | 25 words |  |
| npu-qwen3 | ami-10min | summary | 99% en function words | 35 s | 1540 / ~1683 | 418 words |  |
| npu-qwen3 | ami-10min | categories | ok: genre 'Technology', 4 topics, 0 persons | 5 s | 865 / ~948 | 16 words |  |
| ollama-mistral | swiss-10min | summary | 96% de function words | 142 s | 2563 / ~2670 | 176 words |  |
| ollama-mistral | swiss-10min | categories | ok: genre 'Technology & Science', 4 topics, 1 persons | 43 s | 1133 / ~1185 | 16 words |  |
| ollama-mistral | swiss-full | summary | 90% de function words | 366 s | 8192 / ~14015 **cut?** | 159 words |  |
| ollama-mistral | swiss-full | categories | ok: genre 'News & Current Events', 3 topics, 5 persons | 39 s | 1124 / ~1185 | 21 words |  |
| ollama-mistral | ami-10min | summary | 98% en function words | 68 s | 1697 / ~1683 | 165 words |  |
| ollama-mistral | ami-10min | categories | ok: genre 'Technology & Science', 3 topics, 4 persons | 31 s | 959 / ~948 | 19 words |  |

Targets: `npu-gemma3` = gemma3:4b at http://127.0.0.1:52625/v1; `npu-qwen3` = qwen3-it:4b at http://127.0.0.1:52625/v1; `ollama-mistral` = mistral at http://localhost:11434/v1

## swiss-10min · summary · npu-gemma3

Hier eine prägnante und inhaltlich fundierte Zusammenfassung der Podcast-Episode "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn" aus dem Chaos Communication Congress (CCC):

**Zusammenfassung:**

Die Episode beleuchtet die hochkomplexe und umstrittene Debatte rund um die Einführung einer elektronischen Identität (E-ID) und das damit verbundene E-Voting-System in der Schweiz.  Ausgehend von einem kürzlichen Leak, der Sicherheitslücken im Code von E-Voting-Lösungen aufgedeckt hat, verfolgt der Podcast den Verlauf verschiedener politischer Auseinandersetzungen und die unterschiedlichen Perspektiven innerhalb des CCC und darüber hinaus.

**Gesprächsverlauf & Kernaussagen:**

Die Episode beginnt mit einer kritischen Betrachtung des gerade veröffentlichten Leaks, das von Sicherheitsforschern wie Sarah Jamie Lewis von der Open Privacy Research Society aufgedeckt wurde. Diese hat die Zero Knowledge Proofs – ein zentrales Element vieler E-Voting-Systeme – als fehlerhaft und unsicher entlarvt.  Lewis fasst den Standpunkt zusammen: "Burn it with fire" - das System müsse komplett ersetzt werden, da alle Implementierungen grundlegende Fehler aufwiesen. Das Leak ermöglichte es Forschern, sich der Thematik zu widmen und die Schwachstellen aufzudecken, was bisher durch die strengen NDA-Vereinbarungen mit den Entwicklern unmöglich war.

Parallel dazu wird das Thema E-ID behandelt. Die Folge des Leaks hat jedoch auch die öffentliche Debatte über die Rolle staatlicher versus privater Anbieter von E-IDs angeheizt. Der Podcast kritisiert, dass die Parlamentsmehrheit sich vorübergehend für eine private Lösung durch ein Konsortium aus Post, SBB, Swisscom und Banken entschieden hat – entgegen dem Wunsch der Mehrheit der Bevölkerung (87% befürworten eine staatliche E-ID).  Die Umfrage zeigt deutlich: Das Vertrauen in die Sicherheit und Zuverlässigkeit einer E-ID liegt beim Volk beim Staat, nicht bei privaten Unternehmen.

Ein besonderes Highlight ist die Darstellung der Rolle des CCC selbst. Die Community nutzt das "Nerd-Taktik" – also versucht, politisch aktiv zu werden und ihre Positionen im Parlament durchzusetzen, oft mit Unterstützung von parlamentarischen Befürwortern für eine staatliche E-ID.  Die Situation wird als frustrierend beschrieben: Die Mehrheit des Parlaments ignoriert die Bedenken der Bürger und setzt auf einen privaten Anbieter.

Schließlich kommt es zu einer kurzen Erwähnung des geplanten Scheiterns des früheren Swiss ID Projekts (ehemaliges E-Voting-System) und dem aktuellen Ansatz durch das Konsortium Group, welches in Bezug auf die Sicherheit und Vertrauenswürdigkeit der E-ID ebenfalls kritisch gesehen wird.  Die Episode schließt mit einem Appell für ein E-Voting-Moratorium – eine vorübergehende Aussetzung des Systems, um den Stand der Technik zu prüfen und sicherzustellen, dass zukünftige Lösungen den Sicherheitsstandards entsprechen.

**Besonderheiten & Highlights:**

*   **Der Fokus auf Sicherheit:** Das Leak steht im Zentrum der Episode und wird als Wendepunkt in der Debatte über E-Voting dargestellt.
*   **Die Rolle von Sarah Jamie Lewis:** Die prominente Sicherheitsforscherin wird als Schlüsselfigur präsentiert, die durch ihre Analyse das System nachhaltig beeinflusst hat.
*   **Der Kontrast zwischen staatlicher und privater Lösung:** Der Podcast verdeutlicht den fundamentalen Widerspruch zwischen dem Wunsch der Bevölkerung nach einer staatlichen E-ID und der Entscheidung des Parlaments für einen privaten Anbieter.
*   **Die "Nerd-Taktik" des CCC:** Die Darstellung von wie das CCC versucht, politisch Einfluss zu nehmen zeigt die aktive Rolle der Community in dieser komplexen Thematik.

Insgesamt vermittelt die Episode ein Bild von einer hochkomplexen politischen und technologischen Auseinandersetzung mit dem Thema E-ID und E-Voting in der Schweiz – eine Debatte, die noch lange nicht abgeschlossen ist.

## swiss-10min · categories · npu-gemma3

```json
{
  "genre": "Technology",
  "topics": ["Cybersecurity", "Software Development", "Politics", "Cryptography"],
  "public_persons": ["Sarah Jamie Lewis"]
}
```

## swiss-full · summary · npu-gemma3

**Error:** HTTP 400: {"error":{"message":"Prompt does not fit in the context window: 10016 new prompt tokens on top of the 0 already held exceed the context length of 8192 tokens","type":"invalid_request_error","code":400}}

## swiss-full · categories · npu-gemma3

```json
{
  "genre": "Netzpolitik",
  "topics": ["Digitale Gesellschaft", "Cyber Security", "E-Voting"],
  "public_persons": ["Kire", "Packi", "Erik Schönenberger"]
}
```

## ami-10min · summary · npu-gemma3

Okay, here’s a concise and detailed summary of the AMI Meeting Corpus podcast episode ES2002a, focusing on its key content and context:

**Summary of AMI Meeting Corpus - Episode ES2002a: “Remote Control Design Kick-Off”**

This episode marks the initial project meeting for a team tasked with designing a new remote control. The tone is relaxed and somewhat meandering, highlighting the early stages of collaborative design work within an Agile methodology – specifically using an Approach Model Interview (AMI) format. 

**Participants & Roles:** The core team consists of Laura (Project Manager), David (Industrial Designer), Andrew (Marketing), Craig (User Interface Expert). Their roles are clearly established at the outset, setting the stage for a collaborative process focused on user-centric design and market viability.

**Initial Discussion & Project Brief:** The meeting quickly pivots to a somewhat whimsical icebreaker – each team member sketches their favorite animal and describes its key characteristics. This serves primarily as a low-pressure activity to foster familiarity and encourage creative thinking, rather than directly addressing the remote control’s features. The brief is established: creating an “original, trendy, and user-friendly” remote control with a target sale price of €25 (wholesale) aiming for €50 million in revenue – immediately revealing a significant financial goal that will heavily influence design decisions. 

**Key Insights & Developing Ideas:**
* **Cost Considerations:**  A crucial discussion arises regarding the project's finances, specifically the cost of production (€12.50) versus retail price and international sales strategy. The team recognizes the potential for varying market appeal based on region and explores possibilities like regionalized button layouts (e.g., considering European language characters).
* **Regionalization & Technical Complexity:** Craig raises a vital point about potentially needing different keypad styles to accommodate various languages and regions – mirroring the complexities found with DVD players in terms of frequency zones. This hints at a deeper technical consideration beyond simple aesthetics. 
* **Loose Structure & Emergent Design:** The meeting unfolds organically, moving between the animal sketches, financial projections, and design considerations without a rigid agenda.  The team’s conversation reveals a willingness to explore ideas freely and build upon each other's thoughts – characteristic of an AMI approach.

**Overall Impression:**  Episode ES2002a provides a snapshot of an early-stage design collaboration focused on balancing user needs, market viability, and technical constraints. The relaxed atmosphere and open discussion demonstrate the potential for using AMI techniques to facilitate creative problem-solving within a project team. It highlights that while the task at hand is seemingly simple – designing a remote control -  the process will require careful consideration of global markets and intricate design elements.


Do you want me to focus on any particular aspect of this summary, such as the financial projections or the regionalization discussion?

## ami-10min · categories · npu-gemma3

```json
{
  "genre": "Team Meeting",
  "topics": ["Design Thinking", "User Interface Design", "Product Development"],
  "public_persons": ["Laura", "David", "Andrew", "Craig"]
}
```

## swiss-10min · summary · npu-qwen3

**Zusammenfassung der Podcast-Episode: „Schweiz: Netzpolitik zwischen Bodensee und Matterhorn“ (Ausschnitt)**

In dieser Episode des *Chaos Communication Congress* wird ein umfangreiches, hochaktuelles Thema der Schweizer Netz- und Digitalpolitik behandelt – mit einem Schwerpunkt auf der **kritischen Beurteilung eines elektronischen Abstimmungssystems** und dem **entscheidenden Kampf um eine staatliche elektronische Identität (E-ID)**.

Der Gesprächsverlauf beginnt mit einer tiefgreifenden Analyse eines **leakten, fehlerbehafteten E-Voting-Systems**. Ein Code, der ursprünglich über Non-Disclosure-Agreements (NDA) vertraulich gehalten wurde, wurde plötzlich öffentlich gemacht – vermutlich durch eine Sicherheitslücke. Dieses „Leak“ ermöglichte es namhaften Sicherheitsforschern, wie beispielsweise **Sarah Jamie Lewis** von der **Open Privacy Research Society (Vancouver)**, tief in den Code einzudringen.

Die Forscher stellten fest, dass das zentrale Konzept des E-Votings – die **Zero Knowledge Proofs** – **in jeder einzelnen Implementierung fehlerbehaftet** war. Diese Technik soll garantieren, dass eine Stimme nur einmal abgestimmt wird und das Gesamtergebnis korrekt gezählt wird. Da alle Bestandteile fehlerfrei waren, war das gesamte System **technisch und funktional gebrochen**. Ein zentraler Forschungsschluss lautete daher: **„Burn it with fire“** – das System sollte sofort abgeschaltet und verworfen werden.

Als Softwareentwickler unterstreicht der Moderator die **inherente Schwierigkeit bei Code-Fehlern**: Jede Korrektur führt oft zu neuen, unbekannten Fehlern – ein klassisches „Bug-Paradox“ in der Softwareentwicklung. Das Problem war nicht nur technisch, sondern auch **politisch und gesellschaftlich massiv**: Das System wäre **live gegangen**, ohne dass die Schwachstellen erkennbar gewesen wären – und ohne dass der Bundeskanzler, die Post, Scytl oder Parlamentarier davon gewusst hatten. Dieses Risiko führte schließlich dazu, dass der **Nationalrat (die große Kammer)** beschloss, das E-Voting **abzubrechen**.

Allerdings ist dies kein Triumph – vielmehr eine **Notlage**, die durch ein fehlendes Vertrauen in die Technik und eine unzureichende Sicherheit geprägt ist. Der Moderator betont, dass der **Ständerat (die kleine Kammer)** diese Motion **sicher ablehnen wird**. Um dies zu verhindern, wird eine **Initiative für ein E-Voting-Moratorium** gefordert – das heißt, das E-Voting **für die nächsten Jahre auf Eis gelegt** wird, um **nach einem gründlichen Wiederaufbau der Sicherheit** ein neues, sicheres System neu zu evaluieren.

Der Gesprächsverlauf wird anschließend durch einen **Ausflug in die Schweizerische Politik** ergänzt – mit einem Schwerpunkt auf der **umstrittenen E-ID** (elektronische Identität). Der Bund möchte eine elektronische Identität einführen, doch es gibt **starke politische und gesellschaftliche Auseinandersetzungen** über die Gestaltung, den Funktionsumfang und die **Vertrauensbeziehung** zwischen dem Staat und den Bürgern.

Der Bundesstaat sieht die E-ID als **einfaches Login** – beispielsweise für E-Commerce. Die Bürger sehen dies jedoch völlig anders: Die E-ID soll **nicht als Login dienen, sondern als Ausweispflicht** für rechtsgültige Handlungen wie Vertragsabschluss oder Unterschriftensammlungen dienen.

Ein umfassendes **Konsortium (Post, SBB, Swisscom, Banken, Versicherungen)** wird nun für die staatliche E-ID verantwortlich gemacht – ein Modell, das als **„Identity Provider“** bezeichnet wird. Dieser Ansatz ist umstritten, da **öffentliche Vertrauen in staatliche Institutionen** deutlich über das Vertrauen in private Unternehmen liegt.

Ein **repräsentatives Umfrageergebnis** (in Auftrag gegeben von „Digitale Gesellschaft“) zeigt:  
- **87 Prozent** der Befragten wollen eine **E-ID vom Staat** (nicht von privaten Unternehmen)  
- **43 Prozent** sehen eine E-ID als **Bedürfnis** für die nächsten drei Jahre  

Diese Befunde unterstreichen: Das **öffentliche Vertrauen in eine staatliche elektronische Identität** ist **deutlich höher** als das in privaten Unternehmen – selbst in Krisensituationen, wenn „Not am Mann“ ist, greift die Bevölkerung oft politisch ein.

Der Moderator erläutert, dass die **Vorberatung im Parlament** (nach dem Modell von Parlamentsausschüssen) erfolgt ist – mit **mehreren Unterstützern** von Parlamentärern, die eine **staatliche E-ID** befürworten. Allerdings ist die **Parlamentsmehrheit** klar: Sie möchte eine **private Lösung** über das Konsortium.

Da die staatliche Mehrheit nicht ausreicht, wird **das Referendum** initiiert – ein typisches Verfahren in der Schweiz, um eine politische Vorlage zu entscheiden, wenn der Parlamentarische Weg gescheitert ist.

Zusätzlich wird kurz erwähnt, dass die **Plattform Vikollekt** als digitales Tool zur **elektronischen Sammlung von Unterschriften** genutzt wird – eine Funktion, die in Zukunft möglicherweise in der E-ID-Debatte eine zentrale Rolle spielen könnte.

---

**Zusammenfassung in knappen Sätzen:**  
Die Episode analysiert ein **leaktes, fehlerhaftes E-Voting-System**, das durch Sicherheitsforschung (u. a. Sarah Jamie Lewis) als **technisch unzuverlässig** und **vertrauenswürdig falsch** identifiziert wurde. Die Folge: Das System wird **abgebrochen**, und ein **E-Voting-Moratorium** wird gefordert, um eine neue, sichere Lösung zu entwickeln. Parallel wird die **umstrittene E-ID** behandelt – wobei der Bundesstaat eine privatisierte Lösung über ein Konsortium (Post, SBB, Swisscom) vorstellt. Eine Umfrage zeigt jedoch, dass **87 Prozent der Schweizer** eine **staatliche E-ID** wünschen – und dies wird im Kontext eines **Referendums** weiter diskutiert.

---

**Besonderheiten der Episode:**  
- Kombiniert **technische Kritik** (Zero-Knowledge-Proofs) mit **politischen Prozessen** (Parlamentsverfahren, Referendum).  
- Stellt **eine klare, evidenzbasierte Wahrnehmung des Vertrauens** im digitalen Raum dar – mit einem deutlichen **Vorrang des staatlichen Vertrauens** gegenüber privaten Unternehmen.  
- Nutzt **konkrete Beispiele und Zahlen** (87 %, 43 %), um komplexe Themen **prägnant und verständlich** zu vermitteln.  
- Reflektiert **die unerträgliche Unsicherheit in der Politik** – wo Technik und Vertrauen oft aus dem Ruder laufen – und zeigt, wie **Nutzervertrauen** die politische Entscheidung beeinflusst.  

Diese Episode ist ein **fundiertes, prägnantes und politisch sensibles Beispiel** dafür, wie Netzpolitik in der Schweiz **technisch, gesellschaftlich und vertrauensabhängig** ist – und wie **ein kleiner Fehler in einem Code** das gesamte politische und gesellschaftliche Gleichgewicht beeinflusst.

## swiss-10min · categories · npu-qwen3

{
  "genre": "Technology",
  "topics": [
    "E-Voting",
    "Zero Knowledge Proofs",
    "Software bugs",
    "Code leaks",
    "Copyright infringement"
  ],
  "public_persons": [
    "Sarah Jamie Lewis",
    "Open Privacy Research Society"
  ]
}

## swiss-full · summary · npu-qwen3

**Error:** HTTP 400: {"error":{"message":"Prompt does not fit in the context window: 11646 new prompt tokens on top of the 0 already held exceed the context length of 8192 tokens","type":"invalid_request_error","code":400}}

## swiss-full · categories · npu-qwen3

{
  "genre": "Netzpolitik",
  "topics": [
    "E-Voting",
    "Cyber-Voting",
    "Digitale Sicherheit",
    "Wahltechnik",
    "Scytl"
  ],
  "public_persons": [
    "Kire",
    "Ganti",
    "Packi",
    "Erik Schönenberger",
    "Simon Gantenbein",
    "Packi Stählin"
  ]
}

## ami-10min · summary · npu-qwen3

**Podcast Episode Summary: ES2002a – Remote Control Design Kick-Off**

This episode of the *AMI Meeting Corpus* serves as a lively and collaborative kick-off meeting for a new remote control design project. Hosted by project manager **Laura**, the session brings together key team members—industrial designer **David**, marketing specialist **Andrew**, and user interface expert **Craig**—to align on project goals, establish initial design directions, and lay the foundation for iterative design development.

The meeting begins with a warm, informal icebreaker: participants are asked to draw their favorite animal and describe its key characteristics. This engaging activity fosters personal connection and creative insight. David chooses a beagle, highlighting its affectionate nature, robust health, and strong personality. Andrew selects a monkey, referencing its cuteness and playful spirit. Craig, initially unsure, reveals a personal preference for whales—driven by an allergy to animal fur—emphasizing the remote control’s need for inclusivity and accessibility. David concludes by sharing affection for his own dog, while Craig humorously describes his rooster as a “cheery, affectionate, post-dinner tail-chaser,” blending personal observation with playful storytelling.

Following the creative warm-up, the team turns to core project parameters. The remote control is targeted for international markets, with a retail price of **€25** and an ambitious sales target of **€50 million**. The team establishes a cost cap of **€12.50**—exactly 50% of the selling price—emphasizing a tight profit margin.

A critical discussion arises about the implications of international sales on design decisions. Team members highlight regional variations in language, symbols, and cultural preferences—particularly relevant for keypad layouts and interface elements. For instance, the inclusion of European languages may require more buttons or complex symbol systems. This insight reveals a nuanced design challenge: balancing universal usability with localized needs.

The episode concludes with a clear, structured project roadmap: three iterative design phases, each consisting of individual work followed by team alignment. The session concludes with a shared moment of engagement and mutual understanding—establishing a collaborative culture where creativity, personal insight, and strategic planning converge.

**Key Highlights:**
- A dynamic, informal team-building exercise through animal drawing and storytelling.
- Early alignment on a clear project brief: original, trendy, user-friendly remote control for international markets.
- Identification of critical design considerations: regional language needs, cultural preferences, and accessibility (e.g., fur allergies).
- Establishment of a financial framework: €25 selling price, €12.50 production cost, and a 50% markup.

This kick-off meeting exemplifies the *AMI Meeting Corpus*' focus on capturing authentic, in-depth human interaction in professional design contexts—where personal anecdotes, informal dialogue, and strategic planning coexist to build shared understanding.

## ami-10min · categories · npu-qwen3

{
  "genre": "Technology",
  "topics": ["Remote control design", "User interface", "Industrial design", "User experience"],
  "public_persons": []
}

## swiss-10min · summary · ollama-mistral

Die Folge des Podcasts "Chaos Communication Congress" mit dem Titel "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn (Ausschnitt)" beschäftigt sich hauptsächlich mit dem Thema E-Voting in der Schweiz. Es wird über den Leak eines E-Voting-Codes durch das Open Privacy Research Society berichtet, bei dem herausgestellt wurde, dass die Implementation aller Zero Knowledge Proofs errichteter Fehler enthielt. Dabei sichersten die Zero Knowledge Proofs, dass jemand nur einmal abstimmen kann und seine Stimme zählt. Der Gesamtergebnis der Wahlen wird richtig zusammengezählt. Da sich das System laufend live erprobt haben will, hat es Druck auf die Bundeskanzlei, Post, Scytl, Parlamentarier sowie andere Akteure ausgeübt. Die Folge wechselt dann zum Thema E-ID in Bern und erklärt, dass der Bund eine elektronische Identität anbieten möchte, jedoch umstritten ist wie diese Identität gestaltet werden soll und welchen Funktionsumfang sie haben soll. Das Projekt "Swisser Konsortium" bestehend aus Post, SBB, Swisscom, Banken und Versicherungen ist ein Beispiel für die verstärkte Privatisierung der elektronischen Identität. Es wird außerdem erwähnt, dass eine Mehrheit im Parlament die Position vertritt: unabhängig von der Bevölkerungswillen eine private Lösung anzustreben.

## swiss-10min · categories · ollama-mistral

{
  "genre": "Technology & Science",
  "topics": ["Cryptocurrency", "Cybersecurity", "E-Voting", "Software Development"],
  "public_persons": ["Sarah Jamie Lewis"]
}

## swiss-full · summary · ollama-mistral

In diesem Podcast haben drei Redner einen Vortrag über aktuelle Themen rund um die Netzpolitik in der Schweiz gehalten. Die Gespräche fokussierten sich dabei vornehmlich auf E-ID, Datenreicheit und Datenschutz im Internet.

Erik Nüssli von der Digital Society weist darauf hin, dass das Vorhaben einer nationalen elektronischen Identifizierung ein unklar definiertes Ziel hat und nicht zu einer konkurrierenden Lösung gegenüber bestehenden Login-Systemen einer globalen Firma führen soll.

Kire D'Allesio von dem Verein "decentralized IDs" argumentiert, dass dezentrale Identifizierungslösungen die Vorbeuge gegenüber zentralisierten Speicherung und Missbrauch personenbezogener Information im Internet darstellen würden.

Gantii, der dritte Redner, führt aus, dass eine widerspruchsfreie Vorgehensweise in der Politik notwendig ist, um einen gesamtgesellschaftlichen Fortschritt auf dem Gebiet des Datenschutzes herbeizuführen. Er appelliert ebenfalls an die Beteiligung und Aktivität aller Zuschauer bei diesem Thema.

Zusammenfassend lässt sich feststellen, dass alle drei Redner der Meinung sind, dass es notwendig ist, unabhängige Lösungen gegenüber zentralen Datenbanken zu entwickeln und den Anwendungsbereich von elektronischen Identifizierungen klar aufzuklären.

## swiss-full · categories · ollama-mistral

{
  "genre": "News & Current Events",
  "topics": ["E-Voting", "Cybersecurity", "Government Technology"],
  "public_persons": ["Herald-Angel", "Kire", "Simon Gantenbein", "Packi Stählin", "Erik Schönenberger"]
}

## ami-10min · summary · ollama-mistral

In this episode of AMI Meeting Corpus titled ES2002a: remote control design kick-off, a team consisting of Laura (project manager), David (industrial designer), Andrew (marketing), and Craig (User Interface expert) discuss the design of a new remote control. The goal is to create an original, trendy, and user-friendly remote control in three stages with individual work and group meetings. At the meeting's start, the team members introduce themselves, share their favorite animals, and discuss personal characteristics that should be reflected in the remote control design. Later, the discussion revolves around the proposed project finance: the remote control will sell for 25 Euro, with a target of making 50 million Euro, aiming to keep the production cost below 125 Euro. Questions regarding international sales and potential variations due to different regions arise, and the team ponders whether complications in the design might be necessary to accommodate various languages and symbols. The episode ends with further discussion on project finance and potential complications for the international market.

## ami-10min · categories · ollama-mistral

{
  "genre": "Technology & Science",
  "topics": ["Product Design", "Animal Behavior", "Health and Allergies"],
  "public_persons": ["Laura", "David", "Andrew", "Craig"]
}
